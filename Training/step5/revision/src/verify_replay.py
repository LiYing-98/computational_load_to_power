"""Check an isolated reproduction against the delivered files. No request or score synthesis."""
import json,math,sys,collections,csv
from pathlib import Path
from guard import B,table,sha,save,rows
KEYS={
'audit/inputs':'repo_path','audit/versions':'path','audit/support':'run_id start_s',
'audit/platform':'scope scheme fold target_id candidate_id','audit/platform/folds':'fold','audit/platform/clock':'run_id',
'audit/platform/synthetic':'scheme fold','audit/platform/schemes':'scheme',
'audit/independent/checks':'route field','audit/independent/extreme_ties':'scheme view period policy business field',
'audit/independent/source_sha256':'path','audit/independent/strata_blend':'scheme view period policy','audit/independent/tables':'file',
'results/selection':'scheme policy run_id','results/coverage':'scheme policy run_id',
'results/metrics':'scheme view period policy business','results/job_scores':'scheme view period policy run_id',
'results/windows':'scheme view policy run_id start_s','audit/independent/selection':'scheme policy run_id','audit/independent/metrics':'scheme view period policy business',
'figures/index':'figure','registry/applicability':'params_id parameter','registry/validation_jobs':'params_id parameter run_id',
'tests/boundary_cases':'case','tests/regression':'suite case_id','tests/interface/parameters':'case ref',
'tests/interface/differences':'case level grid_index node_or_pool tasks start end','tests/interface/order':'original permutation',
'examples/summary':'plan_id'}
def paired_csv(ref,new,cols):
 a=rows(ref);b=rows(new)
 def idx(rr):
  return {tuple(r[k] for k in cols.split()):r for r in rr}
 l=idx(a);r=idx(b)
 diff=len(l.keys()^r.keys())+(len(a)-len(l))+(len(b)-len(r))
 peak=0.;nulls=flags=nums=0
 for k in l.keys()&r.keys():
  x,y=l[k],r[k]
  diff+=len(x.keys()^y.keys())
  for f in x.keys()&y.keys():
   v,w=x[f],y[f]
   if '' in (v,w):
    nulls+=1;diff+=int(v!=w);continue
   if f in cols.split() or any(token in f.lower() for token in ('status','sha','reason','method','branch','flag','policy','included','verdict','support_set','eligible','executed','pass')):
    flags+=1;diff+=int(v!=w);continue
   try:n,m=float(v),float(w)
   except ValueError:
    flags+=1;diff+=int(v!=w);continue
   assert math.isfinite(n) and math.isfinite(m)
   nums+=1;delta=abs(n-m);peak=max(peak,delta)
   diff+=int(delta>1e-9)
 return len(a),len(b),diff,peak,nulls,flags,nums
def compare(d):
 d=Path(d).resolve()
 assert d.parent==B/'.runtime' and d.name.startswith('rep_')
 log=json.loads((d/'reproducibility/commands.json').read_bytes())
 assert log['empty_at_start'] and log['same_programs'] and len(log['commands'])==11
 for p,h in log['inputs'].items():assert sha(B/p)==h,p
 assert all(not r['exit_code'] for r in log['commands'])
 rec=[];names=set()
 for q in sorted(d.rglob('*')):
  n=q.relative_to(d).as_posix()
  if not q.is_file() or n.startswith('.runtime/') or n in ('reproducibility/commands.json','reproducibility/replay.csv','reproducibility/comparison.json'):continue
  p=B/n;assert p.exists(),n
  names.add(n)
  eq=sha(q)==sha(p)
  comment=''
  if n.endswith('.csv'):
   keys=KEYS[n[:-4]]
   a,b,diff,peak,nulls,flags,nums=paired_csv(p,q,keys)
  else:
   a=b=1;keys='sha256';peak=nulls=flags=nums=0
   if n in ('audit/start.json','audit/unchanged.json'):
    old,new=[json.loads(f.read_bytes()) for f in [p,q]]
    del old['utc'],new['utc']
    diff=int(old!=new);keys='json';comment='仅排除本次采集时刻 utc'
   else:diff=int(not eq)
  rec.append(dict(file=n,key=keys,rows=a,replay_rows=b,mismatches=diff,max_abs_delta=peak,outcome='PASS' if not diff else 'FAIL',
    evidence='reproducibility/commands.json',null_checks=nulls,discrete_checks=flags,numeric_checks=nums,
    same_bytes=int(eq),reference_sha256=sha(p),repeat_sha256=sha(q),exclusion=comment))
 expected={k+'.csv' for k in KEYS}|{'tests/baseline.jsonl','tests/target.jsonl','tests/research_actual.json','tests/actual.json','figures/F01.png','figures/F02.png','audit/selection_lock.json','audit/unchanged.json'}
 assert expected<=names,expected-names
 for folder in ('tests','results','examples','figures','audit/independent','audit/platform'):
  missing={p.relative_to(B).as_posix() for p in (B/folder).rglob('*') if p.is_file() and p.suffix!='.py'}-names
  assert not missing,missing
 table(d/'reproducibility/replay.csv',rec)
 result=dict(files=len(rec),same_bytes=sum(x['same_bytes'] for x in rec),csv_files=sum(x['file'].endswith('.csv') for x in rec),
   csv_rows=sum(x['rows'] for x in rec if x['file'].endswith('.csv')),max_abs_delta=max(x['max_abs_delta'] for x in rec),
   failures=[r['file'] for r in rec if r['mismatches']],tolerance=1e-9,
   null_checks=sum(x['null_checks'] for x in rec),discrete_checks=sum(x['discrete_checks'] for x in rec),numeric_checks=sum(x['numeric_checks'] for x in rec))
 save(d/'reproducibility/comparison.json',result);print(result,flush=True)
 assert not result['failures']
if __name__=='__main__':compare(sys.argv[1])
