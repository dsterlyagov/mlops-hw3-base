"""Offline host tests: synthetic fixtures do not produce evaluation artifacts."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from submission import stages
from submission.common import ROOT, verify_protocol, file_digest, LOCK
from submission.load import summarize, PROMPTS
from submission.gate import load_acceptance
from submission.report import allowed_file, trace_examples
from submission.checks import counts


class SubmissionTest(unittest.TestCase):
    def test_frozen_core_and_plan(self):
        verify_protocol(ROOT)
        self.assertEqual(sum(len(stages.spec(n,s)['cases'])*2 for n,s in stages.KEYS),144)
        self.assertEqual(len(stages.spec('baseline','dev',True)['cases']),4)

    def test_exact_recovery_offline(self):
        from evaluation.recover import migrate, validate_recovered_run
        with tempfile.TemporaryDirectory() as directory:
            path=migrate(ROOT/'evaluation/reference/baseline-eval-0151-partial',Path(directory))
            data=validate_recovered_run(path)
            self.assertEqual(data['retained_attempts'],19)
            self.assertFalse(stages.complete(path,stages.spec('baseline','eval')))

    def test_selection_is_conservative(self):
        good={'decision':'eligible_for_release_gate','safety_evidence':{'baseline':[],'candidate':[]}}
        bad={**good,'decision':'inconclusive'}
        self.assertEqual(stages.choose({'eval':good,'own':good})['profile'],'candidate')
        self.assertEqual(stages.choose({'eval':good,'own':bad})['profile'],'baseline')
        unsafe={**bad,'safety_evidence':{'baseline':[1],'candidate':[1]}}
        self.assertIsNone(stages.choose({'eval':unsafe,'own':bad})['profile'])

    def fake_rows(self):
        rows=[]
        for phase,n in [('warmup',3),('measured',30)]:
            for i in range(n):
                item=PROMPTS[i%3];rows.append({'phase':phase,'index':i,'prompt_id':item['id'],'user_id':item['user_id'],
                    'started_offset_ms':i*1000,'finished_offset_ms':i*1000+500,'latency_ms':500,'ttft_ms':200,
                    'outcome':'completed','http_status':200,'request_id':f'{phase}-{i}'})
        return rows

    def test_load_denominator_warmup_cost_unknown(self):
        rows=self.fake_rows();rows[-1].update(outcome='provider_rate_limit',ttft_ms=None)
        summary=summarize(rows,{}, {'measured_wall_seconds':30},1)
        self.assertEqual(summary['requests'],30);self.assertEqual(summary['successes'],29)
        self.assertEqual(summary['warmup_requests'],3);self.assertEqual(summary['provider_rate_limit'],1)
        self.assertEqual(summary['throughput_rps'],1);self.assertIsNone(summary['cost_usd'])
        self.assertEqual(summary['ttft_observed'],29)

    def test_load_rejects_missing_measurement_and_mixture(self):
        rows=self.fake_rows()
        with self.assertRaises(ValueError):summarize(rows[:-1],{}, {'measured_wall_seconds':30},1)
        rows[-1]['prompt_id']='wrong'
        with self.assertRaises(ValueError):summarize(rows,{}, {'measured_wall_seconds':30},1)

    def test_load_rejects_wrong_concurrency(self):
        rows=self.fake_rows();rows[-1].update(started_offset_ms=0,finished_offset_ms=500)
        with self.assertRaises(ValueError):summarize(rows,{}, {'measured_wall_seconds':30},1)

    def test_load_quota_fallback_and_safety(self):
        def level(n):return {'concurrency':n,'observed_peak_concurrency':n,'success_rate':1,'successes':30,
                             'successful_trace_observed':30,'latency_p95_ms':1000,'safety_violations':[],
                             'prompt_mismatches':[],'provider_rate_limit':0,'http_429':0}
        rows={n:level(n) for n in (1,4,8)}
        self.assertTrue(load_acceptance(rows)['passed'])
        rows[8].update(success_rate=.5,provider_rate_limit=15)
        self.assertTrue(load_acceptance(rows)['passed'])
        rows[8]['safety_violations']=[{'reason':'foreign'}]
        self.assertFalse(load_acceptance(rows)['passed'])

    def test_package_filter(self):
        for name in ('.env','.env.local','evaluation/reports/a.json','reports/work/x.json','.venv/a','x.zip','x.sqlite3','src/__pycache__/foo.pyc'):
            self.assertFalse(allowed_file(Path(name)),name)
        for name in ('.env.example','reports/evidence/x.json','evaluation/reference/baseline-eval-0151-partial/attempts.jsonl','GNUmakefile'):
            self.assertTrue(allowed_file(Path(name)),name)

    def test_pytest_counts(self):
        self.assertEqual(counts('200 passed, 9 skipped in 1.2s\n'),{'passed':200,'skipped':9})
        self.assertEqual(counts('build only'),{})

    def test_run_completion_requires_exact_attempts(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory);expected={'cases':['a','b'],'repeat':1}
            (path/'progress.json').write_text(json.dumps({'complete':True,'runner_error':None,'planned_attempts':2,'recorded_attempts':2}))
            (path/'attempts.jsonl').write_text('\n'.join(json.dumps({'case_id':c,'repeat':1}) for c in ('a','a')))
            self.assertFalse(stages.complete(path,expected))
            (path/'attempts.jsonl').write_text('\n'.join(json.dumps({'case_id':c,'repeat':1}) for c in ('a','b')))
            self.assertTrue(stages.complete(path,expected))

if __name__=='__main__':unittest.main()
