"""Cross-check registry and exact one-hour integrals with direct formulae."""
import json,sys,math,argparse,statistics as st,csv,collections
from pathlib import Path
P=argparse.ArgumentParser();P.add_argument('--repo',type=Path,required=True);P.add_argument('--out',type=Path,required=True)
a=P.parse_args();o=a.out.resolve();s=a.repo.resolve()/'Training/step4';b=o/'results'
def read(p):
    with open(p,encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
C=[]
def check(key,x,y=0,tol=0,unit='count',evidence='results/r05_calls.csv'):
    delta=abs(x-y)
    C.append(dict(check_id='CAT_%03d'%(len(C)+1),task='R05',scope='registry',protocol='formula',keys=key,baseline_value='',revised_value=x,independent_value=y,units=unit,
        tolerance=tol,difference=delta,result='PASS' if delta<=tol else 'FAIL',explanation='direct formula, cross table or initial sample',evidence=evidence))
    assert delta<=tol,(key,x,y)
reg=collections.defaultdict(dict);J={j['run_id']:j for j in read(s.parent/'step3/revision/results/jobs.csv') if j['source']=='S01'}
assert (s/'registry/parameters.csv').read_bytes()==(o/'registry/parameters.csv').read_bytes()
for row in read(o/'registry/parameters.csv'):
    rid=row['registry_id'];p=row['parameter'];val=float(row['value']);reg[rid][p]=val
    if row['expression'] in ('H/S','F'):
        source={'base_W':'per_card_full_W' if row['expression']=='F' else 'per_card_headless_W','loss_Wh':'head_deficit_Wh4','start_s':'head_valley_s'}[p]
        ids=row['run_ids'].split()
        assert set(ids)=={k for k,v in J.items() if v['active_cards']==row['cards'] and (not row['business'] or v['task']==row['business'])}
        check(rid+' '+p,val,st.mean(float(J[k][source]) for k in ids)/(4 if p=='loss_Wh' else 1),1e-6,row['unit'],'registry/parameters.csv')
M={z['model_id']:z for z in read(o/'registry/models.csv')};calls=read(b/'r05_calls.csv')
check('covered entries',len(calls),sum(x['status']!='offline' for x in M.values()))
for z in calls:
    k=z['model_id'];model=M[k]
    plan=json.loads((o/'plans/catalog'/(k+'.json')).read_text(encoding='utf8'))
    g=plan['groups'][0];n=len(g['cards']);p=reg[g['registry_id']];m=model['method']
    Q=read(o/model['test_evidence'])
    if model['status']=='unsupported':
        assert not p and not z['first_W'] and not z['hour_kWh'] and not any(x['known_kWh'] or x['total_kWh'] for x in Q)
        check(k,float(z['unknown_card_h']),n,1e-9,'card h');continue
    def area(t):
        work=t*p['base_W']
        if m=='S':
            d=p['start_s'];e=p['loss_Wh'];work-=3600*e*min(t/d,1) if d else 0
        if 'stage' in m:
            dur=max(0,min(t-p['stage_at_s'],p['stage_length_s']))
            T=p['high_s']+p['low_s'];high=math.floor(dur/T)*p['high_s']+min(dur%T,p['high_s'])
            work+=high*p['high_W']+(dur-high)*p['low_W']-dur*p['base_W']
        return work*n/3600000
    check(k+' all quarters',max(abs(float(x['total_kWh'])-(area((j+1)*900)-area(j*900))) for j,x in enumerate(Q)),0,1e-9,'kWh',model['test_evidence'])
    check(k+' one hour',float(z['hour_kWh']),area(3600),1e-9,'kWh')
A=read(s/'results/transfer/amplitude.csv');amp=[]
for r in A:
    low,high,umin,umax,bmin,bmax=[float(r[k+'_W']) for k in ['observed_min','observed_peak','unrestricted_min','unrestricted_peak','bounded_min','bounded_peak']]
    amp.append(dict(**r,unrestricted_over=int((umin<low-1e-5) or (umax>high+1e-5)),bounded_over=int((bmin<low-1e-5) or (bmax>high+1e-5))))
ev='results/r05_amplitude.csv'
check('amplitude pairs',len(amp),128,evidence=ev)
check('exceed',sum(x['unrestricted_over'] for x in amp),sum(int(x['n_adjusted'])>0 for x in A),evidence=ev)
check('bounded exceed',sum(x['bounded_over'] for x in amp),evidence=ev)
check('bounded energy residual',max(abs(float(x['residual_J'])) for x in amp),0,1e-6,'J',ev)
R=read(b/'r05_validation.csv');B={r['registry_id']:r for r in read(s/'results/fit/registry.csv')}
for x in R:
    z=B[x['registry_id']];assert z['target_key']==x['run_id'] and x['run_id'] not in z['donor_ids'].split('|')
    assert z['donors_key']==x['donors_key']
check('unique validation',len({(z['model_id'],z['run_id']) for z in R}),len(R),evidence='results/r05_validation.csv')
for path,L in [(o/'audit/r05_rechecks.csv',C),(b/'r05_amplitude.csv',amp)]:
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,list(L[0]),lineterminator='\n');w.writeheader();w.writerows(L)
print('R05 independent',len(C),'PASS')
