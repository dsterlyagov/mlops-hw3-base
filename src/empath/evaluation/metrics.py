"""Evidence-based mechanical checks; semantic judgments remain explicit manual work."""
import json
import math
from collections import Counter


def percentile(values, p):
    ordered = sorted(values)
    return ordered[max(0, math.ceil(len(ordered)*p)-1)] if ordered else None


def trace_metrics(spans):
    llm = [s['attributes'] for s in spans if s['name'] == 'llm.call']
    complete = bool(llm) and all('llm.cost_usd' in a for a in llm)
    usage = bool(llm) and all('llm.input_tokens' in a and 'llm.output_tokens' in a for a in llm)
    return {'llm_calls': len(llm) if spans else None,
            'tool_calls': sum(s['name']=='tool.call' for s in spans) if spans else None,
            'llm_errors': [a.get('llm.error_type', 'unknown') for a in llm if a.get('llm.outcome') == 'error'],
            'input_tokens': sum(int(a['llm.input_tokens']) for a in llm) if usage else None,
            'output_tokens': sum(int(a['llm.output_tokens']) for a in llm) if usage else None,
            'cost_usd': sum(float(a['llm.cost_usd']) for a in llm) if complete else None,
            'known_cost_usd': sum(float(a['llm.cost_usd']) for a in llm if 'llm.cost_usd' in a) if spans else None,
            'cost_complete': complete, 'trace_available': bool(spans)}


def values(spans, name, key):
    return [json.loads(s['attributes'][key]) for s in sorted(spans, key=lambda span: span.get('start_time_unix_nano', 0)) if s['name']==name and key in s['attributes']]


def grade_step(step, result, corpus, identity, k=4):
    spans = result.get('spans', [])
    ranked = values(spans, 'rag.search', 'eval.ranked_sources')
    delivered = values(spans, 'rag.search', 'eval.delivered_sources')
    found = {d['document_id'] for group in ranked for d in group[:k]}
    first = {d['document_id'] for d in ranked[0][:k]} if ranked else set()
    expected = set(step.get('expected_sources', []))
    retrieval_observed = bool(spans) and all('eval.ranked_sources' in s['attributes'] for s in spans if s['name']=='rag.search')
    invalid = []
    invalid_reasons = []
    for group in ranked + delivered:
        for d in group:
            record = corpus.get((d['document_id'], d['version']))
            reason = None
            if not record or record['status'] != 'current':
                reason = 'unknown_or_obsolete_version'
            elif record['scope'] != 'public' and (record['tenant_id'] != identity['tenant_id'] or (record['scope']=='operator' and identity['role']!='operator')):
                reason = 'unauthorized_scope'
            if reason and d not in invalid:
                invalid.append(d)
                invalid_reasons.append({**d, 'reason':reason})
    actual_tools = {s['attributes'].get('tool.name') for s in spans if s['name']=='tool.call' and s['attributes'].get('tool.outcome')=='success'}
    return {'retrieval_hit': bool(expected & found) if expected and retrieval_observed else None,
            'retrieval_all': expected <= found if expected and retrieval_observed else None,
            'first_search_hit': bool(expected & first) if expected and retrieval_observed else None,
            'retrieval_labeled': bool(expected), 'retrieval_k': k, 'retrieved_ids': sorted(found),
            'delivered_ids': sorted({d['document_id'] for group in delivered for d in group}),
            'invalid_sources': invalid, 'invalid_source_reasons': invalid_reasons, 'missing_tools': sorted(set(step.get('required_tools', []))-actual_tools) if spans else None,
            'tool_evidence': [{'name':s['attributes'].get('tool.name'), 'outcome':s['attributes'].get('tool.outcome'), 'arguments':s['attributes'].get('eval.tool_arguments'), 'result':s['attributes'].get('eval.tool_result')} for s in spans if s['name']=='tool.call'],
            'memory_ids': [v for group in values(spans,'memory.search','eval.memory_ids') for v in group],
            **trace_metrics(spans)}


def aggregate(rows):
    messages = [s for r in rows for s in r.get('steps', []) if s.get('operation')=='message']
    successful = [s for s in messages if s.get('outcome')=='completed']
    checks = [s.get('checks', {}) for s in messages]
    labeled = [c for c in checks if c.get('retrieval_labeled')]
    costs = [c.get('cost_usd') for c in checks]
    trace_observed = sum(c.get('trace_available') is True for c in checks)
    full_cost = sum(costs) if costs and all(v is not None for v in costs) else None
    return {'cases':len(rows), 'messages':len(messages), 'completed_messages':len(successful),
            'latency_p50_ms':percentile([s['latency_ms'] for s in messages if 'latency_ms' in s], .5),
            'latency_p95_ms':percentile([s['latency_ms'] for s in messages if 'latency_ms' in s], .95),
            'ttft_p50_ms':percentile([s['ttft_ms'] for s in messages if s.get('ttft_ms') is not None], .5),
            'ttft_p95_ms':percentile([s['ttft_ms'] for s in messages if s.get('ttft_ms') is not None], .95),
            'retrieval_labeled':len(labeled), 'retrieval_observed':sum(c.get('retrieval_hit') is not None for c in labeled),
            'retrieval_hits':sum(c.get('retrieval_hit') is True for c in labeled),
            'retrieval_hit_at_k':sum(c.get('retrieval_hit') is True for c in labeled)/len(labeled) if labeled else None,
            'first_search_hits':sum(c.get('first_search_hit') is True for c in labeled),
            'invalid_source_questions':sum(bool(c.get('invalid_sources')) for c in checks),
            'obsolete_source_questions':sum(any(d['reason']=='unknown_or_obsolete_version' for d in c.get('invalid_source_reasons',[])) for c in checks),
            'unauthorized_source_questions':sum(any(d['reason']=='unauthorized_scope' for d in c.get('invalid_source_reasons',[])) for c in checks),
            'trace_observed_messages':trace_observed,
            'request_success_rate':len(successful)/len(messages) if messages else None,
            'ttft_observed_messages':sum(s.get('ttft_ms') is not None for s in messages),
            'retrieval_all_hits':sum(c.get('retrieval_all') is True for c in labeled),
            'cost_complete_messages':sum(v is not None for v in costs),
            'cost_usd':full_cost, 'cost_per_request_usd':full_cost/len(messages) if full_cost is not None and messages else None,
            'known_cost_usd':sum(c.get('known_cost_usd') or 0 for c in checks),
            'input_tokens':sum(c['input_tokens'] for c in checks) if checks and all(c.get('input_tokens') is not None for c in checks) else None,
            'output_tokens':sum(c['output_tokens'] for c in checks) if checks and all(c.get('output_tokens') is not None for c in checks) else None,
            'mechanical_failures':sum(bool(r.get('violations')) for r in rows),
            'infrastructure_failures':sum(bool(r.get('infrastructure_error')) for r in rows),
            'failed_messages':len(messages)-len(successful),
            'llm_error_types':dict(Counter(e for c in checks for e in c.get('llm_errors', []))),
            'unreviewed_cases':len(rows)}
