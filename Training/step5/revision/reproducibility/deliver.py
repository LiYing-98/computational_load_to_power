"""Validate handoff in place. --verify only reads; --record creates review receipt and file list."""
import sys,re,os,json,collections,csv,subprocess,math
from pathlib import Path
B=Path(__file__).resolve().parents[1];sys.path.insert(0,str(B/'src'))
from guard import K,P,sha,rows,table,save,snapshot,FIX
D=B/'reproducibility';manifest=D/'files.csv'
def read(n):return json.loads((B/n).read_text(encoding='utf-8-sig'))
def inventory():
 return [dict(path=p.relative_to(B).as_posix(),bytes=str(p.stat().st_size),sha256=sha(p)) for p in sorted(B.rglob('*')) if p.is_file() and p!=manifest and not (set(p.relative_to(B).parts)&{'.runtime','__pycache__'})]
def check(record):
 assert __debug__
 if not record:assert rows(manifest)==inventory(),'formal inventory changed'
 acc=rows(B/'audit/acceptance.csv');reg=rows(B/'tests/regression.csv');checks=rows(D/'replay.csv')
 assert len(acc)==7 and len(reg)==173 and len(checks)==97
 assert all(a['status']=='PASS' and (B/a['evidence']).is_file() for a in acc+reg)
 unresolved=rows(B/'audit/unresolved.csv')
 assert unresolved[0]['id']=='T06' and all(a['status']=='BLOCKED' and (B/a['evidence']).is_file() for a in unresolved)
 assert {a['case_id'] for a in reg if a['suite']=='scope' and a['status_changed']=='True'}=={'S03','S09','S10','S16','D01','D02'}
 assert len({(x['suite'],x['case_id']) for x in reg})==len(reg)
 order=rows(B/'tests/interface/order.csv')
 assert len(order)==320 and all(a['new_equal']=='True' for a in order)
 assert len(rows(B/'audit/inputs.csv'))==40 and all(r['match']=='MATCH' and r['sha256_before']==r['sha256_after'] for r in rows(B/'audit/inputs.csv'))
 assert len(rows(B/'audit/platform/folds.csv'))==368 and all(int(a['changed_folds'])==0 for a in rows(B/'audit/platform/schemes.csv'))
 assert len(rows(B/'audit/independent/tables.csv'))==6 and all(a['status']=='PASS' for a in rows(B/'audit/independent/checks.csv'))
 assert all(a['outcome']=='PASS' and int(a['mismatches'])==0 and sha(B/a['file'])==a['reference_sha256'] for a in checks)
 assert read('reproducibility/comparison.json')['failures']==[]
 for n,h in read('reproducibility/commands.json')['inputs'].items():assert sha(B/n)==h,n
 assert len(rows(D/'control_groups.csv'))==368 and read('reproducibility/control_log.json')['program_sha256']==sha(D/'controls.py')
 assert sha(P/'audit/NLR_NOTICE.md')==sha(B/'audit/NLR_NOTICE.md')
 assert sha(B/'registry/candidates.csv')==sha(P/'registry/candidates.csv')
 assert len(rows(B/'registry/applicability.csv'))==30 and all(float(a['difference_W'])==0 for a in rows(B/'tests/interface/parameters.csv'))
 links=0
 for p in B.rglob('*.md'):
  if '.runtime' in p.parts:continue
  for s in re.findall(r'\]\(([^)\n]+)\)',p.read_text(encoding='utf-8-sig')):
   if s.startswith(('http://','https://','#')):continue
   q=(p.parent/s.split('#')[0]).resolve()
   assert q.is_relative_to(B) and (q.is_file() or q==manifest),(p,s)
   links+=1
 jobs=rows(B/'results/job_scores.csv')
 M=rows(B/'results/metrics.csv')
 assert len(M)==108
 for r in M:
  g=[z for z in jobs if all(z[k]==r[k] for k in ('scheme','policy','period','view')) and (r['business']=='ALL' or r['business']==z['business'])]
  assert len(g)==int(r['jobs'])==sum(int(r[k]) for k in ('win','tie','loss'))
  assert sum(int(a['windows']) for a in g)==int(r['windows'])
  for field in ['net_group_kWh','abs_group_kWh','node_h','valid_s']:
   assert abs(math.fsum(float(a[field]) for a in g)-float(r[field]))<1e-9,(field,r)
  assert abs(math.fsum(float(a['MAE_job_W']) for a in g)/len(g)-float(r['MAE_job_W']))<1e-9
 checks_run=[]
 for args in [['examples/check.py',str(B/'tests/actual.json')],['fixtures/check_research.py',str(B/'tests/research_actual.json')],['tools/check.py','--handoff',str(B)]]:
  cmd=[sys.executable,'-B',*args]
  z=subprocess.run(cmd,cwd=K,capture_output=True,text=True,encoding='utf8')
  checks_run.append(dict(argv=cmd,cwd=str(K),exit_code=z.returncode,stdout=z.stdout,stderr=z.stderr))
  assert z.returncode==0,(args,z.stderr)
  print(z.stdout.strip(),flush=True)
 assert 'STRUCTURE_OK' in checks_run[-1]['stdout']
 if record:
  sp=snapshot();start=read('audit/start.json')
  for k in sp:assert start[k]==sp[k],k
  save(D/'handoff.json',dict(status='completed_with_blockers',review='pending',R0_R6='PASS',T06='BLOCKED',publish=False,freeze=False,
    commit=FIX,regression_rows=len(reg),local_document_links=links,formal_checks=checks_run,all_input_digests_and_git_state_unchanged=True,
    reference_counts={k:len(v) for k,v in sp['inputs'].items()},previous_status=sp['git'],structure_only_is_insufficient=True))
  table(manifest,inventory())
 assert rows(manifest)==inventory()
 print('PASS',len(reg),'regression records,',len(M),'metrics,',links,'local links,',len(rows(manifest)),'manifest files + self.',sha(manifest))
if __name__=='__main__':
 assert sys.argv[1:] in (['--verify'],['--record'])
 check(sys.argv[1]=='--record')
