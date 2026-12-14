"""Host-only regressions of the final semantic gate; no model or Docker calls."""
import contextlib
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
from evaluation import review
from submission import semantic, bundled
from submission.common import ROOT, check_metadata, file_digest, load_jsonl, read, atomic_json, sha_tree
from submission.tests import test_rc2 as rc2


class FinalTest(unittest.TestCase):
    def test_exact_message_projection(self):
        # A real historical attempt with an HTTP confirm step after a message.
        p=rc2.RC2Test().paths()['baseline-eval']
        a=next(a for a in load_jsonl(p/'attempts.jsonl') if a['case_id']=='eval-17')
        label=next(x for x in review.read(p/'manual_review.jsonl') if (x['case_id'],x['repeat'])==(a['case_id'],a['repeat']))
        expected=[s['index'] for s in label['steps']]
        nonmessages=[i for i in range(len(a['case']['steps'])) if i not in expected]
        self.assertTrue(nonmessages)
        raw={**label,'steps':sorted(label['steps']+[{'index':i,'fact_checks':[],'groundedness':2,'tools_correct':True,'reason':'HTTP operation'} for i in nonmessages],key=lambda x:x['index'])}
        record={'response':json.dumps(raw),'returned_model':'test-model','finish_reason':'stop'}
        out=semantic.parse_label(a,record)
        self.assertEqual(out['steps'],label['steps']);self.assertEqual(len(json.loads(record['response'])['steps']),len(a['case']['steps']))
        raw['steps'][-1]['index']=999;record['response']=json.dumps(raw)
        with self.assertRaisesRegex(ValueError,'review step mismatch'):semantic.parse_label(a,record)

    def test_invalid_label_cannot_be_confirmed(self):
        p=rc2.RC2Test().paths()['baseline-eval'];a=load_jsonl(p/'attempts.jsonl')[0];blank=review.template(a)
        with patch('builtins.input',side_effect=['1','3']),contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(semantic.audit_choice(a,blank),'s')
        self.assertIn('недействительна',out.getvalue())

    def test_blank_label_audit_not_counted_even_if_hash_matches(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);paths={}
            for k,p in rc2.RC2Test().paths().items():paths[k]=root/k;shutil.copytree(p,paths[k])
            with patch.object(semantic,'WORK',root):
                sample=semantic.audit_plan(paths,create=True);slot,c,r=sample[0];p=paths[slot]
                rows=review.read(p/'manual_review.jsonl');a=next(a for a in load_jsonl(p/'attempts.jsonl') if (a['case_id'],a['repeat'])==(c,r));blank=review.template(a)
                semantic.write_reviews(p/'manual_review.jsonl',[blank if (x['case_id'],x['repeat'])==(c,r) else x for x in rows])
                (p/'human_audit.jsonl').write_text(json.dumps({'case_id':c,'repeat':r,'reviewer':'TEST ONLY','reason':'blank confirmation','attempts_sha256':file_digest(p/'attempts.jsonl'),'label_sha256':semantic.canonical_hash(blank)})+'\n')
                self.assertEqual(semantic.audit_status(paths)['confirmed'],0)
                self.assertIn([slot,c,r],semantic.audit_status(paths)['missing'])

    def test_legacy_rc3_exact_only(self):
        old=read(ROOT/'submission/legacy_rc3.json');check_metadata(old,allow_rc3=True)
        with self.assertRaises(ValueError):check_metadata(old)
        with self.assertRaises(ValueError):check_metadata(read(ROOT/'submission/legacy_rc2.json'),allow_rc3=True)
        with self.assertRaises(ValueError):check_metadata({**old,'submission_files':{}},allow_rc3=True)

    def test_restore_export_rejects_tampering_preserves_local(self):
        # Synthetic filesystem fixtures test the restoration mechanism, not model quality.
        from submission import common
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);ex=root/'reports/evidence';work=root/'reports/work';runs=root/'evaluation/reports';ex.mkdir(parents=True)
            ids={slot:f'20261214T19000{i}Z-abcdef' for i,slot in enumerate(('baseline-eval','candidate-eval','baseline-own','candidate-own'))}
            rel='20261214T190005Z-abcdef';checks=[{'name':n,'detail':{'source_run':f'20261214T19001{i}Z-abcdef'}} for i,n in enumerate(('fast','regression','faults','deployment_and_reindex'))]
            g={'selection':{'measurement_profile':'baseline'},'evaluation_runs':ids,'release_smoke_run':rel,'checks':checks};atomic_json(ex/'gate.json',g)
            dirs=[*(ex/'evaluation'/slot for slot in ids),ex/'evaluation/release-baseline',*(ex/'checks'/n for n in ('fast','regression','faults')),ex/'deployment',*(ex/'load/baseline'/str(n) for n in (1,4,8)),ex/'rollback',ex/'final-host-tests']
            for d in dirs:d.mkdir(parents=True);(d/'x.json').write_text('{}')
            atomic_json(ex/'human_audit_plan.json',{});atomic_json(ex/'SHA256SUMS.json',sha_tree(ex))
            with patch.object(bundled,'ROOT',root),patch.object(bundled,'RUNS',runs),patch.object(common,'WORK',work),contextlib.redirect_stdout(io.StringIO()):
                bundled.restore_exported();self.assertTrue((runs/rel/'x.json').is_file());self.assertTrue((work/'load/baseline/8/x.json').is_file())
                (runs/rel/'x.json').write_text('{"local": true}');bundled.restore_exported();self.assertIn('local',(runs/rel/'x.json').read_text())
                shutil.rmtree(work/'rollback');(ex/'rollback/x.json').write_text('{"tampered":true}')
                with self.assertRaisesRegex(ValueError,'checksum mismatch'):bundled.restore_exported()
