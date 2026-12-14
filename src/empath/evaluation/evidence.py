"""Restrict evaluation trace metadata to known synthetic identifiers and numbers."""
import ast
import json

from empath.observability import safe_name


def tool_result(output):
    value = getattr(output, "content", output)
    if isinstance(value, list) and len(value) == 1 and isinstance(value[0], dict) and value[0].get("type") == "text":
        value = value[0].get("text")
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return {"available": False}
    if not isinstance(value, dict):
        return {"available": False}
    evidence = {"available": True, "error": "error" in value}
    for key in ("tenant_id", "user_id", "ticket_id", "proposal_id", "service_id", "plan", "region", "status", "priority", "incident_id", "storage_used_gib", "storage_limit_gib"):
        item = value.get(key)
        if type(item) in (int, float):
            evidence[key] = item
        elif isinstance(item, str):
            evidence[key] = safe_name(item)
    return evidence


def tool_arguments(value, fallback):
    if not isinstance(value, dict) and isinstance(fallback, str) and len(fallback) <= 4096:
        try:
            value = json.loads(fallback)
        except ValueError:
            try:
                value = ast.literal_eval(fallback)
            except (ValueError, SyntaxError, RecursionError):
                value = None
    if not isinstance(value, dict):
        return {}
    return {k: safe_name(v) for k, v in value.items()
            if k in ("ticket_id", "service_id", "priority") and isinstance(v, str)}
