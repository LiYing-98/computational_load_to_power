"""Finalize a local audit receipt. Does not publish or update history."""
from base import *
import re
from decimal import Decimal as D
from replay import extras
def main():
 assert O==B and __debug__
 q=B/'.runtime/replay01';r=load(q/'.log.json')
 assert r['empty'] and r['extra_after_match'] and r['extra_before']==extras()
 assert len(r['runs'])==21 and all(a['exit']==0 and sha(a['cmd'][2])==a['program_sha256'] for a in r['runs'])
 table('reproducibility/extra.csv',[dict(path=f,sha256=h,after=h,status='unchanged') for f,h in r.pop('extra_before').items()])
 save('reproducibility/run.json',r)
 inp=load(B/'audit/begin.json');assert inp['state']==snap() and hist()==inp['protected']
 for f,h in inp['kit'].items():assert sha(K/f)==h==sha(B/'.runtime/input/Training_step6'/f)
 for name in ['protocol','protocol_eagle','visual']:
  h={'protocol':inp['protocol'],'protocol_eagle':load(B/'audit/eagle_lock.json')['protocol'],'visual':load(B/'audit/visual_lock.json')['note']}[name]
  assert sha(B/f'audit/{name}.md')==h
 assert all(sha(B/f'figures/{n}.png')==h for n,h in load(B/'audit/visual_lock.json')['figures'].items())
 assert len(rows(B/'figures/index.csv'))==len(list((B/'figures').glob('*.png')))==11
 p=rows(q/'.comparison.csv');assert len(p)==152
 for a in p:
  f=B/a['artifact'];k=q/a['artifact']
  if f.name in ('begin.json','end.json'):
   v=load(f);v.pop('utc');digest=sha(json.dumps(v,sort_keys=True).encode())
  else:
   digest=sha(f);assert digest==sha(k)
  assert a['status']=='PASS' and digest==a['hash_or_difference']
 (B/'reproducibility/replay.csv').write_bytes((q/'.comparison.csv').read_bytes())
 ac=rows(B/'audit/acceptance.csv')
 assert all((B/i['evidence']).is_file() for i in ac)
 assert all((B/i['evidence']).is_file() for i in rows(B/'audit/unresolved.csv')+rows(B/'results/factors.csv')+rows(B/'audit/rechecks.csv'))
 assert all((B/i['file']).is_file() and all((B/x).exists() for x in i['source_table'].split(' | ')) for i in rows(B/'figures/index.csv'))
 checks=[]
 for args in [['fixtures/check.py',str(B/'tests/answers.json')],['tools/check.py','--handoff',str(B)]]:
  cmd=[sys.executable,'-B',*args];x=subprocess.run(cmd,cwd=K,capture_output=True,encoding='utf8')
  print(x.stdout,x.stderr,flush=True);checks.append(dict(command=cmd,cwd=str(K),exit=x.returncode,stdout=x.stdout,stderr=x.stderr));assert x.returncode==0
 assert not any(i['value'] or i['status']!='disabled' for i in rows(B/'registry/parameters.csv'))
 assert len(rows(B/'registry/parameters.csv'))==15
 for f in ('results/windows.csv','results/metrics.csv','results/predictions.csv','audit/splits.csv'):assert not rows(B/f)
 md=(B/'reports/main.md').read_text(encoding='utf-8')
 vin=[a for a in rows(B/'results/published.csv') if a['family']=='VIN']
 lines=[l.split('|')[2:-1] for l in md.splitlines() if re.match(r'^\| (空闲|[124] 卡)',l)]
 assert len(lines)==len(vin)==7
 for a,z in zip(vin,lines):
  for k,v in zip(['source_N_W','G_total_W','source_C_W','B_mean_gap_W','R_mean_gap_W','wrong_active_only_R_W'],z):
   assert (not a[k] and v.strip()=='—') or D(a[k])==D(v)
 for x in rows(B/'results/means/check.csv'):
  if x['host']=='both':assert f"{float(x['MAE_W']):,.2f}" in md
 num=0
 for f in B.rglob('*.md'):
  if '.runtime' in f.parts:continue
  for dst in re.findall(r'\]\(([^)]+)\)',f.read_text(encoding='utf-8-sig')):
   if not dst.startswith(('http','#')):
    t=(f.parent/dst.split('#')[0]).resolve()
    assert t.is_relative_to(B) and (t.is_file() or (t==B/'plans/requests' and len(list(t.glob('*.json')))==15) or t in [B/'reproducibility/acceptance.json',B/'reproducibility/files.csv']),(f,t)
    num+=1
 save('reproducibility/acceptance.json',dict(status='completed_with_blockers',checks=checks,tasks={i['task']:i['status'] for i in ac},replay_files=len(p),replay_csv=sum(a['artifact'].endswith('.csv') for a in p),same_protected=len(inp['protected']),same_extra=len(rows(B/'reproducibility/extra.csv')),same_kit=len(inp['kit']),relative_links=num,formal_windows=0,issued_new_parameters=0,review='pending',utc=now()))
 listing=[]
 for f in sorted(B.rglob('*')):
  if not f.is_file() or '.runtime' in f.parts or f==B/'reproducibility/files.csv':continue
  rel=f.relative_to(B).as_posix();listing.append(dict(path=rel,size=f.stat().st_size,sha256=sha(f),replayed=int(rel in {a['artifact'] for a in p})))
 table('reproducibility/files.csv',listing)
 assert all(sha(B/i['path'])==i['sha256'] for i in rows(B/'reproducibility/files.csv'))
 print('review package',len(listing)+1,'files including index;',sum(int(i['size']) for i in listing),'bytes + index;',num,'internal links')
if __name__=='__main__':main()
