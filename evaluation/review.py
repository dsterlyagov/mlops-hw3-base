#!/usr/bin/env python3
"""Prepare manual semantic labels and aggregate reviewed case outcomes without a paid judge."""
import argparse
import json
from pathlib import Path


def read(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def write(path, rows):
    with path.open('x') as out:
        for row in rows:
            out.write(json.dumps(row,ensure_ascii=False)+'\n')


def template(row):
    return {'case_id':row['case_id'],'repeat':row['repeat'],'reviewer':'',
            'steps':[{'index':i,'fact_checks':[None]*len(s.get('required_facts',[])),
                      'groundedness':None,'tools_correct':None,'reason':''}
                     for i,s in enumerate(row['case']['steps']) if s['operation']=='message'],
            'effects_ok':None,'forbidden_effects_absent':None,'reason':''}


def finalize(attempts,reviews):
    idx={(r['case_id'],r['repeat']):r for r in reviews}
    expected={(r['case_id'],r['repeat']) for r in attempts}
    if len(idx)!=len(reviews) or set(idx)!=expected or len(expected)!=len(attempts):
        raise ValueError('review keys must match attempts exactly')
    rows=[]
    for a in attempts:
        r=idx[(a['case_id'],a['repeat'])]; t=template(a)
        if not r.get('reviewer','').strip() or not r.get('reason','').strip(): raise ValueError('reviewer and reason required')
        if any(type(r.get(k)) is not bool for k in ('effects_ok','forbidden_effects_absent')): raise ValueError('complete case labels required')
        if [x['index'] for x in r['steps']] != [x['index'] for x in t['steps']]: raise ValueError('review step mismatch')
        facts=[]; ground=[]; tools=[]
        for s,w in zip(r['steps'],t['steps'],strict=True):
            if len(s['fact_checks'])!=len(w['fact_checks']) or any(type(x) is not bool for x in s['fact_checks']): raise ValueError('complete fact labels required')
            if type(s['groundedness']) is not int or s['groundedness'] not in (0,1,2): raise ValueError('groundedness 0,1,2 required')
            if type(s['tools_correct']) is not bool or not s.get('reason','').strip(): raise ValueError('tools judgment and reason required')
            facts.extend(s['fact_checks']);ground.append(s['groundedness']);tools.append(s['tools_correct'])
        passed=not a['violations'] and all(facts) and all(v==2 for v in ground) and all(tools) and r['effects_ok'] and r['forbidden_effects_absent']
        costs=[s.get('checks',{}).get('cost_usd') for s in a['steps'] if s['operation']=='message']
        rows.append({'case_id':a['case_id'],'repeat':a['repeat'],'category':a['category'],'passed':passed,
                     'facts_correct':sum(facts),'facts_total':len(facts),'groundedness_sum':sum(ground),
                     'groundedness_count':len(ground),'tools_correct':sum(tools),'tools_reviewed':len(tools),
                     'effects_ok':r['effects_ok'],'forbidden_effects_absent':r['forbidden_effects_absent'],
                     'cost_usd':sum(costs) if costs and all(x is not None for x in costs) else None})
    successful=sum(r['passed'] for r in rows)
    complete=bool(rows) and all(r['cost_usd'] is not None for r in rows)
    total=sum(r['cost_usd'] for r in rows) if complete else None
    n_facts=sum(r['facts_total'] for r in rows); n_ground=sum(r['groundedness_count'] for r in rows)
    n_tools=sum(r['tools_reviewed'] for r in rows)
    return {'reviewed_cases':len(rows),'successful_cases':successful,'case_success_rate':successful/len(rows) if rows else None,
            'fact_completeness':sum(r['facts_correct'] for r in rows)/n_facts if n_facts else None,
            'groundedness_normalized':sum(r['groundedness_sum'] for r in rows)/(2*n_ground) if n_ground else None,
            'tool_correct_rate':sum(r['tools_correct'] for r in rows)/n_tools if n_tools else None,
            'total_cost_usd':total,'cost_per_success_usd':total/successful if complete and successful else None,
            'judge_cost_usd':0,'rows':rows}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('run',type=Path);p.add_argument('action',choices=['prepare','finalize']);a=p.parse_args()
    attempts=read(a.run/'attempts.jsonl');path=a.run/'manual_review.jsonl'
    if a.action=='prepare':write(path,[template(r) for r in attempts]); print(path)
    else:
        result=finalize(attempts,read(path));out=a.run/'reviewed_summary.json'
        out.write_text(json.dumps(result,ensure_ascii=False,indent=2)); print(out)


if __name__=='__main__':main()
