"""Host-only tests: bundled observed records and mocked judge, never paid calls."""
import contextlib
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
from evaluation import review
from submission import bundled, semantic, stages
from submission.common import ROOT, check_metadata, read, load_jsonl, file_digest
from submission.import_evidence import copy_new


class RC2Test(unittest.TestCase):
    def paths(self):
        return {stages.slot(name,split):next(p for p in bundled.REFERENCE.iterdir() if p.is_dir() and stages.matches(p,stages.spec(name,split))) for name,split in stages.KEYS}

    def test_reference_restores_all_144_without_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(bundled,'RUNS',Path(tmp)):
            bundled.restore()
            self.assertEqual(sum(len(load_jsonl(p/'attempts.jsonl')) for p in Path(tmp).iterdir()),144)
            for p in Path(tmp).iterdir():review.finalize(load_jsonl(p/'attempts.jsonl'),review.read(p/'manual_review.jsonl'))
            p=next(Path(tmp).iterdir());label=p/'manual_review.jsonl';label.write_text(label.read_text()+'\n')
            modified=label.read_bytes();bundled.restore();self.assertEqual(label.read_bytes(),modified)
            raw=p/'attempts.jsonl';raw.write_bytes(raw.read_bytes()+b'\n')
            with self.assertRaisesRegex(ValueError,'local raw evidence differs'):bundled.restore()

    def test_existing_labels_never_invoke_judge(self):
        for p in self.paths().values():
            with patch.object(semantic,'settings',side_effect=AssertionError('paid path')),contextlib.redirect_stdout(io.StringIO()):
                semantic.auto_review(p,live=False)

    def test_audit_sample_balanced_and_contains_disagreements(self):
        paths=self.paths();sample=semantic.audit_sample(paths)
        self.assertEqual(len(sample),12);self.assertEqual(len(set(sample)),12)
        self.assertTrue(all(sum(row[0]==slot for row in sample)==3 for slot in paths))
        statuses={slot:{(r['case_id'],r['repeat']):r['passed'] for r in review.finalize(load_jsonl(p/'attempts.jsonl'),review.read(p/'manual_review.jsonl'))['rows']} for slot,p in paths.items()}
        self.assertTrue(any(statuses['baseline-'+s][(c,r)]!=statuses['candidate-'+s][(c,r)] for slot,c,r in sample for s in ('eval','own') if slot=='baseline-'+s))
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/'plan.json';semantic.audit_plan(paths,create=True,plan_path=f)
            self.assertEqual(semantic.audit_plan(paths,plan_path=f),sample)
            self.assertEqual(semantic.audit_status(paths,plan_path=f)['confirmed'],0)

    def test_mocked_judge_validation_and_unknown_cost(self):
        p=self.paths()['baseline-eval'];a=load_jsonl(p/'attempts.jsonl')[0];label=review.read(p/'manual_review.jsonl')[0]
        data={'response':json.dumps(label),'returned_model':'test-model','finish_reason':'stop'}
        # The author supplied by a model cannot masquerade as human.
        out=semantic.parse_label(a,data);self.assertIn('not independent human',out['reviewer'])
        data['finish_reason']='length'
        with self.assertRaises(ValueError):semantic.parse_label(a,data)
        pricing={'m':{'input':3,'cache_read':.3,'cache_creation':3,'output':15,'require_cache_details':True}}
        self.assertIsNone(semantic.judge_cost({'prompt_tokens':100,'completion_tokens':10},'m',pricing))
        self.assertAlmostEqual(semantic.judge_cost({'prompt_tokens':100,'completion_tokens':10,'prompt_tokens_details':{'cached_tokens':20,'cache_creation_tokens':10}},'m',pricing),(.3*20+3*80+15*10)/1e6)

    def test_ambiguous_paid_judge_never_replayed(self):
        a=load_jsonl(self.paths()['baseline-eval']/'attempts.jsonl')[0]
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);(p/'attempts.jsonl').write_text(json.dumps(a,ensure_ascii=False)+'\n');review.write(p/'manual_review.jsonl',[review.template(a)])
            with patch.object(semantic,'settings',return_value=('fake','https://example.invalid/v1','m')),patch.object(semantic,'request_label',side_effect=ValueError('fake timeout')) as request:
                with self.assertRaises(ValueError):semantic.auto_review(p,True)
                with self.assertRaisesRegex(ValueError,'uncertain prior outcome'):semantic.auto_review(p,True)
                self.assertEqual(request.call_count,1)
            self.assertIsNone(semantic.judge_accounting({'test':p})['test']['total_judge_cost_usd'])

    def test_evidence_chunks_and_scope(self):
        a=next(a for a in load_jsonl(self.paths()['baseline-eval']/'attempts.jsonl') if a['case_id']=='eval-01')
        docs=semantic.evidence(a)['steps'][0]['allowed_delivered_documents'];self.assertTrue(docs)
        self.assertTrue(all(d['status']=='current' and len(d['text'])<=800 for d in docs))
        self.assertTrue(any(d['document_id']=='upload_limits' and d['version']==2 for d in docs))

    def test_legacy_metadata_compatibility_explicit_only(self):
        old=read(ROOT/'submission/legacy_rc1.json');check_metadata(old,allow_rc1=True)
        with self.assertRaises(ValueError):check_metadata(old)
        with self.assertRaises(ValueError):check_metadata({**old,'experiment_sha256':'wrong'},allow_rc1=True)

    def test_optional_data_import_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            a=Path(tmp)/'a';b=Path(tmp)/'b';a.mkdir();(a/'result.json').write_text('{}')
            self.assertTrue(copy_new(a,b));(a/'result.json').write_text('{"different":true}')
            self.assertFalse(copy_new(a,b));self.assertEqual((b/'result.json').read_text(),'{}')
            (a/'bad.py').write_text('pass')
            with self.assertRaises(ValueError):copy_new(a,Path(tmp)/'c')


if __name__=='__main__':unittest.main()
