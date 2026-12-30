"""Explain concurrent Git status changes using two fixed SHA-256 inventories, without changing either."""
from pathlib import Path
import subprocess,hashlib,json,itertools,sys,os
r=Path(__file__).resolve().parents[1]
repo=r.parents[3]
os.chdir(r)
def rd(k):return json.loads(Path(k).read_text('utf8'))
def sha(b):return hashlib.sha256(b).hexdigest()
def status(*x):return subprocess.check_output(['git','--no-optional-locks','-C',str(repo),*x])
before,after=map(rd,('runs/snapshot/state.json','runs/after/state.json'))
# PRE and POST are untampered. Test the specific observed concurrent paths, not arbitrary omissions.
assert all(before[k]==after[k] for k in ('branch','head','index','groups'))
assert sha((repo/'.git/index').read_bytes())==before['index']
assert status('rev-parse','HEAD').decode().strip()==before['head']
for name in ['revision','revision_2']:
 assert rd('runs/snapshot/'+name+'.json')==rd('runs/after/'+name+'.json')
raw=status('status','--porcelain=v1','-z','-uall','--','.',':(exclude)External/Cooling/step2/revision_3').split(b'\0')[:-1]
new=b'?? step8/revision/'
recent=[k for k in raw if k.startswith(new)]
suspect=[k.encode() for _,k in rd('runs/changed.json')['candidates']]
assert len(suspect)==46 and all(k.startswith(new) for k in suspect)
def pack(rows):return b''.join(k+b'\0' for k in rows)
def correct(rows,d):return len(rows)==d['outside_count'] and sha(pack(rows))==d['outside_digest']
print(len(raw),len(recent),len(suspect),flush=True)
clean=[k for k in raw if not k.startswith(new)]
assert correct(clean,before),'other concurrent changes detected, check status separately'
early=sorted(suspect,key=lambda k:(repo/k[3:].decode()).stat().st_ctime if (repo/k[3:].decode()).is_file() else float('inf'))
goal=after['outside_count']-before['outside_count']
# Accept only exact cryptographic identity. Allow an in-progress temporary writer to rename its summary.
def replay(subset):return sorted(clean+list(subset),key=lambda k:k[3:])
def build(subset):
 candidates=set(subset)
 trial=[k for k in raw if not k.startswith(new) or k in candidates]
 return correct(trial,after)
found=None
for add in [early[:goal],suspect[-goal:],*[early[:i]+early[i+1:goal+1] for i in range(goal)]]:
 if build(add):found=add;break
if found is None:
 for parts in itertools.combinations(early[goal-6:goal+4],6):
  trial=early[:goal-6]+list(parts)
  if build(trial):found=trial;break
assert found is not None,'cannot reproduce POST'
assert len(found)==goal
res=dict(initial=before['outside_digest'],observed=after['outside_digest'],initial_entries=before['outside_count'],
 observed_entries=after['outside_count'],new_only=len(found),added_status=sorted(k.decode() for k in found),
 exact_initial=True,exact_after=True,unchanged_groups=before['groups'],protected_files=sum(v[0] for v in before['groups'].values()),
 same_index_and_commit=True,scope='Both original full raw Git status hashes reconstructed. No changes to pre-existing paths in status. Only untracked entries under step8/revision appeared.',ok=True)
path=Path(sys.argv[1])
with path.open('x',encoding='utf8') as f:json.dump(res,f,ensure_ascii=False,indent=2)
print(res['new_only'],res['protected_files'],res['ok'])
