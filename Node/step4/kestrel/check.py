"""Independent readback of all Kestrel predictions and the accounting ledgers. Standard library."""
from pathlib import Path
from collections import defaultdict,Counter
import csv,statistics as st,json,math,hashlib,sys
D=Path(__file__).resolve().parent
if not __debug__:raise RuntimeError("Run without -O")
def read(k):
    with (D/(k+'.csv')).open(encoding='utf-8-sig',newline='')as h:
        a=list(csv.DictReader(h))
    assert a and all(None not in b and None not in b.values() for b in a),k
    return a
def group(a,k):
    g=defaultdict(list)
    for r in a:g[r[k]].append(r)
    return g
def key(a,k):
    d={r[k]:r for r in a}
    assert len(a)==len(d) and ''not in d
    return d
def eq(a,b,tol=1e-6):
    assert abs(float(a)-float(b))<tol,(a,b)
def digest(p):
    with p.open('rb')as h:return hashlib.file_digest(h,'sha256').hexdigest()
def run():
    source=read('sources')
    checks={}
    assert len(source)==1 and source[0]['doi']=='10.7799/3025227'
    if '--sources'in sys.argv:
        for item in read('inputs'):
            assert digest(D.parents[2]/item['relative_repo_path'])==item['sha256']
        checks['verified_inputs']=len(read('inputs'))
    w=key(read('windows'),'window_id');links=key(read('pairs'),'pair_id');u=group(read('socket_readings'),'window_id')
    assert len(w)==3640 and set(w)==set(u)
    assert Counter(r['state']for r in w.values())=={'S2':2424,'quiet_candidate':1214,'startup':2}
    val={}
    for k,x in w.items():
        assert not x['CPU_mean_W'] and x['source_id']==source[0]['source_id']
        assert len(u[k])==2 and {z['counter_name']for z in u[k]}=={'cpu-0','cpu-1'}
        assert all(z['unit']=='J' and not z['socket_id']for z in u[k])
        eq(float(x['to_ts'])-float(x['from_ts']),x['duration_s'])
        assert .95<=float(x['covered_s'])/float(x['duration_s'])<=1.000001
        for a in u[k]:eq(a['valid_s'],x['covered_s'])
        val[k]=sum(float(t['value'])for t in u[k])/float(x['covered_s'])
        eq(val[k],x['cpu_proxy_W'])
    checks.update(verified_energy_windows=len(val),checked_channels=len(u)*2)
    for k,z in links.items():
        i=z['from_window_id'];j=z['to_window_id']
        assert w[i]['host_id']==w[j]['host_id']==z['host_id']
        assert w[i]['deployment_id']==w[j]['deployment_id']
        assert not any(z['dC'+kind+'_W']or z['can_dC'+kind]!='False'for kind in ['01','12','02','22'])
        if z['pair_grade']=='C':
            assert w[i]['scan']==w[j]['scan'] and float(w[i]['demand'])<float(w[j]['demand'])
        else:
            assert w[i]['state']=='quiet_candidate'and w[j]['state']=='S2'and w[i]['caller_ids']
        eq(val[j]-val[i],z['proxy_delta_W'])
    q=key([r for r in read('quiet_pairs') if r['ref_post']],'window_id')
    assert len(q)==len({r['ref_post']for r in q.values()})==1213
    screen=key(read('quiet_screen'),'candidate_id')
    for k,z in q.items():
        r=screen[z['ref_post']]
        assert r['accepted']=='True' and all(int(float(r[m]))==0 for m in ('first_running','first_waiting','post_running','post_waiting','new_HTTP_lines','post_generation_rate','post_prompt_rate'))
        eq(r['duration_s'],8);eq(val[k]-val[z['ref_post']],z['active_minus_post_W'])
        eq(float(r['from_s'])-float(w[k]['to_ts']),z['gap_post_s'])
    checks.update(checked_pairs=len(links),proxy_quiet_pairs=len(q),accepted_quiet_screens=sum(x['accepted']=='True' for x in screen.values()))
    F=group(read('membership'),'fold_id')
    for k,rows in F.items():
        train=[z for z in rows if z['role']!='test'];test=[z for z in rows if z['role']=='test']
        assert not set(a for z in train for a in z['parents'].split())&set(a for z in test for a in z['parents'].split())
        if k.startswith(('K_Demand','K_Quiet')):assert not {r['planned_demand']for r in test}&{r['planned_demand']for r in train}
        if k.startswith('K_OtherHost'):assert not {r['host_id']for r in test}&{r['host_id']for r in train}
    coeff={}
    for r in read('training'):
        donor=r['window_ids'].split()
        assert len(donor)==int(r['training_n'])
        assert set(donor)<={z['window_id']for z in F[r['fold_id']]if z['role']!='test'}
        if r['model']=='zero':
            coeff[r['training_id']]=(0,0,0)
            continue
        if not donor:continue
        x=[math.log(float(w[a]['demand']))for a in donor]
        y=[val[a]-(val[q[a]['ref_post']]if r['target']=='gap_proxy'else 0)for a in donor]
        h=[w[a]['host_id']for a in donor];by=defaultdict(list)
        for k,t in zip(h,y):by[k].append(t)
        b=st.mean(st.median_low(z)for z in by.values());m=0
        if r['model']=='M3':
            m,b=st.linear_regression(x,y)
            eq(m,r['log_slope_W'])
        eq(b,r['intercept_W'])
        quiet=st.median(val[q[a]['ref_post']]for a in donor)if r['target']=='gap_proxy'else 0
        coeff[r['training_id']]=(m,b,quiet)
    pred=read('predictions')
    assert len(key(pred,'prediction_id'))==len(pred)
    checked=0;worst=0
    for r in pred:
        test=r['test_window_ids'].split();a=test[0]
        if r['available']=='False':
            assert r['reason'] and not r['prediction_W'] and r['donor_ids']not in coeff
            continue
        m,b,quiet=coeff[r['donor_ids']]
        level=lambda k:math.log(float(w[k]['demand']))
        truth=val[a];forecast=m*level(a)+b
        if r['target']=='dC22_proxy':
            truth=val[test[1]]-val[a]
            forecast=m*(level(test[1])-level(a))
        elif r['target']=='gap_proxy':
            truth-=val[test[1]]
        elif r['model_id']=='decomp_M3':
            forecast+=quiet
        eq(truth,r['truth_W']);eq(forecast,r['prediction_W']);eq(forecast-truth,r['error_W'])
        checked+=1;worst=max(worst,abs(forecast-float(r['prediction_W'])))
    checks.update(folds=len(F),training_manifests=len(read('training')),verified_predictions=checked,rejections=len(pred)-checked,max_abs_prediction_readback_error_W=worst)
    for r in read('metrics'):
        p=[i for i in pred if (r['family']=='all'or i['service_mode']==r['family'])and i['evaluation_id']==r['evaluation_id']and i['target']==r['target']and i['model_id']==r['method']]
        assert len(p)==int(r['n_total'])
        p=[i for i in p if i['available']=='True']
        assert len(p)==int(r['n'])
        if not p:continue
        e=[float(i['error_W'])for i in p]
        eq(st.mean(map(abs,e)),r['MAE_W']);eq(st.mean(e),r['bias_W'])
        eq(st.mean(st.mean(abs(float(x['error_W']))for x in z)for z in group(p,'host_id').values()),r['host_equal_MAE_W'])
        sorted_e=sorted(map(abs,e));h=.9*(len(e)-1);l=math.floor(h)
        eq(sorted_e[l]+(h-l)*(sorted_e[math.ceil(h)]-sorted_e[l]),r['p90_abs_W'])
        eq(max(map(abs,e)),r['max_abs_W'])
    checks.update(verified_metric_rows=len(read('metrics')),status='PASS')
    print(json.dumps(checks,ensure_ascii=False))
    if '--receipt' in sys.argv:
        (D/'check.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2),encoding='utf8',newline='\n')
if __name__=='__main__':run()
