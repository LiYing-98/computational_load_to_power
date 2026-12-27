"""Additional controls on copies of all real inputs, no attempt to change fitted data."""
import sys,os,tempfile,random,datetime,json,subprocess,copy
from pathlib import Path
B=Path(__file__).resolve().parents[1];sys.path.insert(0,str(B/'src'))
from guard import P,sha,table,save,rows
import groups,select_policy
def once(out):
 meta=[groups.from_row(x) for x in rows(P/'audit/groups.csv')]
 rng=random.Random(5327)
 saved={(r['run_id'],r['scheme']):r['history'].split('|') if r['history'] else [] for r in rows(P/'audit/folds.csv')}
 outrows=[]
 for i,t in enumerate(meta):
  j=t['id'];alts=meta.copy();rng.shuffle(alts)
  # Keep the real target identity, clock of origin, domain and allocation.
  alt=dict(t,ends=t['starts']+datetime.timedelta(days=10),latest=t['starts']+datetime.timedelta(days=11),
      observed_W=-9999,valid_s=0,actual_duration=1)
  hist=meta[(i+1)%len(meta)]
  cutoff=t['starts'];before=dict(hist,ends=cutoff-datetime.timedelta(microseconds=1))
  equal=dict(hist,ends=cutoff);after=dict(hist,ends=cutoff+datetime.timedelta(microseconds=1))
  assert groups.select(t,[before],'prior')==[hist['id']] and not groups.select(t,[equal,],'prior') and not groups.select(t,[after],'prior')
  assert groups.select(t,[dict(before,readable=cutoff)],'readable')==[hist['id']]
  assert not groups.select(t,[dict(before,readable=after['ends'])],'readable')
  for s in groups.SCHEMES:
   ref=sorted(saved[j,s]);baseline=groups.select(t,meta,s)
   assert baseline==ref==groups.select(alt,alts,s)
   sibling=dict(before,id=j+'-derived',group=t['group'],readable=cutoff)
   if s=='platform':sibling.update(platform='other',comparable=True)
   if 'disjoint' in s:sibling.update(hosts=['different'],n=1)
   assert 'same_group' in groups.reasons(t,sibling,s)
   assert groups.select(t,[sibling]+alts,s)==ref and j not in ref
   assert groups.select(t,[],s)==[]
   outrows.append(dict(scheme=s,run_id=j,reference_count=len(ref),target_replacement_unchanged=1,permutation_unchanged=1,
       empty_history_count=0,same_group_copy_excluded=1,prior_minus_equal_plus='1|0|0',readable_equal_plus='1|0',status='PASS'))
 assert len(outrows)==368
 # Intercept in-memory rows after verification, not the files. Shuffle and inject
 # real target outcome columns, then substitute deliberately different outcomes.
 obs={r['run_id']:r for r in rows(P/'results/jobs.csv')}
 hashes={}
 for variant in ['actual','substitution']:
  def inject(p):
   rr=rows(p)
   if p.name=='requests.csv':
    for r in rr:
     for key in ('cpu_proxy_mean_W','span_s','valid_s','gpu4_W','group_kWh','completion'):
      r[key]=obs[r['run_id']][key] if variant=='actual' else 'REPLACED'
    rng.shuffle(rr)
   if p.name in ('locked.csv','folds.csv') and p.parent.name!='registry':rng.shuffle(rr)
   return rr
  with tempfile.TemporaryDirectory(dir=B/'.runtime',prefix='perturb_') as tmp:
   select_policy.rows=inject;select_policy.O=Path(tmp)
   try:
    select_policy.main()
    h=sha(Path(tmp)/'results/selection.csv')
    assert h==sha(B/'results/selection.csv')
    hashes[variant]=h
   finally:
    select_policy.rows=rows;select_policy.O=B
 table(out/'control_groups.csv',outrows)
 save(out/'control_selection.json',dict(source_sha256=sha(P/'results/jobs.csv'),seed=5327,targets=len(meta),checks=len(outrows),selected=276,
    columns='cpu_proxy_mean_W span_s valid_s gpu4_W group_kWh completion',sha256=hashes,original=sha(B/'results/selection.csv'),status='PASS'))
if __name__=='__main__':
 assert __debug__
 d=B/'reproducibility'
 if sys.argv[1:]==['--verify']:
  case=Path(tempfile.mkdtemp(dir=B/'.runtime',prefix='controls_'))
  once(case)
  for f in ('control_groups.csv','control_selection.json'):assert sha(case/f)==sha(d/f)
  print('Verified supplementary controls in',case)
 elif len(sys.argv)>1:
  tmp=Path(sys.argv[1]).resolve()
  assert tmp==d or tmp.parent==B/'.runtime' and tmp.name.startswith('controls_')
  once(tmp)
 else:
  case=Path(tempfile.mkdtemp(dir=B/'.runtime',prefix='controls_'))
  resp=[]
  for t in (d,case):
   cmd=[sys.executable,'-B','reproducibility/controls.py',str(t)]
   x=subprocess.run(cmd,cwd=B,capture_output=True,text=True,encoding='utf8')
   resp.append(dict(argv=cmd,exit_code=x.returncode,stdout=x.stdout,stderr=x.stderr))
   if x.returncode:raise RuntimeError(x.stderr)
  for f in ('control_groups.csv','control_selection.json'):assert sha(case/f)==sha(d/f)
  save(d/'control_log.json',dict(program_sha256=sha(Path(__file__)),runs=resp,identical=True))
  print('PASS 368 real folds, 46 boundary triplets, 276 choices with injected/replaced target fields, two passes')
