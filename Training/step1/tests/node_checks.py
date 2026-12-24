"""Independent no-cache cross-check for exported Training_step1/node tables."""
from pathlib import Path
from collections import defaultdict,Counter
import csv, math, statistics, argparse

def verify(parent):
    def table(name):
        with (parent/'node'/(name+'.csv')).open(encoding='utf-8-sig',newline='') as f:
            return list(csv.DictReader(f))
    def near(x,y,tol=1e-6):
        assert abs(float(x)-float(y))<=tol,(x,y)
    runs=table('runs')
    jobs={x['run_id']:x for x in runs}
    assert len(jobs)==len(runs)==152
    assert Counter(r['source_id'] for r in runs)=={'S04':148,'S03':4}
    for x in table('coverage'):
        assert int(x['candidates_n'])==sum(int(x[k]) for k in ('included_n','excluded_n','pending_n'))
    maps=table('links'); assert len(maps)==156 and len({x['curve_key'] for x in maps})==99
    assert len({x['run_id'] for x in maps})==8
    assert len({r['git_blob'] for r in table('objects')})==1973
    assert all(x['same_start_stop']=='True' for x in table('aliases'))
    windows={x['window_id']:x for x in table('windows')}
    for r in windows.values():
        assert r['run_id'] in jobs
        near(float(r['valid_s'])/(float(r['t1_s'])-float(r['t0_s'])),r['coverage'])
        near(float(r['valid_s'])*float(r['mean_W'])/3600000,r['energy_kWh'])
    for t in table('temporal'):
        w=windows[t['window_ref']]
        if t['status']=='computed':
            assert float(t['peak_resolution_s'])+1e-6>=float(w['sample_interval_s'])
            near(float(t['mean_W'])*float(t['valid_s'])/3600000,t['energy_kWh'])
    groups=defaultdict(set); agg=defaultdict(list)
    for r in table('smc_nodes'):
        ident=(r['run_id'],r['branch'])
        prev=r['blob'] in groups[ident]
        assert prev==bool(r['same_as'])
        groups[ident].add(r['blob'])
        if not prev and float(r['coverage'])>=.95:
            agg[ident].append(float(r['mean_W']))
    repeated=defaultdict(list)
    for r in table('smc'):
        ident=(r['run_id'],r['branch'])
        assert len(groups[ident])==int(r['unique_n'])
        assert len(agg[ident])==int(r['valid_nodes_n'])
        if agg[ident]:
            near(statistics.mean(agg[ident]),r['node_mean_W'])
            repeated[(r['config_id'],r['branch'])].append(float(r['node_mean_W']))
    for r in table('power_stats'):
        if r['stat_id'].endswith('-job'):
            arr=repeated[(r['group_key'],r['target'])]
            assert len(arr)==int(r['runs_n'])
            near(statistics.mean(arr),r['mean_W'])
            near(statistics.median(arr),r['p50_W'])
    assert all(r['run_id'] in jobs for r in maps)
    for x in table('kilt'):
        near(x['paper_kWh'],x['diagnostic_tot_right_kWh'],.005001)
        near(x['ratio_raw_to_right_Wh'],60 if 'unet' in x['runtype'] else 1)
    cool=table('cooling')
    for r in cool:near(r['B_reported_W'],float(r['N_W'])-float(r['G_W']))
    deltas=[int(float(a['B_reported_W']))-int(float(l['B_reported_W'])) for a,l in zip(cool[1::2],cool[::2])]
    assert statistics.mean(deltas)==832 and min(deltas)==-30
    for r in table('contrasts'):
        for n,unit in [('p','W'),('t','s'),('e','kWh')]:
            near(r['delta_'+unit],float(r[n+'1_'+unit])-float(r[n+'0_'+unit]))
    for r in table('phase_nodes'):
        if r['mean_W']:near(float(r['mean_W'])*float(r['valid_s'])/3600000,r['partial_kWh'])
        if int(r['accepted']):assert int(r['resolved']) and float(r['coverage'])>=.95
    print('PASS | node | 152 run keys | paired channels and unique curves | 156 links | intervals, weighted means, energy, paper differences')
if __name__=='__main__':
    if not __debug__: raise RuntimeError('asserts disabled')
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=Path(__file__).resolve().parents[1])
    verify(p.parse_args().out)
