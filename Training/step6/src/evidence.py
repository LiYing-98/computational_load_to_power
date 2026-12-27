"""T03. Compute gaps from published raw columns before reading the historical results."""
from base import *
from decimal import Decimal as D
import math,struct
def paper():
 out=[]
 for z in rows(O/'audit/paper_columns.csv'):
  v=z['family']=='VIN';n=D(z['source_N_W']);C=D(z['source_C_W']) if v else None
  g=list(map(D,z['gpu_values_or_total'].split('|')));k=int(z['active_cards']);G=sum(g)
  b=n-G;r=b-C if v else None;miss=sum(g[k:],D(0)) if v else D(0)
  unit=D('.0005') if v else D('0.5')
  ub=(1+len(g))*unit;ur=ub+unit
  out.append(dict(**z,proxy='Linux perf/Intel RAPL as reported; package coverage unverified' if v else '',
     B_mean_gap_W=b,R_mean_gap_W=r,omitted_idle_W=miss,uncertainty='rounding only +/- half last digit per input',
     limitation='published means only; no joint time support' if v else 'aggregated 8 GPUs; node IPMI boundary unverified; no C',
     G_total_W=G,B_lo_W=b-ub,B_hi_W=b+ub,R_lo_W=r-ur if v else None,R_hi_W=r+ur if v else None,
     wrong_active_only_R_W=r+miss if k and v else None,
     B_formula='N-sum(all 4)' if len(g)==4 else 'N-reported total G',R_formula='B-reported CPU' if v else '',
     boundary='Yokogawa + NVML + reported CPU' if v else 'IPMI + reported 8xGPU',
     role='mean_only_no_label',B_share_N_pct=b/n*100,R_share_N_pct=r/n*100 if v else None))
 table('results/published.csv',out)
 # This is a comparison with the archive, never a source of replacements.
 old=rows(F/'Training/step5/audit/external/vinnana.csv')
 lat=rows(F/'Node/step5/cooling/windows.csv');links=[]
 for a in out:
  if a['family']=='VIN':
   if not a['active_cards'] or a['active_cards']=='0':
    assert a['R_mean_gap_W']==D('217.471') and D(old[0]['idle_reported_W'])==D(a['source_C_W'])
    checks={'reported_idle_gap':'217.471'};diff=[a['R_mean_gap_W']-D('217.471')];source='Table 3 p12'
   else:
    source='Training/step5/audit/external/vinnana.csv'
    row,=[x for x in old if D(x['active_GPU'])==D(a['active_cards']) and D(x['added_processes'])==D(a['extra_processes'])]
    checks=dict(node_W='source_N_W',CPU_W='source_C_W',mean_s='nominal_s')
    diff=[D(row[h])-D(a[p]) for h,p in checks.items()]
  else:
   row,=[x for x in lat if (x['host_id'],x['model'])==(a['host'],a['condition'])]
   checks=dict(N_W='source_N_W',G_W='G_total_W',B_W='B_mean_gap_W',duration_s='nominal_s')
   diff=[D(row[h])-D(a[p]) for h,p in checks.items()];source='Node/step5/cooling/windows.csv'
  links.append(dict(condition=a['condition'],host=a['host'],archive=source,fields='|'.join(checks),max_delta=max(map(abs,diff)),status='PASS' if not any(diff) else 'REVIEW'))
 table('audit/table_check.csv',links)
 assert all(z['status']=='PASS' for z in links)
def audit():
 a=rows(T/'step2/results/components.csv');assert len(a)==2245
 out=[]
 for family,port in sorted(set((r['source_version_id'],r['port']) for r in a)):
  d=[r for r in a if (r['source_version_id'],r['port'])==(family,port)]
  ng=[r for r in d if r['N_W'] and r['G_W'] and r['gpu_full']=='1' and r['clocks_verified']=='1']
  assert not ng and all(not (x['B_W'] or x['R_W']) for x in d)
  out.append(dict(source=family,port=port,records=len(d),run_ids=len(set(z['run_id'] for z in d)),node_keys=len(set(z['node_id'] for z in d)),
    N_present=sum(bool(z['N_W']) for z in d),GPU4_present=sum(bool(z['G4_observed_W']) for z in d),
    GPU_other_present=sum(bool(z['G_observed_W']) for z in d),CPU_indicator_present=sum(bool(z['proxy_W']) for z in d),
    NG=len(ng),NGC=0,NG_proxy=0,original_level=d[0]['common_set'],exclusion=d[0]['limitation']))
 table('audit/component_census.csv',out)
 raw=rows(S/'audit/raw_match.csv')
 channels=collections.defaultdict(set)
 for x in raw:
  assert (x['channel'],x['used_columns']) in [('rapl','0,2'),('nvml','0,1,2,3')]
  channels[x['run_id'],x['host_id']].add(x['channel'])
 assert len(raw)==598 and len(channels)==299 and all(len(c)==2 for c in channels.values())
 jobs=rows(S/'results/jobs.csv')
 host=rows(S/'results/meter/host_windows.csv')
 masks=rows(S/'results/meter/masks.csv')
 windows=rows(S/'results/windows.csv')
 coverage=[];quarter=[]
 for j in jobs:
  rid=j['run_id'];n=int(j['hosts'])
  hosts={h for run,h in channels if run==rid}
  assert len(hosts)==n
  parts=sorted((int(a['start_us']),int(a['end_us'])) for a in masks if a['run_id']==rid and a['mask']=='joint')
  Q=[a for a in windows if a['run_id']==rid and a['scale_s']=='900' and a['eligible']=='1' and a['is_tail']=='0']
  for q in Q:
   l=int(float(q['start_s'])*1e6);u=l+900000000
   cut=[(max(t,l),min(w,u)) for t,w in parts if w>l and t<u]
   valid=sum(b-a for a,b in cut)/1e6;assert valid>=855 and abs(float(q['valid_s'])-valid)<1e-7
   key=sha(b''.join(struct.pack('<qq',*p) for p in cut))
   h=[x for x in host if x['run_id']==rid and x['scale_s']=='900' and x['start_s']==q['start_s']]
   assert {x['host_id'] for x in h}==hosts and all(x['support_sha256']==key==q['support_sha256'] for x in h)
   quarter.append(dict(run_id=rid,start_s=l//1000000,hosts=n,valid_s=valid,mask=key,components='G4+C_proxy',has_N=0,eligible_B=0,eligible_R=0))
  seconds=sum(b-a for a,b in parts)/1e6
  assert abs(seconds-float(j['valid_s']))<1e-7
  coverage.append(dict(run_id=rid,business=j['business'],host_codes=n,pairs=n,GC_proxy_valid_s=seconds,
    GC_proxy_node_h=seconds*n/3600,GC_proxy_q15=len(Q),GC_proxy_host_q15=n*len(Q),N_count=0,NG_windows=0,NGC_windows=0,
    NG_node_h=0,NGC_node_h=0,exclusion='no independent node input aligned to these node codes'))
 table('audit/kestrel.csv',coverage);table('audit/component_support.csv',quarter)
 print('Step2 components',len(a),'Step5 component-only',len(coverage),len(quarter),sum(x['hosts'] for x in quarter))
if __name__=='__main__':
 paper();audit()
