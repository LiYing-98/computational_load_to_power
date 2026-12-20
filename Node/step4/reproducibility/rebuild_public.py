"""Offline fresh-room rebuild of the two root summaries and C1-C4 from released tables."""
from pathlib import Path
import csv,sys,shutil,hashlib,tempfile,subprocess
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'src'))
from common4 import out
from supplement4 import FILES
def digest(path):
 with path.open('rb')as fp:return hashlib.file_digest(fp,'sha256').hexdigest()
def rebuild():
 if not __debug__:raise RuntimeError('Required assertions disabled')
 inputs=(*FILES,'parameters/pair_summary.csv','kestrel/joint_metrics.csv','src/common4.py','src/paired4.py','src/analysis4.py','src/supplement4.py')
 cache=root/'.runtime';cache.mkdir(exist_ok=True)
 runs=[]
 for i in range(2):
  with tempfile.TemporaryDirectory(prefix='tablereplay-',dir=cache)as name:
   target=Path(name)
   for rel in inputs:
    (target/rel).parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(root/rel,target/rel)
   for program in ('src/analysis4.py','src/supplement4.py'):
    subprocess.run([sys.executable,'-B','-X','utf8',program],cwd=target,check=True,stdout=subprocess.DEVNULL)
   generated=sorted([*target.glob('analysis_*.csv'),*(target/'revision').glob('*')])
   runs.append({f.relative_to(target).as_posix():digest(f)for f in generated})
 assert len(runs[0])==19 and runs[0]==runs[1]
 results=[]
 for f,sig in runs[0].items():
  assert digest(root/f)==sig,f
  results.append(dict(path=f,first_sha256=sig,second_sha256=runs[1][f],delivered_sha256=digest(root/f),identical=True))
 out('reproducibility/public_replay.csv',results)
 print('Public CSV subset:',len(results),'outputs matched in two new directories and delivery')
if __name__=='__main__':rebuild()
