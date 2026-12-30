"""Audit tracked identity, byte digests of protected groups, and concurrent additions.
Paths in step8/revision were unknown when the original capture ran. Rebuild the
entire earlier status from the current status minus only those untracked entries.
Never remove a file, change the index or compare just counts.
"""
import sys,os,subprocess,hashlib,json
from pathlib import Path
from protect import tally,git,repo,sha,root
os.chdir(root)
def read(p):return json.loads(Path(p).read_text('utf8'))
start=read('runs/snapshot/state.json')
mid=read('runs/after/state.json')
for name in ['revision','revision_2']:
 assert read('runs/snapshot/'+name+'.json')==read('runs/after/'+name+'.json')
assert all(start[k]==mid[k] for k in ('groups','branch','index','head'))
groups={k:tally(repo/k) for k in start['groups']}
assert start['groups']==groups
assert start['head']==git('rev-parse','HEAD').decode().strip() and start['branch']==git('branch','--show-current').decode().strip()
assert start['index']==sha((repo/'.git/index').read_bytes())
raw=git('status','--porcelain=v1','-z','-uall','--','.',':(exclude)External/Cooling/step2/revision_3')
entries=raw.split(b'\0')[:-1]
prefix=b'?? step8/revision/'
added=[v for v in entries if v.startswith(prefix)]
prior=b''.join(v+b'\0' for v in entries if not v.startswith(prefix))
assert sha(prior)==start['outside_digest'] and len(entries)-len(added)==start['outside_count']
res=dict(ok=True,initial=start,intermediate=mid,final_full_status_count=len(entries),final_full_status_sha256=sha(raw),
 additional_untracked_prefix=prefix.decode(),additional_count=len(added),additional_digest=sha(b'\0'.join(added)),
 original_reconstructed_sha256=sha(prior),same_original_status=True,same_index_and_commit=True,
 final_groups=groups,protected_files=sum(v[0] for v in groups.values()),
 scope='Exact initial/final byte identities for 4 protected groups. The raw intermediate status differed by 27 entries; the intermediate list was not archived. No claim of unchanged global working tree.')
with Path(sys.argv[1]).open('x',encoding='utf8') as f:json.dump(res,f,indent=2)
print('SHA256 status match',len(added),res['protected_files'])
