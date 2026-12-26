"""M audit. Rebuild from Step3 jobs, observed A minutes/quarters and support.
No import of the predictor or shape code. Old path also checked from archived values.
"""
import argparse,csv,collections,json,statistics as st,math
from pathlib import Path
from fractions import Fraction as F
from decimal import Decimal
def rd(p):
 with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def write(p,L):
 with p.open('w',encoding='utf-8-sig',newline='') as fp:
  w=csv.DictWriter(fp,list(L[0]),lineterminator='\n');w.writeheader();w.writerows(L)
def sums(r,f):return math.fsum(float(z[f]) for z in r)
def avg(r,f):return sums(r,f)/len(r)
def run(repo,out):
 t=repo/'Training';s=t/'step4';old=s/'revision';up=t/'step3';b=out/'results';a=out/'audit'
 J={z['run_id']:z for z in rd(up/'revision/results/jobs.csv') if z['task']=='SD' and z['quality']=='full' and z['source']=='S01' and z['hardware']=='H100' and z['model']=='Stable Diffusion v2'}
 assert len(J)==25
 M=collections.defaultdict(dict);Y=collections.defaultdict(dict);SUP=collections.defaultdict(list)
 for z in rd(up/'results/observed.csv'):
  i=z['run_id']
  if i in J and z['origin_s']=='0' and z['protocol']=='A' and z['scale_s'] in ['60','900']:
   d=(M if z['scale_s']=='60' else Y)[i];x=int(z['start_s'])
   assert x not in d;d[x]=z
 for z in rd(up/'results/support.csv'):
  if z['run_id'] in J:SUP[z['run_id']].append((float(z['start_s']),float(z['end_s'])))
 assert set(SUP)==set(J)==set(Y)==set(M)
 def exposure(i,x,y):return math.fsum(max(0,min(y,r)-max(x,l)) for l,r in SUP[i] if l<y and r>x)
 def blocks(i):
  bins=collections.defaultdict(list)
  for start,z in M[i].items():
   if z['tail']=='False':bins[start//300].append(z)
  whole=[]
  for ix,g in sorted(bins.items()):
   if len(g)==5:
    assert len(whole)==ix and sorted(int(h['start_s']) for h in g)==list(range(300*ix,300*(ix+1),60))
    whole.append(float(sum(Decimal(r['actual_W'])*Decimal(r['valid_s']) for r in g)/sum(Decimal(r['valid_s']) for r in g)))
  assert len(whole)==int(float(J[i]['span_s'])//300)
  return whole,4*float(J[i]['per_card_headless_W'])
 selected=rd(b/'selection.csv');sel={z['split_id']:z for z in selected}
 assert len(sel)==len(selected)==50
 oldlock={z['split_id']:z for z in rd(old/'results/r02/locked.csv')}
 refs={};pool_power={};audit=[];mx=collections.defaultdict(float)
 def eq(label,x,y,tol=1e-5):
  gap=abs(float(x)-float(y));mx[label]=max(mx[label],gap)
  assert gap<=tol,(label,x,y,gap,tol)
 for key,j in J.items():
  for p in ('same','prior'):
   fid=p+'-'+key;z=sel[fid]
   H={k:F(h['per_card_full_W'])*4 for k,h in J.items() if k!=key and h['active_cards']==j['active_cards'] and (p=='same' or h['end']<j['start'])}
   assert '|'.join(sorted(H))==z['donor_ids']==oldlock[fid]['donor_ids'] and int(z['n_candidates'])==len(H)
   assert z['group_id']=='NLR-'+key[1:] and z['cutoff']==(j['start'] if p=='prior' else '')
   if not H:
    assert not any(z[f] for f in ('median_W4','nearest_W4','tied_ids','corrected_rep','frozen_rep')) and z['branch']=='no_same_business_history'
    continue
   middle=st.median(H.values());nearest=min(abs(x-middle) for x in H.values());ties=sorted(i for i in H if abs(H[i]-middle)==nearest)
   binary={i:4*float(J[i]['per_card_full_W']) for i in H}
   oldmid=st.median(binary.values());legacy=min(binary,key=lambda i:(abs(binary[i]-oldmid),i))
   assert F(z['median_W4'])==middle and F(z['nearest_W4'])==nearest
   assert z['tied_ids']=='|'.join(ties) and z['corrected_rep']==ties[0] and z['frozen_rep']==oldlock[fid]['representative']==legacy
   assert int(z['changed'])==int(legacy!=ties[0])
   refs[p,key]={'frozen':legacy,'corrected':ties[0]};pool_power[p,key]=float(sum(H.values())/len(H))
 assert len(refs)==36
 for r in rd(a/'m_isolation.csv'):assert r['digest']==r['masked_digest'] and int(r['target_not_in_history'])==int(r['target_not_in_minute_input'])==1
 assert len(rd(a/'m_isolation.csv'))==100
 template={k:blocks(k) for k in sorted({i for item in refs.values() for i in item.values()})}
 for r in rd(b/'m/templates.csv'):
  k=r['representative'];x=int(float(r['start_s']))
  eq('rebuilt_block_W4',r['level_W4'],template[k][0][x//300]);eq('block_support_s',r['valid_s'],exposure(k,x,x+300),1e-6)
 # Build only data that the selected histories and prior protocol support.
 P={(v['split_id'],v['method']):v for v in rd(b/'m/plans.csv')}
 paired=rd(b/'paired_windows.csv');win={(r['protocol'],r['run_id'],r['method'],float(r['start_s'])):r for r in paired}
 assert len(win)==len(paired)
 oldwin={(r['protocol'],r['run_id'],r['method'],float(r['start_s'])):r for r in rd(old/'results/r02_windows.csv') if r['cohort']!='same11'}
 assert set(win)==set(oldwin)
 jobs=rd(b/'paired_jobs.csv');J2={(r['protocol'],r['run_id'],r['method']):r for r in jobs}
 assert len(J2)==len(jobs)==108
 methods=['constant','matched','blocks'];ind={};checked=0;eligible=0
 for (pr,k),reps in sorted(refs.items()):
  n=int(J[k]['active_cards']);sid=pr+'-'+k
  for meth in methods:
   j=J2[pr,k,meth]
   assert int(j['common11'])==int(('prior',k) in refs)
   for version,rep in reps.items():
    v,body=template[rep];end=300*len(v)
    if meth=='constant':values=[pool_power[pr,k]];body=values[0];end=300
    elif meth=='matched':values=[v[0]]+[st.fmean(v[1:])]*(len(v)-1)
    else:values=v
    area=(300*math.fsum(values)+(86400-end)*body)/3600000
    eq('plan_24h_kWh4',P[sid,meth][version+'_kWh4_24h'],area,1e-9)
    if meth=='constant':eq('plan_168h_kWh4',P[sid,meth][version+'_kWh4_168h'],area*7,1e-9)
    valid=loss=0.;count=0
    for x,obs in Y[k].items():
     kw=(pr,k,meth,x);r=win[kw];u=oldwin[kw]
     y=float(obs['end_s']);mask=exposure(k,x,y)
     assert float(r['origin_s'])==0
     eq('end_s',r['end_s'],y,1e-6);eq('support_s',r['valid_s'],mask,1e-6);eq('support_s',mask,obs['valid_s'],1e-6)
     eq('observed_W4',r['actual_W4'],obs['actual_W']);eq('prior_window_W4',u['actual_W4'],obs['actual_W'])
     ok=(y-x==900 and all(exposure(k,i,i+60)>=57-1e-10 for i in range(x,x+900,60)))
     assert int(r['eligible'])==int(u['eligible'])==int(ok)
     if not ok:assert r['reason']
     # Exact overlap with the Step3 observed support. No use of predicted minutes.
     energy=math.fsum(exposure(k,h,min(y,h+300))*(values[h//300] if h<end else body) for h in range(x,math.ceil(y),300))
     predicted=energy/mask
     eq('predicted_W4',r[version+'_pred_W4'],predicted)
     if version=='frozen':eq('archived_pred_W4',u['predicted_W4'],predicted)
     gap=abs(predicted-float(obs['actual_W']))
     if ok:
      eq('window_abs_W4',r[version+'_abs_W4'],gap);eq('window_abs_kWh',r[version+'_abs_group_kWh'],gap*mask*n/14400000,1e-9)
      loss+=gap*mask;valid+=mask;count+=1
     if version=='frozen':
      checked+=1;eligible+=int(ok)
    level=loss/valid;g=level*n/4000;E=loss*n/14400000
    assert count==int(j['n_windows']) and j[version+'_rep']==rep
    eq('job_s',j['valid_s'],valid,1e-6);eq('job_W4',j[version+'_mae_W4'],level)
    eq('group_kW_as_W',float(j[version+'_group_mae_kW'])*1000,g*1000);eq('job_abs_kWh',j[version+'_group_abs_kWh'],E,1e-9)
    ind[version,pr,k,meth]=dict(rule=version,protocol=pr,run_id=k,cards=n,representative=rep,method=meth,n_windows=count,valid_s=valid,mae_W4=level,group_mae_kW=g,sum_abs_group_kWh=E)
    audit.append(ind[version,pr,k,meth])
   eq('delta_W4',j['delta_new_minus_old_W4'],ind['corrected',pr,k,meth]['mae_W4']-ind['frozen',pr,k,meth]['mae_W4'])
 assert len(win)==checked
 write(a/'independent_jobs.csv',audit)

 co=rd(b/'cohorts.csv');assert len(co)==36
 common={k for pr,k in refs if pr=='prior'}
 for z in co:
  rule=z['rule'];pr='prior' if z['cohort']=='prior11' else 'same';meth=z['method']
  ids=sorted(set(J) if z['cohort']=='same25' else common)
  vals=[ind[rule,pr,k,meth] for k in ids]
  reps={v['representative'] for v in vals}
  def weight(y):
   if z['weighting']=='job':return st.fmean(y)
   return st.fmean(st.fmean(v for i,v in zip(ids,y) if refs[pr,i][rule]==rp) for rp in sorted(reps))
  gain=[ind[rule,pr,k,'matched']['mae_W4']-ind[rule,pr,k,'blocks']['mae_W4'] for k in ids]
  assert int(z['n_jobs'])==len(ids) and int(z['n_windows'])==sum(v['n_windows'] for v in vals) and int(z['n_reps'])==len(reps)
  w=sum(g>1e-5 for g in gain);l=sum(g< -1e-5 for g in gain)
  assert (w,len(ids)-w-l,l)==tuple(int(z[f]) for f in ('wins','ties','losses'))
  eq('cohort_W4',z['mae_W4'],weight([v['mae_W4'] for v in vals]));eq('cohort_group_W',1000*float(z['group_mae_kW']),1000*weight([v['group_mae_kW'] for v in vals]))
  eq('cohort_abs_kWh',z['sum_abs_group_kWh'],sums(vals,'sum_abs_group_kWh'),1e-9)
  eq('cohort_gain_W4',z['matched_minus_blocks_W4'],weight(gain))
  eq('median_gain_W4',z['median_gain_W4'],st.median(gain))
 for z in rd(b/'catalog_delta.csv'):
  assert z['status']=='offline'
  for rule,label in [('corrected','new'),('frozen','old')]:
   subset=[r for r in audit if r['rule']==rule and r['protocol']=='same' and str(r['cards'])==z['cards'] and r['method']==z['method']]
   assert len(subset)==int(z['n_jobs']) and sum(x['n_windows'] for x in subset)==int(z['n_windows'])
   eq('catalog_W4',avg(subset,'mae_W4'),z[label+'_mae_W4'])
 contrib=[]
 for z in rd(b/'m/contributions.csv'):
  rule=z['rule'];ids=z['ids'].split('|')
  delta=[ind[rule,'prior',i,'blocks']['mae_W4']-ind[rule,'same',i,'blocks']['mae_W4'] for i in ids]
  eq('contribution_W4',z['contribution_W4'],math.fsum(delta)/len(common))
  eq('contrast_W4',z['prior_minus_same_W4'],st.fmean(delta))
  assert set(ids)<=common;contrib.append(dict(rule=rule,group=z['subgroup'],n=len(ids),difference_W4=st.fmean(delta),contribution_W4=math.fsum(delta)/len(common)))
 write(a/'independent_contributions.csv',contrib)
 report=dict(status='PASS',procedure='Step3 A quarters, 5-minute blocks from separate A minutes, intersect with Step3 support, rational choice',
   candidate_sets=len(sel),supported=len(refs),changed=sum(int(z['changed']) for z in selected),window_pairs=checked,eligible_window_pairs=eligible,job_pairs=len(jobs),summary_rows=len(co),catalog_rows=len(rd(b/'catalog_delta.csv')),max_difference=dict(mx))
 (a/'independent_m.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8');print('independent M',report)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--repo',type=Path,required=True);p.add_argument('--out',type=Path,required=True);args=p.parse_args()
 run(args.repo.resolve(),args.out.resolve())
