"""Exact replay validation, augmented with keyed numerical comparison for every core table."""
from pathlib import Path
import sys,os,json,math,csv,itertools,gzip,hashlib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from common import *
# Primary key and numerical fields for explicit comparisons. All files are byte-compared in addition.
PROBE={
    'audit/groups.csv':('run_id','node_count'),
    'audit/folds.csv':('scheme run_id','n_history shared_hosts shared_fraction'),
    'audit/splits.csv':('scheme target_run history_run','allowed hosts_shared'),
    'audit/raw_match.csv':('run_id host_id channel','rows invalid_unused_columns'),
    'audit/external/x09.csv':('key','cpu_mean_W cpu_joint_s first900_W'),
    'results/jobs.csv':('run_id','cpu_proxy_mean_W valid_s group_kWh'),
    'results/hosts.csv':('run_id host_id position','measured_W valid_s'),
    'results/windows.csv':('run_id scale_s start_s','cpu_W gpu4_W valid_s'),
    'results/meter/host_windows.csv':('run_id host_id scale_s start_s','cpu_W gpu4_W valid_s'),
    'results/meter/stages.csv':('run_id split_s position','cpu_W valid_s'),
    'results/shape/job.csv':('run_id','full_W body300_W q_abs_dev_W largest_step3_W max_second_W'),
    'results/shape/cycles_second.csv':('run_id offset_s','high_W low_W q_max_abs_W'),
    'results/shape/cycles_quarter.csv':('run_id offset_s start_s','change_W change_group_kWh'),
    'results/shape/phase_jobs.csv':('run_id','q_abs_change_W high_fraction'),
    'results/factors/comparisons.csv':('comparison','mean_diff_W median_level_diff_W'),
    'results/locked.csv':('scheme run_id method','boundary_s head_W run_W'),
    'registry/parameters.csv':('params_id parameter','value jobs hosts'),
    'results/predictions.csv':('scheme run_id method scale_s start_s','predicted_W observed_W valid_s group_net_kWh'),
    'results/job_scores.csv':('scheme period run_id method','MAE_W bias_W host_MAE_W group_net_kWh group_abs_kWh'),
    'results/scores.csv':('scheme comparison support_set period method','MAE_W bias_W paired_jobs coverage'),
    'results/gains.csv':('scheme comparison support_set period axis level','gain_W paired_jobs'),
    'results/pairs.csv':('scheme comparison support_set period run_id','gain_W valid_s'),
    'results/coverage.csv':('scheme method period','native fallback no_support service'),
    'plans/windows.csv':('plan_id grid_index','power_kW known_kWh unknown_node_h total_kWh'),
    'plans/balance.csv':('plan_id node_or_pool start','power_kW known_kWh unknown_node_h total_kWh'),
    'audit/independent/checks.csv':('test tolerance','comparisons max_abs_diff')
}
def key_check(path):
    schema,cols=PROBE[path]
    def reduce(root):
        d={}
        for x in read(root/path):
            k=tuple(x[a] for a in schema.split())
            if k in d:raise ValueError((path,k))
            d[k]=tuple(float(x[f]) if x[f] else None for f in cols.split())
        return d
    a=reduce(S);b=reduce(O)
    assert a.keys()==b.keys(),path
    err=0.;valid=0;blank=0
    for k,row in a.items():
        for x,y in zip(row,b[k]):
            assert (x is None)==(y is None)
            if x is None:blank+=1;continue
            assert math.isfinite(y) and math.isfinite(x)
            err=max(err,abs(x-y));valid+=1
    return dict(path=path,primary_key=schema,numeric_fields=cols,rows=len(a),numeric_values=valid,blank_pairs=blank,max_abs_delta=err,status='PASS' if err==0 else 'FAIL')
def main():
    assert O!=S
    different=[];L=[];checks=[]
    for n in sorted(O.rglob('*')):
        file=n.relative_to(O).as_posix()
        if not n.is_file() or file.startswith(('.runtime/','reproducibility/commands','reproducibility/replay')):continue
        ref=S/file
        if not ref.exists():raise RuntimeError('not a formal file: '+file)
        left=digest(ref);right=digest(n);ok=left==right
        how='bytes'
        if file in ('audit/forecast_lock.json','audit/end.json','audit/begin.json'):
            a,b=load(ref),load(n)
            for q in [a,b]:q.pop('time')
            # The live whole-repository receipt is run-specific. Its own begin/end must agree.
            if file!='audit/forecast_lock.json':
                for q in (a,b):
                    for k in ('head','branch','outside_step5_counts','outside_sha256'):q.pop(k)
                how='execution receipt fields excluding live git fingerprint and time'
            else:how='same payload, except generation time'
            ok=a==b
        if file in PROBE:checks.append(key_check(file))
        if not ok:different.append(file)
        L.append(dict(path=file,original=left,replayed=right,bytes=n.stat().st_size,comparison=how,status='PASS' if ok else 'FAIL'))
    assert {r['path'] for r in checks}==set(PROBE)
    for p in ['results/predictions_min.csv.gz','results/host_errors.csv.gz','results/meter/seconds.csv.gz','tests/actual.json','tests/interface_log.json','figures/index.csv']:
        assert (O/p).is_file()
    put('reproducibility/replay_files.csv',L);put('reproducibility/replay_numbers.csv',checks)
    result=dict(outputs=len(L),direct_bytes=sum(x['original']==x['replayed'] for x in L),keyed_tables=len(checks),keyed_rows=sum(r['rows'] for r in checks),
      observed_values=sum(r['numeric_values'] for r in checks),matching_nulls=sum(r['blank_pairs'] for r in checks),max_abs_difference=max(r['max_abs_delta'] for r in checks),
      mismatches=different,ok=not different and all(x['status']=='PASS' for x in checks))
    save('reproducibility/replay.json',result)
    print(result)
    assert result['ok']
if __name__=='__main__':main()
