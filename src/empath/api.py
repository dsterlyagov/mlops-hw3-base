"""HTTP adapter for the native agent graph."""

import asyncio
import json
import os
from collections.abc import AsyncIterator
from contextlib import aclosing, asynccontextmanager
from pathlib import Path
from uuid import UUID, uuid4

from anyio import CancelScope
from httpx import TimeoutException
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.concurrency import run_in_threadpool

from empath.agent.factory import build_input, create_agent
from empath import longterm
from empath.observability import RequestTelemetry, observed, setup as setup_telemetry, span, summary, prompt_version, safe_name
from opentelemetry import trace
from empath.config import load_config
from empath.memory import conversation_guard, graph_options, open_checkpointer
from empath.journal import open_journal
from empath.schemas import ChatRequest, ChatResponse
from empath.security import Auth, thread_key
from empath.reliability import Budget, BudgetExceeded, Limits, capacity, invoke_readonly


def _text(message) -> str:
    content = message.content
    if isinstance(content, str):
        return content
    return "".join(
        block if isinstance(block, str) else block.get("text", "")
        for block in content
        if isinstance(block, str)
        or (isinstance(block, dict) and block.get("type") == "text")
    )


def _final(state: dict) -> str:
    message = state["messages"][-1]
    if message.type != "ai" or getattr(message, "tool_calls", []):
        raise ValueError("No final assistant message")
    return _text(message)


def _event(name: str, request_id: str, **data) -> str:
    payload = json.dumps({"request_id": request_id, **data}, ensure_ascii=False)
    return f"event: {name}\ndata: {payload}\n\n"


async def stream_events(
    agent, payload: dict, request_id: str, conversation_id=None, *, thread=None, budget=None
) -> AsyncIterator[str]:
    """Emit root model text chunks and an authoritative final message."""
    yield _event("request.started", request_id, conversation_id=str(conversation_id) if conversation_id else None)
    try:
        final_state = None
        emitted = 0
        options = (budget.options(thread) if budget else graph_options(conversation_id))
        async with aclosing(agent.astream(
            payload, stream_mode=["messages", "values"], subgraphs=True, version="v2",
            **options
        )) as events:
            while True:
                try:
                    part = (await budget.wait(lambda: anext(events)) if budget
                            else await anext(events))
                except StopAsyncIteration:
                    break
                if part["ns"]:
                    continue
                if part["type"] == "values":
                    final_state = part["data"]
                elif part["type"] == "messages":
                    message, metadata = part["data"]
                    if (message.type == "AIMessageChunk"
                            and metadata.get("langgraph_node") == "model"):
                        if text := _text(message):
                            emitted += len(text)
                            if budget:
                                budget.check_output(emitted)
                            yield _event("message.delta", request_id, text=text)
        text = _final(final_state)
        if budget:
            budget.check_output(len(text))
        yield _event("message.completed", request_id, text=text)
        yield _event("request.completed", request_id)
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        yield _event("request.failed", request_id, code=error_code(exc, budget))


def error_code(exc, budget=None):
    current = trace.get_current_span()
    current.set_attribute("request.error_type", safe_name(type(exc).__name__))
    cause = getattr(exc, "__cause__", None) or getattr(exc, "__context__", None)
    if cause is not None:
        current.set_attribute("request.error_cause_type", safe_name(type(cause).__name__))
    if (isinstance(exc, (BudgetExceeded, TimeoutError, TimeoutException))
            or type(exc).__name__ == "APITimeoutError"
            or (budget and budget.exceeded)):
        return "limit_reached"
    if type(exc).__name__ == "GraphRecursionError":
        return "limit_reached"
    status = getattr(exc, "status_code", None)
    if status == 429:
        return "provider_rate_limit"
    if isinstance(status, int) and 500 <= status < 600:
        return "provider_unavailable"
    return "agent_error"


def create_app(config_path: Path | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app):
        # Read local .env before opening the database, without requiring LLM keys.
        from dotenv import load_dotenv
        from empath.config import ROOT

        load_dotenv(ROOT / ".env", override=False)
        app.state.auth = Auth.from_env()
        app.state.limits = Limits.from_env()
        app.state.journal = await open_journal()
        provider = setup_telemetry()
        try:
            async with open_checkpointer() as saver:
                app.state.checkpointer = saver
                yield
        finally:
            if provider:
                for item in provider:
                    item.shutdown()

    app = FastAPI(title="Empath", version="0.15.1", lifespan=lifespan)
    app.add_middleware(RequestTelemetry)
    app.state.checkpointer = None
    active = set()
    running = set()
    path = config_path or Path(os.getenv("EMPATH_CONFIG", "configs/default.yml"))

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request, _exc):
        return JSONResponse(status_code=422, content={"detail": "Invalid request"})

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    from empath.apps.nimbusdesk.contracts import Confirmation
    from empath.apps.nimbusdesk.tools import call

    @app.get("/nimbusdesk/proposals/latest")
    async def latest_proposal(request: Request):
        identity = app.state.auth.authenticate(request.headers.get("Authorization"))
        return await run_in_threadpool(call, "GET", "/proposals/latest", identity)

    @app.post("/nimbusdesk/confirm")
    async def confirm_proposal(body: Confirmation, request: Request):
        identity = app.state.auth.authenticate(request.headers.get("Authorization"))
        return await run_in_threadpool(call, "POST", "/tickets/confirm", identity,
                                       body.model_dump(mode="json"))

    @observed("agent.prepare")
    def prepare(prompt: str, identity, config=None, budget=None):
        config = config if config is not None else load_config(path)
        if budget is not None and hasattr(config, "agent"):
            budget.telemetry.prompt_version = prompt_version(config)
        saver = app.state.checkpointer
        options = {}
        if saver is not None:
            options["checkpointer"] = saver
        if identity is not None:
            options["identity"] = identity
        if getattr(config, "memory", None) is not None:
            if identity is None:
                raise PermissionError("Memory requires authentication")
            options["memory_facts"] = longterm.search(identity, prompt[:4000], config.memory)
        agent = create_agent(config, **options)
        return agent, build_input(config, prompt)

    async def memory_operation(request, operation, *args, needs_config=True):
        identity = app.state.auth.authenticate(request.headers.get("Authorization"))
        if identity is None:
            raise HTTPException(401, "Memory requires authentication")
        try:
            cfg = await run_in_threadpool(load_config, path)
            if cfg.memory is None:
                raise HTTPException(503, "Memory is disabled")
            if not os.getenv("EMPATH_DATABASE_URL"):
                raise HTTPException(503, "Memory storage is disabled")
            params = (*args, cfg.memory) if needs_config else args
            return await run_in_threadpool(operation, identity, *params)
        except longterm.FactConflict:
            raise HTTPException(409, "Fact unavailable or version conflict") from None
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(503, "Memory unavailable") from None

    @app.post("/memory/facts", status_code=201)
    async def save_fact(body: longterm.FactInput, request: Request):
        return await memory_operation(request, longterm.save, body.content)

    @app.post("/memory/search")
    async def search_facts(body: longterm.FactSearch, request: Request):
        return await memory_operation(request, longterm.search, body.query)

    @app.put("/memory/facts/{fact_id}")
    async def update_fact(fact_id: UUID, body: longterm.FactUpdate, request: Request):
        return await memory_operation(request, longterm.update, fact_id, body.content, body.version)

    @app.delete("/memory/facts/{fact_id}")
    async def delete_fact(fact_id: UUID, request: Request, version: int = Query(ge=1)):
        return await memory_operation(request, longterm.delete, fact_id, version, needs_config=False)

    @app.post("/memory/rebuild")
    async def rebuild_memory(request: Request):
        return await memory_operation(request, longterm.rebuild)

    def conversation(body):
        if app.state.checkpointer is None:
            if body.conversation_id is not None:
                raise HTTPException(503, "Conversation storage is disabled")
            return None
        return body.conversation_id or uuid4()

    async def guarded_stream(body, request_id, conversation_id, identity, budget):
        thread = thread_key(identity, conversation_id)
        try:
            async with capacity(running, budget.limits.max_concurrency, request_id):
                async with conversation_guard(active, thread):
                    agent, payload = await budget.wait(
                        lambda: run_in_threadpool(prepare, body.prompt, identity, None, budget))
                    with span("agent.attempt", attempt=1):
                        async with aclosing(stream_events(
                            agent, payload, request_id, conversation_id,
                            thread=thread, budget=budget
                        )) as events:
                            async for event in events:
                                yield event
        except HTTPException as exc:
            code = "conversation_busy" if exc.status_code == 409 else "server_busy"
            yield _event("request.failed", request_id, code=code)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            yield _event("request.failed", request_id, code=error_code(exc, budget))

    @app.get("/requests/{request_id}")
    async def request_status(request_id: str, request: Request):
        identity = app.state.auth.authenticate(request.headers.get("Authorization"))
        return await app.state.journal.get(identity, request_id)

    def replay(row):
        if row["status"] != "completed":
            raise HTTPException(409, "Previous request did not complete",
                                headers={"X-Request-ID": row["request_id"]})
        return ChatResponse.model_validate(row["result"])

    async def claim(body, request, identity):
        with span("journal.claim"):
            return await app.state.journal.claim(
                identity, request.headers.get("Idempotency-Key"), body)

    @app.post("/chat", response_model=ChatResponse)
    async def chat(body: ChatRequest, request: Request):
        identity = app.state.auth.authenticate(request.headers.get("Authorization"))
        conversation_id = conversation(body)
        thread = thread_key(identity, conversation_id)
        budget = Budget(app.state.limits)
        row, fresh = await claim(body, request, identity)
        from opentelemetry import trace
        trace.get_current_span().set_attribute("request.id", row["request_id"])
        if not fresh:
            with span("journal.replay"):
                return replay(row)
        request_id = row["request_id"]
        journal = app.state.journal
        try:
            async with capacity(running, budget.limits.max_concurrency, request_id):
                async with conversation_guard(active, thread):
                    # Only today's explicitly read-only profiles may retry the whole graph.
                    attempts = 1
                    cfg = None
                    if thread is None and budget.limits.max_readonly_attempts > 1:
                        cfg = await budget.wait(lambda: run_in_threadpool(load_config, path))
                        if all(set(a.tools) <= {"calculate_sum", "search_knowledge"}
                               for a in [cfg.agent, *cfg.agent.subagents]):
                            attempts = budget.limits.max_readonly_attempts
                    result = await invoke_readonly(
                        budget, lambda: run_in_threadpool(prepare, body.prompt, identity, cfg, budget),
                        thread, attempts=attempts)
                    text = _final(result)
                    budget.check_output(len(text))
                    response = ChatResponse(request_id=request_id,
                                            conversation_id=conversation_id, text=text)
                    await journal.finish(row, "completed", response.model_dump(mode="json"))
                    return response
        except asyncio.CancelledError:
            with CancelScope(shield=True):
                await journal.finish(row, "cancelled", error="cancelled")
            raise
        except HTTPException as exc:
            await journal.finish(row, "failed", error=str(exc.status_code))
            exc.headers = {**(exc.headers or {}), "X-Request-ID": request_id}
            raise
        except Exception as exc:
            code = error_code(exc, budget)
            await journal.finish(row, "failed", error=code)
            status = {"limit_reached": 504, "provider_rate_limit": 429,
                      "provider_unavailable": 503}.get(code, 502)
            raise HTTPException(status, code, headers={"X-Request-ID": request_id}) from None
        finally:
            budget.telemetry.close()
            summary(event="execution", request_id=request_id, model_calls=budget.models, tool_calls=budget.tools, input_tokens=budget.telemetry.tokens_in, output_tokens=budget.telemetry.tokens_out, usage_reports=budget.telemetry.usage_reports, **budget.telemetry.totals())

    async def recorded_stream(body, row, cid, identity, budget):
        request_id = row["request_id"]
        journal = app.state.journal
        terminal = False
        try:
            async with aclosing(guarded_stream(body, request_id, cid, identity, budget)) as events:
                async for event in events:
                    name, data = event.splitlines()[:2]
                    value = json.loads(data[6:])
                    if name == "event: message.completed":
                        response = ChatResponse(request_id=request_id, conversation_id=cid,
                                                text=value["text"])
                        await journal.finish(row, "completed", response.model_dump(mode="json"))
                        terminal = True
                    elif name == "event: request.failed":
                        await journal.finish(row, "failed", error=value["code"])
                        terminal = True
                    yield event
        finally:
            budget.telemetry.close()
            summary(event="execution", request_id=request_id, model_calls=budget.models, tool_calls=budget.tools, input_tokens=budget.telemetry.tokens_in, output_tokens=budget.telemetry.tokens_out, usage_reports=budget.telemetry.usage_reports, **budget.telemetry.totals())
            if not terminal:
                with CancelScope(shield=True):
                    await journal.finish(row, "cancelled", error="stream_closed")

    async def replay_stream(response):
        rid = response.request_id
        yield _event("request.started", rid, conversation_id=str(response.conversation_id) if response.conversation_id else None)
        yield _event("message.completed", rid, text=response.text)
        yield _event("request.completed", rid)

    @app.post("/chat/stream")
    async def chat_stream(body: ChatRequest, request: Request):
        identity = app.state.auth.authenticate(request.headers.get("Authorization"))
        conversation_id = conversation(body)
        thread = thread_key(identity, conversation_id)
        budget = Budget(app.state.limits)
        row, fresh = await claim(body, request, identity)
        from opentelemetry import trace
        trace.get_current_span().set_attribute("request.id", row["request_id"])
        if not fresh:
            with span("journal.replay"):
                events = replay_stream(replay(row))
        else:
            if thread in active or len(running) >= budget.limits.max_concurrency:
                busy = thread in active
                await app.state.journal.finish(row, "failed", error="conversation_busy" if busy else "server_busy")
                raise HTTPException(409 if busy else 429, "Conversation is busy" if busy else "Server busy")
            events = recorded_stream(body, row, conversation_id, identity, budget)
        return StreamingResponse(events, media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    return app


app = create_app()
