"""Offline checks for compact review; no provider calls."""
import contextlib
import io
import unittest
from unittest.mock import patch
from submission import bundled, semantic
from submission.common import load_jsonl, read, ROOT, check_metadata
from evaluation import review

class RC3Test(unittest.TestCase):
    def example(self):
        p=next(x for x in bundled.REFERENCE.iterdir() if x.is_dir())
        return load_jsonl(p/'attempts.jsonl')[0],review.read(p/'manual_review.jsonl')[0]

    def test_one_click_confirmation(self):
        a,label=self.example()
        with patch('builtins.input',return_value='1') as i,contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(semantic.audit_choice(a,label),'y')
        self.assertEqual(i.call_count,1)
        self.assertIn('Вопрос:',out.getvalue());self.assertIn('Ответ:',out.getvalue());self.assertNotIn('"initial_state":',out.getvalue())

    def test_details_then_skip(self):
        a,label=self.example()
        with patch('builtins.input',side_effect=['4','3']),contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(semantic.audit_choice(a,label),'s')
        self.assertIn('"initial_state":',out.getvalue())

    def test_legacy_rc2_exact(self):
        old=read(ROOT/'submission/legacy_rc2.json');check_metadata(old,allow_rc1=True)
        with self.assertRaises(ValueError):check_metadata(old)
        with self.assertRaises(ValueError):check_metadata({**old,'submission_revision':'modified'},allow_rc1=True)

    def test_confirmation_persists_and_resumes(self):
        import tempfile, shutil
        from pathlib import Path
        from submission.tests.test_rc2 import RC2Test
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);paths={}
            for slot,p in RC2Test().paths().items():
                paths[slot]=root/slot;shutil.copytree(p,paths[slot])
            with patch.object(semantic,'WORK',root),patch.object(semantic.sys.stdin,'isatty',return_value=True),patch.dict(semantic.os.environ,{'AUTHOR':'TEST ONLY'}),patch('builtins.input',side_effect=['1','3','q']),contextlib.redirect_stdout(io.StringIO()):
                semantic.human_audit(paths)
                self.assertEqual(semantic.audit_status(paths)['confirmed'],1)
                with patch('builtins.input',side_effect=['q']):semantic.human_audit(paths)
                self.assertEqual(semantic.audit_status(paths)['confirmed'],1)
            self.assertEqual(sum(len(load_jsonl(p/'human_audit.jsonl')) for p in paths.values() if (p/'human_audit.jsonl').exists()),1)
