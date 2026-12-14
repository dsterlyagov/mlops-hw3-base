"""Metadata-only telemetry; never export message bodies or exception text."""
import json
import re
import hashlib
from decimal import Decimal, InvalidOperation
import logging
import os
import time
from contextlib import contextmanager
from functools import wraps
from threading import Lock

from opentelemetry import metrics, trace
from opentelemetry.trace import Status, StatusCode

logger = logging.getLogger("empath.telemetry")
meter = metrics.get_meter("empath")
requests = meter.create_counter("empath.requests")
latency = meter.create_histogram("empath.request.duration", unit="ms")
ttft = meter.create_histogram("empath.request.ttft", unit="ms")
calls = meter.create_counter("empath.agent.calls")
tokens = meter.create_counter("empath.llm.tokens")


def setup():
    if os.getenv("EMPATH_OTEL", "0") != "1":
        return None
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        logger.addHandler(logging.StreamHandler())
        logger.propagate = False
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor
    provider = TracerProvider(resource=Resource.create({"service.name": "empath"}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(provider)
    from opentelemetry.sdk.metrics import MeterProvider
    from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader, ConsoleMetricExporter
    meter_provider = MeterProvider(metric_readers=[PeriodicExportingMetricReader(ConsoleMetricExporter())])
    metrics.set_meter_provider(meter_provider)
    return (provider, meter_provider)


@contextmanager
def span(name, **attrs):
    with trace.get_tracer("empath").start_as_current_span(
        name, attributes=attrs, record_exception=False, set_status_on_exception=False
    ) as current:
        try:
            yield current
        except BaseException:
            current.set_status(Status(StatusCode.ERROR))
            raise


def observed(name):
    def decorate(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            with span(name) as current:
                result = fn(*args, **kwargs)
                if name == "rag.search":
                    current.set_attribute("retrieval.count", len(result["sources"]))
                    if os.getenv("EMPATH_EVALUATION") == "1":
                        current.set_attribute("eval.delivered_sources", json.dumps([
                            {k: item[k] for k in ("document_id", "version", "chunk_id")}
                            for item in result["sources"]]))
                elif name == "memory.search":
                    current.set_attribute("retrieval.count", len(result))
                    if os.getenv("EMPATH_EVALUATION") == "1":
                        current.set_attribute("eval.memory_ids", json.dumps([item["id"] for item in result]))
                return result
        return wrapped
    return decorate


def prompt_version(config):
    """Fingerprint trusted prompt and skill files, never user memory or input."""
    from empath.config import ROOT
    digest = hashlib.sha256()
    for agent in [config.agent, *config.agent.subagents]:
        digest.update((ROOT / agent.system_prompt).read_bytes())
        for name in sorted(agent.skills):
            digest.update((ROOT / "skills" / name / "SKILL.md").read_bytes())
    return digest.hexdigest()


def calculate_cost(model, reports, pricing):
    """Rates in USD per million; require explicit cache accounting semantics."""
    if not isinstance(model, str) or model not in pricing:
        return None, "pricing_not_configured"
    try:
        rate = pricing[model]
        total = Decimal(0)
        for usage in reports:
            details = usage.get("input_token_details") or {}
            if not isinstance(details, dict):
                return None, "invalid_usage"
            if not {"cache_read", "cache_creation"}.issubset(details) and rate.get("require_cache_details", True):
                return None, "cache_usage_unavailable"
            read = details.get("cache_read", 0)
            write = details.get("cache_creation", 0)
            if any(type(n) is not int or n < 0 for n in (read, write)):
                return None, "invalid_usage"
            # LangChain normalized usage: cache tokens are subsets of input_tokens.
            normal = usage["input_tokens"] - read - write
            if normal < 0:
                return None, "invalid_usage"
            for key, n in (("input", normal), ("cache_read", read),
                           ("cache_creation", write), ("output", usage["output_tokens"])):
                r = Decimal(str(rate[key]))
                if not r.is_finite() or r < 0:
                    return None, "invalid_pricing"
                total += r * n / 1_000_000
        return float(total), "estimated"
    except (KeyError, TypeError, ValueError, InvalidOperation, OverflowError):
        return None, "invalid_pricing"


def load_pricing():
    # Explicit opt-in; no invented or stale provider prices.
    raw = os.getenv("EMPATH_LLM_PRICING", "{}")
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except ValueError:
        return {}


def safe_name(value):
    return value if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_.:/-]{1,128}", value) else "unknown"


class Calls:
    def __init__(self):
        self.lock = Lock()
        self.runs = {}
        self.tokens_in = self.tokens_out = self.usage_reports = 0
        self.root = trace.get_current_span()
        self.pricing = load_pricing()
        self.prompt_version = None
        self.attempt = 1
        self.cost_usd = 0.0
        self.cost_reports = 0
        self.cache_read = self.cache_creation = 0
        self.tracer = trace.get_tracer("empath")

    def start(self, kind, run_id, parent_run_id=None, **kwargs):
        with self.lock:
            parent = self.runs.get(parent_run_id)
            ctx = trace.set_span_in_context(parent[0] if parent else self.root)
            s = self.tracer.start_span(kind, context=ctx)
            s.set_attribute("agent.attempt", self.attempt)
            if self.prompt_version:
                s.set_attribute("prompt.version", self.prompt_version)
            if kind == "tool.call":
                s.set_attribute("tool.name", safe_name(kwargs.get("tool_name")))
                if os.getenv("EMPATH_EVALUATION") == "1":
                    # Only synthetic fixtures; allowlist identifiers, never free-form arguments.
                    from empath.evaluation.evidence import tool_arguments
                    selected = tool_arguments(kwargs.get("inputs"), kwargs.get("eval_input_str"))
                    s.set_attribute("eval.tool_arguments", json.dumps(selected))
            if kind == "llm.call":
                params = kwargs.get("invocation_params") or {}
                model = params.get("model_name") or params.get("model")
                if isinstance(model, str):
                    s.set_attribute("llm.model", safe_name(model))
                for key in ("temperature", "max_tokens", "top_p"):
                    if isinstance(params.get(key), (int, float)):
                        s.set_attribute("llm."+key, params[key])
                if params.get("reasoning_effort") in ("low", "high", "max"):
                    s.set_attribute("llm.reasoning_effort", params["reasoning_effort"])
                s.set_attribute("llm.cost_status", "usage_unavailable")
            self.runs[run_id] = (s, time.monotonic(), False, kind, model if kind == "llm.call" else None)

    def tool_result(self, run_id, evidence):
        with self.lock:
            if run_id in self.runs:
                self.runs[run_id][0].set_attribute("eval.tool_result", json.dumps(evidence))
        return evidence.get("error") is True

    def token(self, run_id, token):
        if not token or not token.strip():
            return
        with self.lock:
            if run_id in self.runs:
                s, start, seen, kind, model = self.runs[run_id]
                if not seen:
                    s.set_attribute("llm.ttft_ms", (time.monotonic()-start)*1000)
                    self.runs[run_id] = (s, start, True, kind, model)

    def end(self, run_id, result=None, failed=False, error_type=None):
        with self.lock:
            entry = self.runs.pop(run_id, None)
            if not entry:
                return
            s, _, _, kind, model = entry
            if kind == "llm.call":
                s.set_attribute("llm.outcome", "error" if failed else "success")
                if failed:
                    s.set_attribute("llm.error_type", safe_name(error_type or "UnfinishedCall"))
            if kind == "tool.call":
                s.set_attribute("tool.outcome", "error" if failed else "success")
                if failed and error_type:
                    s.set_attribute("tool.error_type", safe_name(error_type))
            if result is not None:
                usage = [getattr(getattr(g, "message", None), "usage_metadata", None)
                         for group in getattr(result, "generations", []) for g in group]
                reports = [u for u in usage if isinstance(u, dict) and
                           all(type(u.get(k)) is int and u[k]>=0 for k in ("input_tokens", "output_tokens"))]
                if reports:
                    i = sum(u["input_tokens"] for u in reports)
                    o = sum(u["output_tokens"] for u in reports)
                    self.tokens_in += i
                    self.tokens_out += o
                    self.usage_reports += 1
                    s.set_attribute("llm.input_tokens", i)
                    s.set_attribute("llm.output_tokens", o)
                    for key in ("cache_read", "cache_creation"):
                        values = [(u.get("input_token_details") or {}).get(key) for u in reports
                                  if isinstance(u.get("input_token_details"), dict)]
                        if values and all(type(v) is int and v >= 0 for v in values):
                            count = sum(values)
                            setattr(self, key, getattr(self, key) + count)
                            s.set_attribute("llm." + key + "_tokens", count)
                    cost, status = calculate_cost(model, reports, self.pricing)
                    s.set_attribute("llm.cost_status", status)
                    if cost is not None:
                        self.cost_usd += cost
                        self.cost_reports += 1
                        s.set_attribute("llm.cost_usd", cost)
            if failed:
                s.set_status(Status(StatusCode.ERROR))
            s.end()

    def totals(self):
        return {"cache_read_tokens": self.cache_read, "cache_creation_tokens": self.cache_creation,
                "estimated_cost_usd": self.cost_usd if self.cost_reports else None,
                "cost_complete": self.cost_reports == self.usage_reports and self.cost_reports > 0,
                "cost_reports": self.cost_reports}

    def close(self):
        for key in list(self.runs):
            self.end(key, failed=True)


def summary(**data):
    # All callers pass only fixed labels, server identifiers and numeric counters.
    logger.info(json.dumps(data, ensure_ascii=True))
    if data.get("event") == "execution":
        calls.add(data["model_calls"], {"kind": "model"})
        calls.add(data["tool_calls"], {"kind": "tool"})
        tokens.add(data["input_tokens"], {"direction": "input"})
        tokens.add(data["output_tokens"], {"direction": "output"})


class RequestTelemetry:
    """ASGI boundary: includes authentication, journal, and actual stream sending."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http' or scope['path'] not in ('/chat', '/chat/stream'):
            await self.app(scope, receive, send)
            return
        start = time.monotonic()
        first = None
        status = 500
        outcome = 'incomplete'
        streaming = scope['path'] == '/chat/stream'
        request_id = None
        pending = b""
        with span('chat.request', **{'http.route': scope['path']}) as root:
            async def tracked_send(message):
                nonlocal first, status, outcome, request_id, pending
                await send(message)
                if message['type'] == 'http.response.start':
                    status = message['status']
                    for key, value in message.get('headers', []):
                        if key.lower() == b'x-request-id':
                            request_id = value.decode('ascii', errors='ignore')
                if message['type'] == 'http.response.body' and status == 200:
                    body = message.get('body', b'')
                    try:
                        if streaming:
                            pending += body
                            frames = pending.split(b'\n\n')
                            pending = frames.pop()
                            if len(pending) > 1_000_000:
                                pending = b''
                            for frame in frames:
                                frame = frame.decode()
                                lines = frame.splitlines()
                                if len(lines) < 2:
                                    continue
                                name = lines[0]
                                data = json.loads(lines[1][6:])
                                request_id = data.get('request_id', request_id)
                                if name in ('event: message.delta', 'event: message.completed') and data.get('text', '').strip() and first is None:
                                    first = time.monotonic() - start
                                if name == 'event: request.completed':
                                    outcome = 'completed'
                                elif name == 'event: request.failed':
                                    outcome = 'limit' if data.get('code') == 'limit_reached' else 'failed'
                        else:
                            data = json.loads(body)
                            request_id = data.get('request_id')
                            if data.get('text', '').strip():
                                first = time.monotonic() - start
                            outcome = 'completed'
                    except (ValueError, UnicodeError, TypeError):
                        pass
            try:
                await self.app(scope, receive, tracked_send)
                if status >= 400:
                    outcome = 'failed'
                if status == 504:
                    outcome = 'limit'
            except BaseException as exc:
                if type(exc).__name__ in ('CancelledError', 'GeneratorExit'):
                    outcome = 'cancelled'
                raise
            finally:
                duration = time.monotonic()-start
                root.set_attribute('request.outcome', outcome)
                root.set_attribute('http.status_code', status)
                if request_id:
                    root.set_attribute('request.id', request_id)
                if first is not None:
                    root.set_attribute('request.ttft_ms', first*1000)
                if outcome != 'completed':
                    root.set_status(Status(StatusCode.ERROR))
                labels = {'route': scope['path'], 'outcome': outcome}
                requests.add(1, labels)
                latency.record(duration*1000, labels)
                if first is not None:
                    ttft.record(first*1000, labels)
                summary(event='request', request_id=request_id, outcome=outcome,
                        status=status, duration_ms=duration*1000,
                        ttft_ms=None if first is None else first*1000)
