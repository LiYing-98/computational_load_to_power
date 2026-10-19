"""Pure isolation/gate fixtures; not execution of actual supplementary research."""
import json
from pathlib import Path
import tempfile
import unittest
from step8.scripts.context import Context
from step8.scripts.sources import write_json,sha256


WORK=Path(__file__).resolve().parents[1]


class SupplementaryBoundaryTests(unittest.TestCase):
    def test_core_pending_or_incomplete_gates_refuses_before_any_supp_output(self):
        from step8.scripts import supplementary as api
        with tempfile.TemporaryDirectory(dir=WORK/'.runtime') as tmp:
            root=Path(tmp);ctx=Context(root,root/'step8')
            for report in ({'core_status':'PENDING'}, {'core_status':'PASS','gates':[]}):
                write_json(ctx.output_path('reports/core_gate_report.json'),report)
                with self.assertRaises(ValueError):api.require_core_pass(ctx)
                self.assertFalse(ctx.output_path('11_supplementary').exists())

    def test_supp_failure_retains_core_receipt_and_lock_bytes(self):
        from step8.scripts import supplementary as api
        with tempfile.TemporaryDirectory(dir=WORK/'.runtime') as tmp:
            root=Path(tmp);ctx=Context(root,root/'step8')
            write_json(ctx.output_path('reports/core_gate_report.json'),dict(core_status='PASS'))
            lock=ctx.output_path('06_candidate_lock/candidate_lock_receipt.json');write_json(lock,dict(frozen=True))
            before={n:sha256(ctx.output_path(n)) for n in ('reports/core_gate_report.json','06_candidate_lock/candidate_lock_receipt.json')}
            def failed():raise RuntimeError('bounded synthetic supplementary failure')
            result=api.capture_case(ctx,'synthetic_failure',failed,before)
            self.assertEqual(result['status'],'FAIL')
            self.assertEqual(before,{n:sha256(ctx.output_path(n)) for n in before})

    def test_supp_output_escape_or_core_alias_is_rejected(self):
        from step8.scripts import supplementary as api
        with tempfile.TemporaryDirectory(dir=WORK/'.runtime') as tmp:
            root=Path(tmp);ctx=Context(root,root/'step8')
            for name in ('../06_candidate_lock/evil','/absolute','a/../../00_protocol'):
                with self.assertRaises(ValueError):api.case_path(ctx,name)
            self.assertEqual(api.case_path(ctx,'task_label').parent.name,'11_supplementary')

    def test_unproven_or_actual_output_provenance_is_not_exante_legal(self):
        from step8.scripts import supplementary as api
        good=dict(known_before_execution=True,uses_actual_output=False,source_sha256='a'*64,semantics='planned prompt')
        self.assertTrue(api.exante_legal(good))
        for bad in ({},dict(good,known_before_execution=False),dict(good,uses_actual_output=True),dict(good,source_sha256=None)):
            self.assertFalse(api.exante_legal(bad))


if __name__=='__main__':unittest.main()
