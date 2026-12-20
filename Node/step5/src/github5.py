"""Read-only fetch of selected energy and monitor objects. Never run upstream scripts."""
from common5 import *
repos={'green':('diebru/greenaisubmission','cdbee8ca51bc96dc0922d405d26b01911f563164'),'cot':('rapariciopardo/accuracy-energy_compressedCoT','58fad3abc46172496c8b742788e62a5a4706c231'),'tp':('chenxuniu/TokenPowerBench','9a50272213885bd9bba8427e34ebdf345c2204fe')}
def get(k):
 repo,commit=repos[k];d=R/'.runtime'/k;u='https://github.com/'+repo+'.git'
 def git(*args,stdin=None):return subprocess.check_output(['git',*args],input=stdin,cwd=d,env=dict(os.environ,GIT_TERMINAL_PROMPT='0'))
 if not d.exists():subprocess.run(['git','clone','--no-checkout','--filter=blob:none','--single-branch','--depth=1',u,str(d)],check=True)
 assert git('remote','get-url','origin').decode().strip()==u
 if git('rev-parse','HEAD').decode().strip()!=commit:git('fetch','--depth=1','--filter=blob:none','origin',commit)
 lines=git('ls-tree','-r',commit).decode().splitlines();save('.runtime/'+k+'_tree.txt','\n'.join(lines))
 paths={p:a.split()[-1]for a,p in (s.split('\t')for s in lines)if p.endswith(('run_pdu.json','run_gpu.json'))or p in ('README.md','plots/README.md','LICENSE','plots/data/inference_summary_avarage.json','plots/data/inference_summary.json','auto/build_inference_summary_average.py','common/monitor_pdu.py','common/monitor_gpu.py','common/evaluation.py','SingleNode/power_monitor.py','mceval/scripts/monitor_pdu.py')}
 ids=sorted(set(paths.values()))
 git('-c','fetch.negotiationAlgorithm=noop','fetch','--no-tags','--no-write-fetch-head','--recurse-submodules=no','--filter=blob:none','--stdin','origin',stdin=('\n'.join(ids)+'\n').encode('ascii'))
 rows=[]
 for p,v in paths.items():
  b=git('cat-file','blob',v);assert hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()==v
  f=R/'.runtime/raw'/k/v;f.parent.mkdir(exist_ok=True,parents=True);f.write_bytes(b)
  rows.append(dict(repository=repo,commit=commit,path=p,git_blob=v,bytes=len(b),sha256=sha(f)))
 out('inputs/'+k+'_files.csv',rows);print(k,len(rows),sum(x['bytes']for x in rows),flush=True)
if __name__=='__main__':
 for k in sys.argv[1:]or repos:get(k)
