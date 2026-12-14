"""Read-only Jaeger v3 export: metadata summaries, not raw request contents."""
import argparse
import json
from datetime import datetime, timedelta, timezone

import httpx


def _spans(value):
    if isinstance(value, dict):
        if 'spanId' in value and 'traceId' in value and 'name' in value:
            yield value
        else:
            for child in value.values():
                yield from _spans(child)
    elif isinstance(value, list):
        for child in value:
            yield from _spans(child)


def summarize(payload):
    spans = {(s['traceId'], s['spanId']): s for s in _spans(payload)}
    result = []
    for (tid, sid), s in spans.items():
        parent = s.get('parentSpanId')
        duration = (int(s['endTimeUnixNano']) - int(s['startTimeUnixNano'])) / 1e6
        attrs = {}
        for a in s.get('attributes') or []:
            key = a.get('key', '')
            if key in {'request.id', 'request.outcome', 'request.ttft_ms', 'http.status_code',
                       'http.response.status_code', 'tool.name', 'tool.outcome', 'tool.error_type',
                       'llm.outcome', 'llm.error_type', 'request.error_type', 'request.error_cause_type',
                       'llm.model', 'llm.input_tokens', 'llm.output_tokens', 'llm.cache_read_tokens',
                       'llm.cache_creation_tokens', 'llm.cost_usd', 'llm.cost_status', 'llm.ttft_ms',
                       'prompt.version', 'agent.attempt', 'retrieval.count',
                       'eval.ranked_sources', 'eval.delivered_sources', 'eval.memory_ids', 'eval.tool_arguments', 'eval.tool_result'}:
                value = a.get('value', {})
                attrs[key] = next(iter(value.values()), None)
        result.append({'trace_id': tid, 'span_id': sid, 'parent_span_id': parent,
                       'missing_parent': bool(parent and (tid, parent) not in spans),
                       'name': s['name'], 'start_time_unix_nano': int(s['startTimeUnixNano']), 'duration_ms': duration, 'attributes': attrs})
    return {'trace_count': len({tid for tid, _ in spans}), 'span_count': len(spans),
            'missing_parent_count': sum(s['missing_parent'] for s in result), 'spans': result}


def fetch(base_url='http://127.0.0.1:16686', operation='POST /chat', hours=24, limit=20):
    now = datetime.now(timezone.utc)
    params = {'query.serviceName': 'empath', 'query.operationName': operation,
              'query.startTimeMin': (now - timedelta(hours=hours)).isoformat(),
              'query.startTimeMax': now.isoformat(), 'query.searchDepth': limit}
    with httpx.Client(timeout=30, trust_env=False) as client:
        response = client.get(base_url.rstrip('/') + '/api/v3/traces', params=params)
        response.raise_for_status()
        # Gateway may return a JSON object or a sequence of JSON objects.
        try:
            payload = response.json()
        except ValueError:
            payload = [json.loads(line) for line in response.text.splitlines() if line.strip()]
        return summarize(payload)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', default='http://127.0.0.1:16686')
    parser.add_argument('--operation', default='POST /chat')
    parser.add_argument('--hours', type=int, default=24)
    parser.add_argument('--limit', type=int, default=20)
    args = parser.parse_args()
    print(json.dumps(fetch(args.url, args.operation, args.hours, args.limit), indent=2))


if __name__ == '__main__':
    main()
