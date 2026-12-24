from seal import *
from merge import read,write
d={};files=[]
for name in sorted(Path('audit').glob('before_*.csv')):
 for a in read(name):
  path=a['path'].replace('\\','/');val=a['sha256'].lower()
  if path in d:assert d[path]==val
  d[path]=val
for p,v in d.items():
 u=sha(R/p)
 assert u==v,p
 files.append(dict(path=p,before=v,after=u,same='yes'))
write(Path('reproducibility/upstream.csv'),files)
print('input checks:',len(files),flush=True)
s=snapshot()
a=json.loads(Path('audit/start.json').read_text())
s.update(checked_at=datetime.datetime.now().astimezone().isoformat(),upstream_files=len(files),same_git_status=s['status_sha256']==a['status_sha256'],same_head=s['head']==a['head'],same_protocol=a['protocol_sha256']==sha(Path('audit/protocol.md')))
assert s['same_protocol'] and s['same_head']
Path('audit/end.json').write_text(json.dumps(s,indent=2))
print(s)
