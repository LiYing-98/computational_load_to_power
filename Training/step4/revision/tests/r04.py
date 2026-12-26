"""Independent check: Step3 observations and upstream job metadata. No R04 imports."""
from pathlib import Path
import argparse,csv,collections,statistics as stats,re,math
P=argparse.ArgumentParser();P.add_argument('--repo',type=Path,required=True);P.add_argument('--out',type=Path,required=True)
args=P.parse_args();t=args.repo.resolve()/'Training';o=args.out.resolve();b=o/'results';a=o/'audit'
def read(p):
    with open(p,encoding='utf-8-sig',newline='') as f:yield from csv.DictReader(f)
J={j['run_id']:j for j in read(t/'step3/revision/results/jobs.csv') if j['source']=='X04' and j['quality']=='PASS_MAIN'}
minute=collections.defaultdict(dict)
support=collections.defaultdict(float)
for z in read(t/'step3/results/support.csv'):
    if z['run_id'] in J:support[z['run_id']]+=float(z['end_s'])-float(z['start_s'])
for z in read(t/'step3/results/observed.csv'):
    k=z['run_id']
    if k in J and z['protocol']=='A' and z['origin_s']=='0' and z['scale_s']=='60' and z['tail']=='False' and float(z['valid_s'])>=57:
        x=int(z['start_s']);assert x not in minute[k]
        minute[k][x]=(float(z['actual_W']),float(z['valid_s']))
keys='category method size model precision batch microbatch accum seq_or_resolution dp tp pp save_rule eval_step'.split()
for k,j in J.items():
    assert abs(support[k]-float(j['valid_s']))<1e-5
    j['method']=j['method'].lower();j['category']=int(j['method']=='full');j['category']=str(j['category'])
    j['save_rule']=j['save_rule'] if j['save_rule'].isdigit() else ''
    m=re.search(r'(?i)(?:^|[- ])([0-9]+(?:\.[0-9]+)?)(B|M)(?=-|$)',j['model'])
    j['size']=float(m[1])*(.001 if m[2].upper()=='M' else 1) if m else ''
    j['eval_step']=''
E={(z['run_id'],z['tier']):z for z in read(b/'r04_errors.csv')}
F={(z['run_id'],int(z['field_order'])):z for z in read(b/'r04_fields.csv') if z['tier']=='B3'}
out=[];series=[];maxerr=collections.defaultdict(float)
def test(name,main,alt,unit='count',tol=0,ref='',evidence='results/r04_errors.csv'):
    gap=abs(main-alt);ok=gap<=tol
    out.append(dict(check_id='R04_%03d'%(len(out)+1),task='R04',scope=name,protocol='same',keys='X04 PASS_MAIN',baseline_value=ref,revised_value=main,independent_value=alt,
        units=unit,tolerance=tol,difference=gap,result='PASS' if ok else 'FAIL',explanation='Step3 A minutes, support and revision jobs, independent set filters',evidence=evidence))
    assert ok,(name,main,alt)
for k,j in J.items():
    W=[]
    for x in range(0,max(minute[k])+1,900):
        L=[minute[k].get(m) for m in range(x,x+900,60)]
        if None in L:continue
        v=sum(d for _,d in L);W.append((sum(y*d for y,d in L)/v,v))
    A={i for i,d in J.items() if i!=k and d['hardware']==j['hardware'] and d['active_cards']==j['active_cards']}
    for p in range(15):
        if p:
            field=keys[p-1];v=j[field];known={i for i in A if J[i][field]};same={i for i in known if J[i][field]==v}
            z=F[k,p];assert len(A)==int(z['n_in'])
            if v:assert [len(same),len(known-same),len(A-known)]==list(map(int,[z['n_same'],z['n_other'],z['n_missing']]))
            else:assert z['n_same']==z['n_other']==z['n_missing']==''
            after=same or A
            assert (A-after)==set(filter(None,z['removed_ids'].split('|')))
            A=after
        if p not in (0,1,5,12,13,14):continue
        tier={0:'B0',1:'B1',5:'B2',12:'before_save',13:'B3_plan',14:'B3'}[p];r=E[k,tier]
        assert A==set(r['donor_ids'].split('|')) and len(W)==int(r['n_windows'])
        val=stats.mean(4*float(J[i]['per_card_full_W']) for i in sorted(A))
        net=sum((val-y)*d for y,d in W);loss=sum(abs(val-y)*d for y,d in W)
        u=dict(run_id=k,tier=tier,predicted_mean_W4=val,mae_W4=loss/sum(d for _,d in W),wape_pct=100*loss/sum(y*d for y,d in W),
           visible_abs_kWh=abs(val*support[k]/3600000-float(j['group_kWh'])),net_abs_kWh=abs(net)/3600000,sum_abs_kWh=loss/3600000)
        for col in list(u)[2:]:maxerr[col]=max(maxerr[col],abs(u[col]-float(r[col])))
        series.append(u)
test('target count',len(E)//6,len(J))
test('distinct names',len({z['model'] for z in E.values()}),len({j['model'] for j in J.values()}))
test('unique triples',len(J),len({(j['method'],j['model'],j['hardware']) for j in J.values()}))
for col,v in maxerr.items():test('max difference '+col,v,0,'kWh' if col.endswith('kWh') else '%' if col=='wape_pct' else 'W4',1e-9 if col.endswith('kWh') else 1e-5)
for tier in ['B0','B1','B2','before_save','B3_plan','B3']:
    sub=[z for z in series if z['tier']==tier]
    test(tier,stats.mean(float(E[z['run_id'],tier]['mae_W4']) for z in sub),stats.mean(z['mae_W4'] for z in sub),'W4',1e-5,stats.mean(float(E[z['run_id'],tier]['archived_MAE_W4']) for z in sub))
for threshold in (20,30):test('relative >'+str(threshold),sum(float(z['wape_pct'])>threshold for z in E.values() if z['tier']=='B3'),sum(z['wape_pct']>threshold for z in sub))
test('missing save exits',len(list(read(b/'r04_exits.csv'))),sum(int(z['n_removed_missing']) for (k,p),z in F.items() if p==13))
test('all flow rows checked',len(F),len(J)*14)
raw={float(z['start_s']):float(z['power_W']) for z in read(t/'step4/results/transfer/templates.csv') if z['representative']=='X04_004' and z['method']=='blocks'}
assert sorted(raw)==[0,300,600,900]
R=[z for z in read(b/'r04_ties.csv') if z['representative']=='X04_004']
test('004 no observable contrast',sum(int(x['different_windows']) for x in R),0,evidence='results/r04_ties.csv')
for r in R:
    y=[v for v,d in sorted(minute[r['run_id']].items())];assert len(y)>=15
    assert abs(float(r['eligible_fallback_s'])-(int(r['n_windows'])-1)*900)<1e-5
test('004 head energy',max(abs(float(x['first_delta_Wh4'])) for x in R),0,'Wh4',1e-6,evidence='results/r04_ties.csv')
test('complete isolations',sum(z['original_digest']==z['masked_digest'] for z in read(a/'r04_isolation.csv')),2*len(J))
for path,L in [(a/'r04_rechecks.csv',out),(b/'r04_independent.csv',series)]:
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,list(L[0]),lineterminator='\n');w.writeheader();w.writerows(L)
print('R04 independent',len(out),'PASS')
