"""Request-local budgets; no retries of ambiguous side effects."""

import asyncio
import os
import time
from contextlib import asynccontextmanager
from threading import Lock

from fastapi import HTTPException
from empath.observability import Calls, span
from opentelemetry import trace
from pydantic import BaseModel, ConfigDict, Field


class Limits(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    timeout_seconds: float = Field(default=60, gt=0, le=600)
    max_concurrency: int = Field(default=8, ge=1, le=64)
    max_readonly_attempts: int = Field(default=1, ge=1, le=3)
    max_steps: int = Field(default=32, ge=2, le=256)
    max_model_calls: int = Field(default=12, ge=1, le=100)
    max_tool_calls: int = Field(default=16, ge=1, le=100)
    max_repeated_tool_calls: int = Field(default=3, ge=1, le=20)
    max_input_chars: int = Field(default=120000, ge=1, le=1000000)
    max_output_chars: int = Field(default=12000, ge=1, le=100000)

    @classmethod
    def from_env(cls):
        return cls.model_validate_json(os.getenv("EMPATH_LIMITS", "{}"))


class BudgetExceeded(RuntimeError):
    pass


class Budget:
    def __init__(self, limits: Limits):
        self.limits = limits
        self.deadline = time.monotonic() + limits.timeout_seconds
        self.lock = Lock()
        self.models = self.tools = 0
        self.repeated = {}
        self.exceeded = False
        self.telemetry = Calls()

    def remaining(self):
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            self.exceeded = True
            raise BudgetExceeded("deadline")
        return remaining

    def count(self, kind, key=None):
        with self.lock:
            self.remaining()
            if self.exceeded:
                raise BudgetExceeded("request budget")
            if kind == "model":
                self.models += 1
                exceeded = self.models > self.limits.max_model_calls
            else:
                self.tools += 1
                self.repeated[key] = self.repeated.get(key, 0) + 1
                exceeded = (self.tools > self.limits.max_tool_calls or
                            self.repeated[key] > self.limits.max_repeated_tool_calls)
            if exceeded:
                self.exceeded = True
                raise BudgetExceeded("request budget")

    def check_input(self, messages):
        if len(str(messages)) > self.limits.max_input_chars:
            self.exceeded = True
            raise BudgetExceeded("input budget")

    def options(self, thread):
        from langchain_core.callbacks import BaseCallbackHandler

        budget = self
        budget.telemetry.root = trace.get_current_span()

        class Handler(BaseCallbackHandler):
            raise_error = True
            run_inline = True

            def on_chat_model_start(self, serialized, messages, **kwargs):
                budget.count("model")
                budget.check_input(messages)
                budget.telemetry.start("llm.call", **kwargs) if "run_id" in kwargs else None

            def on_llm_start(self, serialized, prompts, **kwargs):
                budget.count("model")
                budget.check_input(prompts)
                budget.telemetry.start("llm.call", **kwargs) if "run_id" in kwargs else None

            def on_tool_start(self, serialized, input_str, **kwargs):
                name = kwargs.get("name") or (serialized or {}).get("name")
                budget.count("tool", (name, input_str))
                budget.telemetry.start("tool.call", tool_name=name, eval_input_str=input_str, **kwargs) if "run_id" in kwargs else None

            def on_llm_new_token(self, token, *, run_id, **kwargs):
                budget.telemetry.token(run_id, token)

            def on_llm_end(self, response, *, run_id, **kwargs):
                budget.telemetry.end(run_id, response)

            def on_llm_error(self, error, *, run_id, **kwargs):
                budget.telemetry.end(run_id, failed=True, error_type=type(error).__name__)

            def on_tool_end(self, output, *, run_id, **kwargs):
                failed = getattr(output, "status", None) == "error"
                if os.getenv("EMPATH_EVALUATION") == "1":
                    from empath.evaluation.evidence import tool_result
                    failed = budget.telemetry.tool_result(run_id, tool_result(output)) or failed
                budget.telemetry.end(run_id, failed=failed)

            def on_tool_error(self, error, *, run_id, **kwargs):
                budget.telemetry.end(run_id, failed=True, error_type=type(error).__name__)

        config = {"recursion_limit": self.limits.max_steps, "callbacks": [Handler()]}
        if thread is not None:
            config["configurable"] = {"thread_id": str(thread)}
        return {"config": config}

    def check_output(self, size: int):
        self.remaining()
        if self.exceeded or size > self.limits.max_output_chars:
            self.exceeded = True
            raise BudgetExceeded("output budget")

    async def wait(self, awaitable):
        # Establish timeout before entering provider call; caller creates awaitable lazily.
        async with asyncio.timeout(self.remaining()):
            return await awaitable()


@asynccontextmanager
async def capacity(active: set, limit: int, request_id: str):
    if len(active) >= limit:
        raise HTTPException(429, "Server busy")
    active.add(request_id)
    try:
        yield
    finally:
        active.remove(request_id)


async def invoke_readonly(budget, prepare, thread, *, attempts=1):
    """Retry only a stateless, explicitly read-only execution, before any output."""
    for attempt in range(attempts):
        try:
            agent, payload = await budget.wait(prepare)
            with span("agent.attempt", attempt=attempt+1):
                budget.telemetry.attempt = attempt+1
                return await budget.wait(lambda: agent.ainvoke(payload, **budget.options(thread)))
        except Exception as exc:
            status = getattr(exc, "status_code", None)
            transient = (status == 429 or (isinstance(status, int) and 500 <= status < 600)
                         or type(exc).__name__ == "APITimeoutError")
            if (not transient or budget.exceeded or attempt + 1 >= attempts
                    or thread is not None):
                raise
            await budget.wait(lambda: asyncio.sleep(0.25 * 2 ** attempt))
