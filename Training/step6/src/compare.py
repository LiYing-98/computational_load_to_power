"""Strict CSV key, schema, status, missing and numerical value identity by full byte equality."""
from base import *
import re
def columns(p,h):
 for s,k in {
 'component_census':'source port','component_support':'run_id start_s','coverage':'source_id stage target boundary',
 'eagle_verify_clock':'host channel mapping','eagle_verify_clock_total':'reference mapping','eagle_verify_sources':'host source',
 'events':'host job edge width_s metric mapping','events_posthoc':'row_id i','events_posthoc_support':'host job','events_summary':'edge width_s metric scope mapping','exposure_clock':'job host channel',
 'latif_verify loo locks':'condition host regime model','mlperf_logs':'version path','paper_columns table_check published':'condition host',
 'search':'source_id channel query','files':'source_id item locator','ilo':'local_day host','acme':'table scope','candidates':'params_id parameter',
 'balance':'plan_id start end physical_key','grid':'plan_id start_s end_s','sensitivity':'unit_bias_W hosts hours',
 'decisions':'candidate target','alternative negative q3600 q900':'row_id i','distribution':'scope variable','scales':'step_s subset','shifts':'scenario grid_s',
 'check':'group host regime model','vin':'k quantity','decimal':'case step_s','partial_windows':'step_s grid_index','regression':'suite case','independent':'case field',
 'predictions':'target split_id run_id host_id window_key method','metrics':'target scope scheme model sample_key','windows':'family original_run host_id start end domain'
 }.items():
  if p.stem in s.split():return k.split()
 return [h[0]]
def run(root):
 dest=[]
 for p in sorted(root.rglob('*')):
  f=p.relative_to(root)
  if not p.is_file() or f.parts[0].startswith('.'):continue
  a=B/f
  assert a.is_file(),str(a)
  x=sha(a);z=sha(p);n='';key='sha256';note='bytes'
  if f.as_posix() in ['audit/begin.json','audit/end.json']:
   l=load(a);r=load(p);l.pop('utc');r.pop('utc');assert l==r
   note='only utc excluded';z=x=sha(json.dumps(r,sort_keys=True).encode())
  if p.suffix=='.csv':
   with p.open(encoding='utf-8-sig',newline='') as fp:
    it=csv.reader(fp);h=next(it);k=columns(p,h);key='+'.join(k);seen=set();n=0;nulls=0
    for row in it:
     assert len(row)==len(h),(f,row[:3])
     ids=tuple(row[h.index(s)] for s in k)
     assert ids not in seen,(f,ids)
     n+=1;seen.add(ids);nulls+=row.count('')
    note='bytes+unique keys; blanks='+str(nulls)
  if z!=x:print('MISMATCH',f,flush=True)
  dest.append(dict(artifact=f.as_posix(),key=key,reference_rows=n,replay_rows=n,hash_or_difference=x,tolerance=0,status='PASS' if z==x else 'FAIL',evidence=note))
 table(root/'.comparison.csv',dest)
 assert len(dest)>120 and all(x['status']=='PASS' for x in dest)
 print('same',len(dest))
if __name__=='__main__':run(Path(sys.argv[1]))
