"""Check public CSV evidence without access to local raw headers. Python 3.11+."""
import csv
import math
from collections import defaultdict
from pathlib import Path
from statistics import mean, correlation

ROOT = Path(__file__).resolve().parents[1]
CANDIDATES = ['M0','M1','M2','M3','M4a','M4b']


def rows(name):
    with (ROOT/name).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def check():
    if not __debug__:
        raise RuntimeError('Assertions must be enabled.')
    cohort = rows('analysis_runs.csv')
    full = rows('01_data/paired_run_master.csv')
    scored = rows('05_evaluation/scored_predictions.csv')
    assert len(full)==694 and len(cohort)==274 and len(scored)==1644
    actual={r['run_id']:r for r in full if r['eligible_proxy']=='True'}
    assert len(actual)==274 and len({r['run_id'] for r in cohort})==274
    assert not any(r['eligible_verified']=='True' for r in full)
    pred={(r['run_id'],r['candidate']):r for r in scored}
    assert len(pred)==1644
    groups=defaultdict(list)
    splits=defaultdict(set)
    distances=defaultdict(list)
    for r in cohort:
        i=r['run_id']
        a=actual[i]
        assert r['label_status']=='proxy_only' and a['gpu_model']=='H100'
        for k in ['split','task','model_id','num_gpus','max_num_seqs','scan_group_id','fold']:
            assert r[k]==a[k],(i,k)
        t=float(a['steady_duration_s'])
        y=(float(a['steady_zone0_J'])+float(a['steady_zone2_J']))/t
        g=float(a['steady_gpu_J'])/t
        assert math.isclose(y,float(r['P_proxy_W']),abs_tol=1e-9)
        assert math.isclose(g,float(r['P_GPU_W']),abs_tol=1e-9)
        splits[r['model_id']].add((r['split'],r['fold']))
        if r['scan_tier']=='primary':
            groups[r['scan_group_id']].append((g,y))
        for c in CANDIDATES:
            b=pred[i,c]
            assert r['split']==b['split'] and r['model_id']==b['model_id']
            assert float(b['prediction_W'])==float(r[c+'_W'])
            e=float(r[c+'_W'])-y
            assert math.isclose(abs(e)/(y+g),float(b['delta']),abs_tol=1e-11)
            for weighting,key in [('run','run_id'),('model','model_id'),('scan','scan_group_id')]:
                distances[(r['split'],c,weighting)].append((r[key],e,abs(e)/(y+g)))
    assert len(splits)==22 and all(len(x)==1 for x in splits.values())
    def average(records, fn):
        groups=defaultdict(list)
        for key,e,d in records:
            groups[key].append(fn(e,d))
        return mean(mean(v) for v in groups.values())
    metrics=rows('05_evaluation/metrics.csv')
    limits=rows('05_evaluation/error_contribution_thresholds.csv')
    assert len(metrics)==36 and len(limits)==144
    for r in metrics:
        a=distances[r['split'],r['candidate'],r['weighting']]
        vals=[average(a,lambda e,d:abs(e)),average(a,lambda e,d:e),
              math.sqrt(average(a,lambda e,d:e*e)),average(a,lambda e,d:d)]
        for v,k in zip(vals,['mae_W','bias_W','rmse_W','delta_mean']):
            assert math.isclose(v,float(r[k]),abs_tol=1e-9)
    for r in limits:
        a=distances[r['split'],r['candidate'],r['weighting']]
        f=average(a,lambda e,d:int(d<=float(r['threshold'])))
        assert math.isclose(f,float(r['fraction']),abs_tol=1e-10)
    gps=[(mean(x),mean(y)) for x,y in [zip(*v) for v in groups.values()]]
    pairs=[(x-mx,y-my) for (mx,my),v in zip(gps,groups.values()) for x,y in v]
    assert len(groups)==31 and len(pairs)==260
    assoc=rows('03_cpu_gpu_association/within_between_association.csv')
    for level,points in [('within',pairs),('between',gps)]:
        ref,=[v for v in assoc if v['level']==level and v['predictor']=='P_GPU_W'
              and v['dimension']=='overall' and v['split']=='all']
        assert math.isclose(correlation(*zip(*points)),float(ref['pearson']),abs_tol=1e-10)
    print('proxy_only | 694 ledger rows, 274 runs, 1644 predictions, 36 metric rows, 144 thresholds, 31 primary groups verified.')


if __name__=='__main__':
    check()
