"""Prepare and test a derived-table review locally. No network or Git operations."""
from common4 import *
import argparse,subprocess,tempfile,shutil,time
from contextlib import contextmanager
@contextmanager
def temporary_preview(cache):
 # On Windows a recently closed file may briefly keep its empty directory alive.
 tmp=tempfile.TemporaryDirectory(prefix='public-copy-',dir=cache)
 folder=Path(tmp.name).resolve()
 assert folder.parent==cache.resolve() and folder.name.startswith('public-copy-')
 try:
  yield folder
 finally:
  for attempt in range(5):
   try:
    tmp.cleanup()
    break
   except OSError as error:
    if getattr(error,'winerror',None) not in (5,32,145) or attempt==4:raise
    time.sleep(.25*(attempt+1))
sys.path.insert(0,str(R/'reproducibility'))
from review import verify
def selection():
 # Keep initial task files, worktree diagnostics and cache out of the review scope.
 # The local README is a checksummed input. Use the separate research guide.
 entries={r['path'] for r in read('revision/baseline/public_manifest.csv')}-{'README.md','.gitattributes'}
 entries.update('src/'+s+'.py' for s in 'analysis4 approval4 checkkit4 fig4r meter4 paired4 revision4 supplement4 public4 standalone4'.split())
 entries.update('tests/'+s+'.py'for s in ('test_a_revision','test_b1','test_b2'))
 entries.update(('audit/status_check.json','approval/README.md','approval/reviews.csv','reproducibility/rebuild_public.py','reproducibility/public_replay.csv'))
 entries.update(r['path']for r in read('reproducibility/replay_files.csv')if r['path'].startswith('revision/'))
 entries.update('revision/'+s for s in ('README.md','b1_before.csv','b2_baseline.csv','b2_notes.md','kit_strict.json','crosscheck.csv','standalone.csv','report.md','report.html','report.pdf','supplement.html'))
 entries.update('revision/baseline/'+s for s in ('05_models.csv ab_regression.csv aux_precheck.csv acceptance.json analysis_models.csv analysis_pairs.csv check.json delivery.json files.csv independent.json interface.json j4.csv joint_metrics.csv kit_check.json ledger_results.csv lookup_results.csv public_check.json public_manifest.csv replay.json replay_files.csv test_run.json version.json').split())
 for k in entries:
  path=(R/k).resolve()
  assert path.is_relative_to(R)and path.relative_to(R).as_posix()==k and path.is_file() and '.runtime'not in path.parts,k
 return sorted(entries)
def prepare(preview):
 if not __debug__:raise RuntimeError('Required assertions disabled')
 summary=verify(check_manifest=False)
 save('reproducibility/public_check.json',summary)
 selection_list=selection()
 manifest='reproducibility/public_manifest.csv'
 table=[dict(path=k,bytes=(R/k).stat().st_size,sha256=sha(k),version='revision')for k in selection_list]
 out(manifest,table)
 assert verify()==summary
 print('Verified review files:',len(table),flush=True)
 if preview:
  cache=R/'.runtime';cache.mkdir(exist_ok=True)
  with temporary_preview(cache)as folder:
   target=Path(folder)
   for k in selection_list+[manifest]:
    (target/k).parent.mkdir(exist_ok=True,parents=True)
    shutil.copyfile(R/k,target/k)
   for cmd in ('tests/test_ledger.py','tests/test_lookup.py','kestrel/check.py','measurement_plan/design.py','reproducibility/rebuild_public.py','reproducibility/review.py'):
    subprocess.run([sys.executable,'-B','-X','utf8',cmd],cwd=target,check=True,stdout=subprocess.DEVNULL)
    print('PASS',cmd,flush=True)
   assert all(sha(target/r['path'])==r['sha256']for r in table)
  save('reproducibility/portable_check.json',dict(status='PASS',review_files=len(table),scope='仅取新版公开清单与清单本身，在空目录执行 4 项原检查、2 轮派生表重建及公开复核',manifest_sha256=sha(manifest),all_reviewed_files_unchanged=True))
if __name__=='__main__':
 ap=argparse.ArgumentParser()
 ap.add_argument('--preview',action='store_true')
 prepare(ap.parse_args().preview)
