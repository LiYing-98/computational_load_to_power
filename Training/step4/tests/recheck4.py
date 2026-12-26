"""Independent verification from archived valley endpoints, support blocks and minute totals.
No import from the decomposition, forecast, generator or shared I/O modules."""
from pathlib import Path
from bisect import bisect_right
from collections import defaultdict
import csv,argparse,hashlib,json,statistics as st,math
p=argparse.ArgumentParser();p.add_argument('--repo',type=Path);p.add_argument('--out',type=Path)
args=p.parse_args();R=args.repo.resolve();O=args.out.resolve();D=R/'Training/step3';S=Path(__file__).resolve().parents[1]
U=O/'results';results=[]
def rows(p):
 with p.open(encoding='utf-8-sig',newline='') as f:yield from csv.DictReader(f)
def by(t,name='run_id'):
 r=defaultdict(list)
 for i in t:r[i[name]].append(i)
 return r
def check(task,k,field,unit,expected,actual,tol,how,path):
 d=abs(expected-actual)
 assert (O/path).is_file() or (S/path).is_file(),path
 results.append(['CV%03d'%len(results),task,k,'independent',field,unit,expected,actual,d,tol,how,path,'PASS' if d<=tol else 'FAIL','0为精确计数，连续量容差限数值舍入与历史表精度'])
 if d>tol:print(results[-1])
for n in ['lock','observation_lock']:
 a=json.loads((S/'audit'/f'{n}.json').read_text(encoding='utf8'))['sha256']
 bad=sum(hashlib.sha256(((S/'audit' if n=='lock' else S)/f).read_bytes()).hexdigest()!=v for f,v in a.items())
 check('T02',n,'changed','files',0,bad,0,'锁定记录与文件重新比对',f'audit/{n}.json')
obs=list(rows(U/'observations.csv'))
check('T02','index','views','views',686,len(obs),0,'逐行计数','results/observations.csv')
check('T02','index','jobs_with_views','jobs',168,sum(len({r['scope'] for r in v})>=4 for v in by(obs).values()),0,'全程与前中后索引','results/observations.csv')
work={q['run_id']:q for q in rows(D/'results/runs.csv') if q['quality']!='PASS_LIMITED'}
supp=by(rows(D/'results/support.csv'));dips=by(rows(D/'results/local_dips.csv'))
sd={k for k,r in work.items() if r['task']=='SD'}
detail=set();band=0;count64=0;short={}
for k in sd:
 blocks=[(float(z['start_s']),float(z['end_s'])) for z in supp[k]]
 def block(t):return bisect_right(blocks,(t,math.inf))-1
 data=sorted((float(v['start_s']),float(v['end_s']),v['truncated']=='True') for v in dips[k])
 def clusters(d,cut):
  acc=[]
  for pt in d:
   if acc and pt[0]-acc[-1][0]>cut+1e-8:
    if len(acc)>=10:yield acc
    acc=[]
   acc.append(pt)
  if len(acc)>=10:yield acc
 for c in clusters(data,60):
  for (a,b,cp),(g,h,cq) in zip(c,c[1:]):
   if cp or cq or block(a)!=block(g):continue
   assert blocks[block(a)][1]>=h-1e-7
   detail.add((k,round(a,5),round(g,5)));band+=int(11<=g-b<=12);count64+=int(int(work[k]['cards'])==64)
 for rule,cut in [('short60',60),('short120',120),('short_clean',60)]:
  short[k,rule]=[len(c) for c in clusters([pt for pt in data if pt[1]-pt[0]<5 and (rule!='short_clean' or not pt[2])],cut)]
def mcheck(name,exp,act,path='adjacent',tol=0,unit='pairs'):
 check('T08','local70',name,unit,exp,act,tol,'从原版逐谷端点和有效块重建','results/mechanism/'+path+'.csv')
adj=list(rows(U/'mechanism/adjacent.csv'))
actual={(r['run_id'],round(float(r['start_s']),5),round(float(r['next_s']),5)) for r in adj}
mcheck('identity_symmetric_difference',0,len(actual^detail));mcheck('n',len(detail),len(adj))
mcheck('band',band,sum(i['inside11_12']=='True' for i in adj));mcheck('card64',count64,sum(i['cards']=='64' for i in adj))
mcheck('review_n',9577,len(detail));mcheck('review_band',9458,band)
q=defaultdict(list)
for i in rows(U/'mechanism/episodes.csv'):
 if i['rule']!='all60':q[i['run_id'],i['rule']].append(int(i['n']))
mcheck('episode_sizes',0,sum(q[k]!=v for k,v in short.items()),'episodes',unit='job_rule')
ref={k:st.median(a) for (k,rule),a in short.items() if rule=='short60' and a}
actual={r['run_id']:float(r['inverse']) for r in rows(U/'mechanism/scale.csv') if r['protocol']=='block' and r['rule']=='short60' and r['metric']=='count'}
mcheck('held_scale',0,max(abs(st.mean(int(work[i]['cards'])*v for i,v in ref.items() if work[i]['cards']!=work[k]['cards'])/int(work[k]['cards'])-actual[k]) for k in sd),'scale',tol=1e-7,unit='events')
support=defaultdict(set)
for q in rows(O/'audit/splits.csv'):
 if q['role']=='train':support[q['split_id']].add(q['run_id'])
truth=defaultdict(dict)
for v in rows(D/'results/observed.csv'):
 if v['protocol']=='A' and float(v['origin_s'])==0 and v['scale_s']=='60':
  truth[v['run_id']][int(float(v['start_s']))]=(float(v['valid_s']),float(v['actual_W'] or 0))
def segment_energy(cells,lo,hi):
 return sum(max(0,min(hi,b)-max(lo,a))*w for a,b,w in cells if a<hi and b>lo)
for root in ['transfer','prior_transfer']:
 A=U/root;plans=list(rows(A/'sealed.csv'));templates=defaultdict(list)
 for i in rows(A/'templates.csv'):templates[i['representative'],i['method']].append(tuple(float(i[h]) for h in ('start_s','end_s','power_W')))
 nbad=0;emax=0
 for r in plans:
  k=r['run_id'];ids=r['donors'].split('|');rep=r['representative'];mu=st.median(float(work[i]['mean_W']) for i in ids)
  close=min(abs(float(work[i]['mean_W'])-mu) for i in ids)
  nbad+=int(k in ids or rep not in ids or not set(ids)<=support[r['split_id']] or abs(float(work[rep]['mean_W'])-mu)>close+.0001)
  for m in ['phase0','phase1','phase2','phase3','matched','blocks']:
   real=segment_energy(templates[rep,m],0,86400)/3600000
   emax=max(emax,abs(real-float(r['plan4_kWh_blocks'])))
 def cx(metric,u,e,v,t,b='sealed'):
  check('T04',root,metric,u,e,v,t,'锁表、原版全程、实际区间逐项积分','results/'+root+'/'+b+'.csv')
 cx('history_invalid','jobs',0,nbad,0);cx('plan24_closure','kWh',0,emax,1e-7)
 scores=list(rows(A/'scores.csv'));cx('constant_occupancy','pp',0,max(abs(float(v['pred_duty'])-100) for v in scores if v['method']=='constant'),1e-8,'scores')
 for key in (['N10742981','N10742982','N10742937','X04_083','X04_014'] if root=='transfer' else ['N10742995']):
  rep=next(v['representative'] for v in plans if v['run_id']==key)
  support0=[(float(v['start_s']),float(v['end_s'])) for v in supp[key]]
  for m in ['blocks','matched','phase0']:
   w=templates[rep,m];errors=[];sec=[]
   for a in range(0,int(float(work[key]['span_s']))-899,900):
    data=[truth[key][b] for b in range(a,a+900,60)]
    if min(t for t,j in data)<57-1e-7:continue
    pred=sum(segment_energy(w,max(a,l),min(h,a+900)) for l,h in support0 if l<a+900 and h>a)
    errors.append(abs(pred-sum(t*p for t,p in data)));sec.append(sum(t for t,p in data))
   v=next(i for i in scores if i['run_id']==key and i['method']==m and i['scale_s']=='900')
   cx(key+'_'+m+'_quarter_MAE','W',sum(errors)/sum(sec),float(v['offset0_mae_W']),2e-5,'scores')
   cx(key+'_'+m+'_card_h','card h',sum(sec)*int(work[key]['cards'])/3600,float(v['card_h']),1e-6,'scores')
for s in ['transfer','prior_transfer']:
 p=U/s/'amplitude.csv';d=list(rows(p))
 check('T06',s,'bounded_excess','W',0,max(max(0,float(i['observed_min_W'])-float(i['bounded_min_W']),float(i['bounded_peak_W'])-float(i['observed_peak_W'])) for i in d),1e-5,'约束变体与历史实测端点核对',f'results/{s}/amplitude.csv')
with (O/'audit/check_cross.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.writer(f);w.writerow('check_id task case_id scope metric unit expected actual abs_diff tolerance method evidence status note'.split());w.writerows(results)
print('independent cross checks',len(results))
assert all(r[-2]=='PASS' for r in results)
