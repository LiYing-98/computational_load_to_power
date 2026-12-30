"""Read-only baseline and working tree accounting. Run in N."""
from pathlib import Path
import json, subprocess,hashlib,sys,os
root=Path(__file__).resolve().parents[1]
step=root.parent
repo=step.parents[2]
def sha(a):return hashlib.sha256(a).hexdigest()
def git(*args,folder=repo):return subprocess.check_output(['git','--no-optional-locks','-C',str(folder),*args])
def tally(location):
 h=hashlib.sha256();n=0
 for p in sorted(location.rglob('*')):
  if not p.is_file() or p.is_relative_to(root):continue
  h.update(p.relative_to(repo).as_posix().encode()+b'\0')
  with p.open('rb') as f:h.update(hashlib.file_digest(f,'sha256').digest())
  n+=1
 return [n,h.hexdigest()]
def main():
 out=root/'runs'/sys.argv[1];out.mkdir(parents=True,exist_ok=False)
 idx=repo/'.git/index'
 s=git('status','--porcelain=v1','-z','-uall','--','.',':(exclude)External/Cooling/step2/revision_3').split(b'\0')
 data=dict(branch=git('branch','--show-current').decode().strip(),head=git('rev-parse','HEAD').decode().strip(),index=sha(idx.read_bytes()),outside_count=len(s)-1,outside_digest=sha(b'\0'.join(s)),groups={})
 print('status',data,flush=True)
 for name in ['External','JointPower','Workload','cluster']:
  data['groups'][name]=tally(repo/name)
 (out/'state.json').write_text(json.dumps(data,indent=2),'utf8')
 print(data['groups'],flush=True)
 for name,commit,cache in [('revision_2','feab3a0c427a3eeb595157bed6a8fb8df22ff8c5','.runtime/c211pub_60fb9e2/readback'),('revision','819a7c4ad9cdfaf61554e560c201541ebbd6c5f8','.runtime/c2publish_bced4/remote_check')]:
  local=step/name
  if len(sys.argv)>2:folder=Path(sys.argv[2]).resolve()
  else:folder=repo.parent/cache
  if not (folder/'.git').exists():folder=repo
  tree=git('ls-tree','-r','-z',commit+':External/Cooling/step2/'+name,folder=folder)
  d={e.split(b'\t',1)[1].decode():e.split(b'\t',1)[0].split()[-1].decode() for e in tree.split(b'\0') if e}
  same={};diff=[];extra=[]
  for f in local.rglob('*'):
   if not f.is_file():continue
   k=f.relative_to(local).as_posix()
   if k not in d:extra.append(k);continue
   b=f.read_bytes()
   if hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()!=d[k]:diff.append(k)
   same[k]=sha(b)
  missing=sorted(set(d)-set(same))
  rec=dict(commit=commit,matched=len(same)-len(diff),different=diff,remote_only=missing,local_only=extra,sha256=same)
  (out/(name+'.json')).write_text(json.dumps(rec,indent=2,ensure_ascii=False),'utf8')
  print(name,len(same),diff[:3],extra[:8],missing[:5],flush=True)
  assert not diff and set(missing)<={'test.txt'}
 orig=root/'runs/snapshot/state.json'
 if orig.exists() and orig.parent!=out:assert json.loads(orig.read_text('utf8'))==data
if __name__=='__main__':main()
