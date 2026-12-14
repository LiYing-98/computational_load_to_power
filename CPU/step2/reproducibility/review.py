"""Read-only CPU_step2 public table audit. Python 3.10+, no external packages."""
from pathlib import Path
from collections import defaultdict
from statistics import median,mean
import math,csv
ROOT=Path(__file__).resolve().parents[1]
def table(name):
    with (ROOT/name).open(encoding='utf-8-sig',newline='') as source:
        return list(csv.DictReader(source))
def near(x,y):
    if not math.isclose(float(x),float(y),abs_tol=2e-7,rel_tol=1e-9):
        raise ValueError((x,y))
def intervals():
    native=defaultdict(list)
    for f in ['finite','offline','rate']:
        for d in ['cpu','gpu']:
            for r in table('04_temporal_analysis/case_'+f+'_'+d+'_native.csv'):
                if r['valid']!='True':continue
                p=float(r[d+'_W'])
                near(p,sum(float(r[d+str(i)+'_W']) for i in range(2 if d=='cpu' else 4)))
                native[r['case_id'],d].append((float(r['t0_s']),float(r['t1_s']),p))
    bins=defaultdict(list)
    for b in table('04_temporal_analysis/case_bins.csv'):
        bins[b['case_id']].append(b)
    windows=table('04_temporal_analysis/case_windows.csv')
    assert len(windows)==len(bins)==25
    total=0
    for r in windows:
        k=r['case_id'];c=native[k,'cpu'];g=native[k,'gpu'];pairs=[];i=j=0
        while i<len(c) and j<len(g):
            x,y,p=c[i];a,b,q=g[j]
            lo=max(x,a,0);hi=min(y,b,float(r['duration_s']))
            if lo<hi:pairs.append((lo,hi,p,q))
            if y<=b:i+=1
            if b<=y:j+=1
        def test(item,start,end,seconds):
            s=ec=eg=0.
            for a,b,x,y in pairs:
                if a>=end:break
                if b<=start:continue
                dt=min(b,end)-max(a,start)
                ec+=x*dt;eg+=y*dt;s+=dt
            near(s,item[seconds])
            if s:
                near(ec,item['cpu_J']);near(eg,item['gpu_J'])
                near(ec/s,item['cpu_W']);near(eg/s,item['gpu_W'])
        test(r,0,float(r['duration_s']),'valid_s')
        for row in bins[k]:
            test(row,float(row['t0_s']),float(row['t1_s']),'covered_s');total+=1
    print(len(windows),'case windows and',total,'joint bins reproduced from native intervals')
def main():
    if not __debug__:raise RuntimeError('Run without -O')
    master=table('01_data/run_master.csv')
    rows=table('analysis_runs.csv');x={r['run_id']:r for r in rows}
    assert len({r['run_id'] for r in master})==len(master)==2426
    assert {r['run_id'] for r in master if r['eligible_pair']=='True'}==set(x)
    assert len(x)==len(rows)==2424 and sum(r['condition_role']=='holdout' for r in rows)==495
    assert len({r['scan_group_id'] for r in rows})==22
    for r in rows:
        assert r['label_status']=='proxy_only'
        near(r['cpu_W'],float(r['cpu0_W'])+float(r['cpu1_W']))
        for d in ['cpu','gpu']:near(r[d+'_J'],float(r[d+'_W'])*float(r['valid_s']))
        near(r['cpu_share'],float(r['cpu_W'])/(float(r['cpu_W'])+float(r['gpu_W'])))
    for h in table('02_state_power/hardware_session_summary.csv'):
        f=h['family'];g=[r for r in rows if r['family']==f]
        near(len(g),h['n']);near(median(float(r['cpu_W']) for r in g),h['cpu_median_W'])
        dev=[r for r in g if r['condition_role']=='development']
        hold=[r for r in g if r['condition_role']=='holdout']
        assert {r['demand'] for r in dev}.isdisjoint({r['demand'] for r in hold})
        v=sorted(float(r['cpu_W']) for r in dev)[(len(dev)-1)//2]
        for r in hold:near(r['pred_M0_W'],v)
        print(f,len(g),'runs;',len(hold),'held out; M0 MAE (W)',round(mean(abs(float(r['cpu_W'])-v) for r in hold),6))
    pred=table('05_simplification/scored_predictions.csv');keys=set();groups=defaultdict(list)
    for r in pred:
        ev,f,c,run=(r[k] for k in ('evaluation','family','candidate','run_id'))
        assert (ev,c,run) not in keys
        keys.add((ev,c,run))
        group=groups[ev,f,c]
        obs=x[run];p=r['prediction_W']
        assert r['family']==obs['family'] and r['real_holdout']=='True' and r['independent_session']=='False'
        assert bool(p)==(r['scored']=='True')==(not r['support_status'].startswith('unsupported'))
        if not p:
            assert not any(r[k] for k in ('error_W','abs_error_W','ape','delta'))
            group.append(None);continue
        if ev=='condition':
            assert obs['condition_role']=='holdout'
            near(p,obs['pred_'+c+'_W'])
        y=float(obs['cpu_W']);g=float(obs['gpu_W']);e=float(p)-y
        near(y,r['cpu_W']);near(g,r['gpu_W']);near(e,r['error_W'])
        near(abs(e),r['abs_error_W']);near(abs(e)/y,r['ape']);near(abs(e)/(y+g),r['delta'])
        group.append((e,abs(e)/y,abs(e)/(y+g)))
    assert len(keys)==7632
    metrics=[r for r in table('05_simplification/evaluation_metrics.csv') if r['support']=='full' and r['weighting']=='run']
    assert len(groups)==len(metrics)==48
    for m in metrics:
        group=groups.pop((m['evaluation'],m['family'],m['candidate']))
        z=[v for v in group if v is not None]
        near(len(z),m['n_scored']);near(len(group),m['n_eval'])
        if z:
            err,ape,delta=zip(*z)
            near(mean(map(abs,err)),m['mae_W']);near(mean(err),m['bias_W'])
            near(math.sqrt(mean(x*x for x in err)),m['rmse_W'])
            near(mean(ape),m['mape']);near(mean(delta),m['delta_mean'])
    print(len(keys),'prediction records;',len(metrics),'full-support rows checked')
    intervals()
    print('PASS: proxy measurements and conditional holdouts only')
if __name__=='__main__':main()
