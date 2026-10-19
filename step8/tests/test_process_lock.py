import importlib
import importlib.util
from pathlib import Path
import tempfile
import unittest


class ProcessLeaseTests(unittest.TestCase):
    def api(self):
        self.assertIsNotNone(importlib.util.find_spec('step8.scripts.process_lock'), 'kernel/process lease missing')
        return importlib.import_module('step8.scripts.process_lock')

    def test_pid_reuse_or_changed_command_is_not_process_identity(self):
        module = self.api()
        first = dict(pid=17, create_time=100., cmdline=['python', '-m', 'new_step8'])
        self.assertTrue(module.same_process_identity(first, dict(first)))
        self.assertFalse(module.same_process_identity(first, dict(first, create_time=101.)))
        self.assertFalse(module.same_process_identity(first, dict(first, cmdline=['python', 'other'])))

    def test_kernel_lease_blocks_second_owner_and_releases(self):
        module = self.api()
        from step8.scripts.context import Context
        root = Path(__file__).resolve().parents[1] / '.runtime'
        with tempfile.TemporaryDirectory(dir=root) as temporary:
            repo = Path(temporary)
            (repo / 'step8').mkdir()
            ctx = Context(repo, repo / 'step8')
            with module.ProcessLease(ctx, 'synthetic_test'):
                self.assertTrue(module.owner_is_active(ctx))
                with self.assertRaises(RuntimeError):
                    with module.ProcessLease(ctx, 'duplicate'):
                        self.fail('duplicate owner entered')
            self.assertFalse(module.owner_is_active(ctx))
            with module.ProcessLease(ctx, 'resume_after_release'):
                self.assertTrue(module.owner_is_active(ctx))


if __name__ == '__main__':
    unittest.main()
