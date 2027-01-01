"""Original 1.1 authentication and isolated, read-only reproduction."""
from pathlib import Path
import json,sys,time,os,subprocess as sp,hashlib,zipfile,concurrent.futures as cf,platform,gzip
N=Path(__file__).resolve().parent; R=N.parents[2];B=N.parent/'revision_1_1'; K=Path('JointPower_step2_revision_1_1_1_执行包');A=N/'audit/baseline111';A.mkdir(exist_ok=True)
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):return json.loads(p.read_bytes())
def save(p,x):p.write_bytes((json.dumps(x,ensure_ascii=False,indent=1)+'\n').encode())
def log(tag,c,cwd=N):
 t=time.time();job=[sys.executable,'-I','-S','-B','-X','utf8',*map(str,c)]
 q=sp.run(job,cwd=cwd,capture_output=True,env=dict(os.environ,JP_VERIFY_WORKERS='5'))
 res=dict(args=['python',*job[1:]],cwd=cwd.name,exit=q.returncode,t0=t,t1=time.time(),python=platform.python_version())
 for key,data in [('out',q.stdout),('err',q.stderr)]:
  p=A/(tag+'.'+key);p.write_bytes(data);res[key]=sha(p)
 save(A/(tag+'.json'),res)
 print(tag,q.returncode,q.stdout.decode('utf8')[-220:],q.stderr.decode('utf8')[-600:] if q.returncode else '',flush=True)
 return q.returncode
def main():
 assert not log('kit',[K/'verify_kit.py'])
 for d in [N/K,N/K/'prior']:
  for row in (d/'SHA256SUMS.txt').read_text(encoding='utf-8-sig').splitlines():
   h,k=row.split('  ',1);assert sha(d/k)==h,k
 mf=B/'manifest.json'; h=sha(mf); assert h=='ebb00daebd29ebd8e1ff056b89b221b8f5b4bbfb1c70a96589d55fb47ac51e3e'
 items=read(mf)['files'];assert len(items)==3044
 for k,v in items.items():assert sha(B/k)==v['sha256'] and (B/k).stat().st_size==v['bytes'],k
 z=B/'review/JointPower_step2_revision_1_1_review.zip';assert sha(z)=='c2da190778a1a21d8931d701efb4c5be0cb32f85fe20bc4e5eddc16e345e6195'
 dp=read(B/'contracts/dependencies.json');deps={f:sha(R/f) if (R/f).is_file() else None for f in dp}
 wrong=[f for f in dp if deps[f] not in dp[f]]
 print('deps',len(dp),wrong,[f for f in dp if f.endswith('joblib')],flush=True)
 save(A/'fixed.json',dict(commit='9282fc52f11964b6955548bb4627a0cd47eab30e',manifest=h,items=len(items),zip=sha(z),dependencies=deps,wrong=wrong,initial_NEW=[],head=sp.check_output(['git','--no-optional-locks','rev-parse','HEAD']).decode().strip()))
 ck=K/'prior/checks';cl=K/'controls';b='../revision_1_1'
 jobs=[('oldfull',['review/offline.py'],B),('roles',[cl/'roles.py','--base',b,'--self-test']),('cli23',[cl/'cli23.py',b,'--baseline','--self-test']),('compare16',[cl/'compare16.py','--base',b,'--self-test']),('ledger',[ck/'ledger_chain.py',b]),('gpu',[ck/'check_reference_roles.py',b]),*[(g,[ck/'recover.py',b,K/'prior/business','audit/core/raw/'+g+'/run']) for g in ['reference','combined']],('oldcli',[ck/'cli_check.py',b,'--probe']),('oldser',[ck/'serialization_probe.py',b])]
 with cf.ThreadPoolExecutor(4) as pool:
  rc=list(pool.map(lambda j:log(*j),jobs))
 assert not any(rc),rc
if __name__=='__main__':main()
