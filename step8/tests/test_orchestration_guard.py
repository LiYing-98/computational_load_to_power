from pathlib import Path
import importlib.util
import unittest


class OrchestrationGuardTests(unittest.TestCase):
    def test_spawn_worker_without_parent_still_blocks_resume_but_reused_pid_does_not(self):
        self.assertIsNotNone(importlib.util.find_spec('step8.scripts.orchestration_guard'),'orphan guard missing')
        from step8.scripts.orchestration_guard import writer_identities, match_recorded_worker
        root=Path('D:/synthetic/project').resolve()
        worker=dict(pid=123,create_time=10.,cmdline=['python.exe','-c','from multiprocessing.spawn import spawn_main; spawn_main(parent_pid=5)'],cwd=str(root))
        unrelated=dict(pid=5,create_time=11.,cmdline=['python.exe','other_project.py'],cwd=str(root.parent))
        self.assertEqual([x['pid'] for x in writer_identities([worker,unrelated],root,current_pid=9)],[123])
        self.assertTrue(match_recorded_worker(worker,dict(worker)))
        self.assertFalse(match_recorded_worker(worker,dict(worker,create_time=11.)))
        self.assertFalse(match_recorded_worker(worker,dict(worker,cmdline=['python.exe','unrelated.py'])))
        self.assertEqual(writer_identities([dict(worker,cwd=str(root.parent))],root,current_pid=9),[])

    def test_own_launcher_ancestor_is_not_a_second_driver_but_unrelated_worker_remains(self):
        from step8.scripts.orchestration_guard import writer_identities
        root=Path('D:/synthetic/project').resolve()
        launcher=dict(pid=123,create_time=10.,cmdline=['python.exe','-m','step8.scripts.final_fit'],cwd=str(root))
        other=dict(launcher,pid=124)
        self.assertEqual([p['pid'] for p in writer_identities([launcher,other],root,current_pid=9,ignored_pids={123})],[124])


if __name__=='__main__':
    unittest.main()
