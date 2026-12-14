"""Executed inside isolated Empath container via python -c; JSON lines on stdout."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
import sys
import time
from uuid import uuid4
import httpx
from empath.evaluation.worker import headers, stream
from empath.jaeger import fetch


def emit(kind, **data):
    print(json.dumps({'kind':kind, **data}, ensure_ascii=False), flush=True)


def main():
    if os.getenv('EMPATH_EVALUATION') != '1':
        raise RuntimeError('isolated evaluation stack required')
    plan = json.load(sys.stdin)
    concurrency = plan['concurrency']
    prompts = plan['prompts']
    def run(i, item, phase, origin):
        begin = time.monotonic()
        with httpx.Client(base_url='http://127.0.0.1:8000', headers=headers(item['user_id']), timeout=150, trust_env=False) as client:
            result = stream(client, item['prompt'], str(uuid4()))
        end = time.monotonic()
        return {'index':i, 'phase':phase, 'prompt_id':item['id'], 'user_id':item['user_id'],
                'started_offset_ms':(begin-origin)*1000, 'finished_offset_ms':(end-origin)*1000, **result}
    all_rows = []
    warm_start = time.monotonic()
    for i,item in enumerate(prompts):
        row = run(i, item, 'warmup', warm_start)
        all_rows.append(row); emit('measurement', row=row)
    start = time.monotonic()
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = [pool.submit(run, i, prompts[i%len(prompts)], 'measured', start) for i in range(plan['requests'])]
        for future in as_completed(futures):
            row=future.result(); all_rows.append(row); emit('measurement', row=row)
    emit('timing', measured_wall_seconds=time.monotonic()-start)
    # Trace retrieval deliberately outside the measured interval.
    request_ids = {r['request_id'] for r in all_rows if r.get('request_id')}
    grouped = {}
    for _ in range(8):
        try:
            spans = fetch('http://jaeger:16686', 'POST /chat/stream', 1, 50)['spans']
            for rid in request_ids - grouped.keys():
                ids = {s['trace_id'] for s in spans if s['name']=='chat.request' and s['attributes'].get('request.id')==rid}
                selected = [s for s in spans if s['trace_id'] in ids]
                if len(ids)==1 and selected and not any(s['missing_parent'] for s in selected):
                    grouped[rid] = selected
        except (httpx.HTTPError, ValueError, KeyError):
            pass
        if request_ids <= grouped.keys(): break
        time.sleep(1)
    emit('traces', traces=grouped)


if __name__=='__main__':
    try:
        main()
    except Exception as exc:
        emit('error', error_type=type(exc).__name__)
        raise SystemExit(1) from None
