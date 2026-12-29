"""Offline, fail-closed acceptance of the revision and the JP-annual-1.0 receipts."""
import argparse,json
from pathlib import Path
from datetime import timedelta
from jp_io import R,K,obj,table,sha,write,dump,date,Decimal
from jp_metrics import PARTS,ledger
from math import isclose
def near(a,b,tol=1e-9):
    assert abs(float(a)-float(b))<=tol,(a,b)
def verify(first,repeat,out):
    assert __debug__
    out.mkdir(parents=True,exist_ok=False)
    compared=[]
    def listing(folder):return sorted(x.relative_to(folder) for x in folder.rglob('*') if x.is_file())
    assert listing(first)==listing(repeat)
    for name in listing(first):
        a,b=first/name,repeat/name
        if name.as_posix()=='commands.json':
            x,y=obj(a),obj(b);x.pop('results');y.pop('results')
            assert x==y and all(sha(R/p)==d for p,d in x['code'].items())
        elif name.as_posix()=='runs.csv':
            trim=lambda p:[{k:v for k,v in row.items() if k!='elapsed_s'} for row in table(p)]
            assert trim(a)==trim(b)
        else:assert sha(a)==sha(b),name
        compared.append(dict(file=name.as_posix(),first=sha(a),repeat=sha(b),byte_match=sha(a)==sha(b)))
    write(out/'repeat.csv',compared)
    runs=table(first/'runs.csv');assert len(runs)==12
    def summary(name):return obj(first/name/'summary.json')
    def get(name,f='inference_trace'):return table(first/name/(f+'.csv'))
    for rec in runs:
        name=rec['name'];man=obj(first/name/'run_manifest.json')
        base=K/'fixtures/mini_2h' if name=='mini_2h' else R/'cases'/name
        assert all(sha(base/k)==v for k,v in man['input_sha256'].items())
        assert all(sha(R/k if k!='check_business.py' else K/'checks'/k)==v for k,v in man['source_sha256'].items())
        assert not obj(first/name/'model_inventory.json')['file_anomalies']
        assert man['model_paths']==(['artifact','frozen'] if name in ('artifact','empty_features') else ['frozen'])
        loads=table(base/'business/inference_load.csv')
        for r,t in zip(loads,get(name),strict=True):
            assert all(t[k]==v for k,v in r.items()),(name,t)
            assert Decimal(t['remaining_fraction'])==1-Decimal(t['rho_exec'])
            if t['planning_method'] in ('low_proxy','zero_proxy','gap_interpolation','high_interpolation'):
                assert not t['original_group_W'] and t['planning_group_W']
                assert t['original_status'] in ('not_called_zero','outside_observed_rho_range','sparse_rho_neighbourhood')
            if t['planning_method']=='zero_proxy':
                assert not t['raw_request_sha256'] and t['original_reason']=='zero_rho_requires_explicit_state'
        if name not in ('weather_gap','missing_key','empty_features','mini_2h'):assert summary(name)['status']=='scenario'
    # Cross-date input validation + inference only. The full comparison is on the translated within-day control.
    assert not (first/'mini_2h/windows_15min.csv').exists()
    cells=[]
    for case,tab in [('mini_2h','inference_trace'),('within_day','windows_15min'),('within_day','hourly')]:
        expected=table(K/'fixtures/mini_2h/expected'/(tab+'.csv'))
        for r,z in zip(expected,get(case,tab),strict=True):
            for k,v in r.items():
                if case=='within_day':
                    if k=='start':v=(date(v)-timedelta(hours=12)).isoformat()
                    if k=='scenario_id':v='within_day'
                d=None
                if k.endswith(('_W','_kW','_kWh','_kWth','_C')) and v:
                    d=abs(float(z[k])-float(v));near(d,0)
                else:assert v==z[k],(case,k,v,z[k])
                cells.append(dict(case=case,table=tab,at=z['start'],field=k,expected=v,actual=z[k],absolute_error=d))
    write(out/'kit_compare.csv',cells)
    load=[r for r in get('mixed') if r['group_id']=='A']
    for i,rho,rem in [(0,'0','1'),(1,'.03','.97'),(3,'.20','.80'),(4,'.23','.77')]:
        near(load[i]['rho_exec'],rho);near(load[i]['remaining_fraction'],rem)
    for g in ('A','D'):
        eq=[x for x in get('equal_execution') if x['group_id']==g]
        assert len({x['rho_online_exec'] for x in eq})==2 and len({x['planning_group_W'] for x in eq})==1
    for i,x in enumerate(get('unloaded','windows_15min')):
        near(x['infer_cpu_kW'],.60 if i<4 else .32)
        near(x['infer_residual_kW'],.52 if i<4 else .28)
        near(x['nonrun_gpu_kW'],.42)
        if i>=4:assert float(x['idle_kW'])>=.17
    assert not any(r['planning_method']=='zero_proxy' for r in get('unloaded'))
    for name in ('empty_features','missing_key'):
        assert summary(name)['center_kWh'] is None and summary(name)['pue'] is None
        assert all((x['planning_method']=='missing')==(x['group_id']=='A') for x in get(name))
        assert all(x['infer_gpu_kW']=='' and float(x['known_group_gpu_kW'])>0 and x['infer_cpu_kW'] for x in get(name,'segments'))
    inv=obj(first/'empty_features/model_inventory.json')
    assert len(inv['artifact_features'][0]['empty_required'])==25
    near(get('artifact')[0]['planning_group_W'],3001.7289515464113,1e-6)
    m=summary('mixed')
    assert m['thermal_segments']==98 and m['window_count']==96 and m['hour_count']==24
    assert [int(x['active_train_host_s']) for x in get('mixed','windows_15min') if int(x['active_train_host_s'])]==[2400,2400]
    near(m['active_train_host_h'],4/3);near(m['active_train_gpu_h'],16/3)
    near(m['train_gpu_kWh'],2.8703955872881814);near(m['train_rp_kWh'],1/3)
    near(summary('borrowed')['center_kWh'],summary('within_day')['center_kWh'])
    assert all(x['borrow_profile']=='R_H100' for x in get('borrowed','training_trace'))
    off=summary('no_job_off');idle=summary('no_job_idle')
    near(idle['it_kWh']-off['it_kWh'],28.8);near(idle['shared_kWh'],m['shared_kWh'])
    for k in ('no_job_off','no_job_idle'):
        assert obj(first/k/'raw_training.json')['status']=='not_called_empty' and not get(k,'training_trace')
    gap=summary('weather_gap')
    assert gap['valid_s']==28800 and gap['missing_s']==57600 and gap['it_kWh']==m['it_kWh']
    assert all(gap[k] is None for k in ('next_state','center_kWh','max_15min_kW','pue','max_hour_kW'))
    assert get('weather_gap','windows_15min')[36]['thermal_status']=='THERMAL_STATE_UNKNOWN'
    s=R/'site_evidence/verify_03'
    stress=obj(s/'thermal_stop.json')
    cut=ledger([dict({k+'_kW':None for k in PARTS},duration_s=900,**stress[n]) for n in ('first','after')])
    for k in ('cooling','center','supply_loss'):
        assert cut[k]['valid_s']==235 and cut[k]['missing_s']==1565 and cut[k]['kWh'] is None
    near(cut['center']['known_kWh'],112.3776715594194)
    checks=obj(s/'checks.json');assert checks['passed'] and checks['count']==33
    no=table(R/'evidence/invalid/rejections.csv');assert len(no)==19 and all(v['status']=='rejected' for v in no)
    old=R/'r1a/results/review';ex=obj(old/'extra.json')
    assert ex['ok'] and ex['exact_data_cells']==199066 and len(ex['changes'])==11
    assert all(v['same_bytes']=='True' for v in table(old/'tables.csv'))
    assert obj(old/'accept.json')['ok'] and obj(old/'chain.json')['ok']
    rho=R/'rho_evidence/check_01';proof=obj(rho/'summary.json')
    assert proof['ok'] and len(proof['repeated'])==30
    assert proof['adapter_sha256']==sha(R/'jp_rho.py') and proof['program_sha256']==sha(R/'rho_checks.py')
    for branch in ('frozen','artifact'):
        receipt=obj(rho/'run_01'/branch/'summary.json')
        assert receipt['published_points']==12 and receipt['windows']==96 and receipt['unsupported']==2
        assert max(receipt['max_abs_delta_kW'].values())<1e-9 and receipt['max_abs_delta_W']<=1e-6
    stats=obj(rho/'run_01/planning/summary.json')
    assert stats['all_exact'] and stats['fields']==336 and stats['endpoint_probes']==30
    for f in ('frozen_points.csv','support_intervals.csv','baseline.json','frozen_run.json'):
        src=K/'verification'/f;actual=R/'evidence/kit_rerun'/f
        if f.endswith('.json'):
            a,b=obj(src),obj(actual)
            if f=='frozen_run.json':a.pop('python');b.pop('python')
            assert a==b
        else:assert sha(src)==sha(actual)
    status=dict(ok=True,R1a=dict(original_tests=28,additional=len(ex['changes']),matched_cells=ex['exact_data_cells']),
                R1b=dict(rho=stats,site=checks['count'],structure=len(no),kit_cells=len(cells),kit_max_abs=max(r['absolute_error'] or 0 for r in cells),
                stress_prefix={k:cut[k] for k in ('center','cooling','supply_loss')},cases=len(runs),files=len(compared),
                byte_equal=sum(x['byte_match'] for x in compared),normalized_only=['runs.csv elapsed_s','commands.json results']),
                formal=False)
    dump(out/'acceptance.json',status);print(json.dumps(status))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--first',type=Path,default=R/'results/batch_A');p.add_argument('--repeat',type=Path,default=R/'results/batch_B')
    p.add_argument('--out',type=Path,required=True);o=p.parse_args();verify(o.first,o.repeat,o.out)
