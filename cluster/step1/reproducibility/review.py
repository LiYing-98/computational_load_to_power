"""Offline ledger review. No project import, model, internet or external repository."""
from pathlib import Path
from decimal import Decimal as D
import sys,csv,json,hashlib,subprocess,zipfile,tempfile,collections
H=Path(__file__).resolve().parents[1]
R=H/'results'
A=H/'audit'
KIT='453e5e762987a34a37af79832bf75e0d11f75d07c8f1d5cd99414a2e31b1e9b9'
def sha(p):
    with p.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest() if hasattr(hashlib,'file_digest') else hashlib.sha256(stream.read()).hexdigest()
def table(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f,strict=True))
def load(p):return json.loads(p.read_bytes())
def jl(p):return [json.loads(s) for s in p.read_text('utf8').splitlines()]
def close(x,y):assert abs(D(str(x))-D(str(y)))<=D('0.000001'),(x,y)
def inspect():
    if not __debug__:raise RuntimeError('do not use -O')
    files=table(H/'reproducibility/manifest.csv')
    assert len(files)==len({r['path'] for r in files})>80
    for r in files:
        p=(H/r['path']).resolve()
        assert p.is_relative_to(H) and int(r['bytes'])==p.stat().st_size and sha(p)==r['sha256'],p
    archive=H/'reproducibility/cluster_step1_kit.zip'
    assert sha(archive)==KIT
    (H/'.runtime').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=H/'.runtime')as tmp:
        with zipfile.ZipFile(archive)as z:z.extractall(tmp)
        kit=Path(tmp)/'cluster_step1_kit'
        result=subprocess.run([sys.executable,'-I','-B','-S','-X','utf8',str(kit/'tools/verify.py'),'--actual',str(A/'suite_03')],
            capture_output=True,encoding='utf8')
        assert result.returncode==0,result.stderr
        verification=json.loads(result.stdout)
        assert verification['result']=='PASS'
        checks=table(A/'acceptance.csv')
        criteria=table(kit/'templates/acceptance.csv')
        for a,b in zip(checks,criteria,strict=True):
            assert all(a[k]==b[k] for k in ['id','topic','criterion'])
            assert a['actual'] and a['reason'] and all((H/s).is_file() for s in a['evidence_path'].split('|')),a
            assert a['status']==('BLOCKED' if a['id']=='D05' else 'PASS')
        for r in table(kit/'fixtures/sources.csv'):
            assert sha(kit/r['fixture'])==sha(H/'examples/upstream'/Path(r['fixture']).name)==r['sha256']
    points=table(H/'examples/upstream/profile_grid.csv')
    grid={(r['ref_id'],D(r['rho'])):D(r['reference_W'])*D(r['k']) for r in points if r['k']}
    assert len(points)==12 and len(grid)==10
    ss=table(R/'series.csv')
    assert len(ss)==204 and all(q['formal']=='false' and q['it_kWh']=='' for q in ss)
    for row in ss:
        if row['server_kW']:
            close(D(row['server_kW'])*1000,D(row['G_W'])+D(row['B_W']))
            close(D(row['B_W']),D(row['C_W'])+D(row['R_W']))
            close(D(row['server_kWh'])*3600,D(row['server_kW'])*D(row['duration_s']))
    for series in table(R/'summary.csv'):
        group=[r for r in ss+table(R/'contrasts.csv') if r['series']==series['series']]
        valid=[r for r in group if r['server_kW']]
        seconds=sum(D(x['duration_s']) for x in valid)
        energy=sum(D(x['duration_s'])*D(x['server_kW']) for x in valid)/3600
        close(seconds,series['valid_s']);close(energy,series['known_kWh'])
        if len(group)==len(valid):
            close(energy,series['energy_kWh']);close(energy*3600/seconds,series['mean_kW'])
            close(max(D(r['server_kW']) for r in valid),series['peak_kW'])
        else:assert not any(series[k] for k in ('energy_kWh','mean_kW','peak_kW'))
    agg=table(R/'aggregation_check.csv')
    assert len(agg)==7*192
    for row in agg:
        for key in row:
            if key.startswith('diff_') and row[key]:close(row[key],0)
    comparison=table(R/'comparison.csv')
    assert len(comparison)==96
    for row in comparison:
        close(sum(D(row[s+'_delta_W']) for s in 'ABCD'),1000*D(row['day_minus_hold_kW']))
        close(D(row['day_kW'])-D(row['linear_kW']),row['day_minus_linear_kW'])
    assert table(R/'rebound.csv')==[r for r in comparison if D(r['day_minus_hold_kW'])>0]
    bycase=collections.defaultdict(list)
    for r in table(R/'facility_input.csv'):bycase[r['scenario_id']].append(r)
    for r in ss:
        top,*parts=bycase[r['case_id']]
        assert top['spatial_level']=='site' and not top['it_kW']
        for k in ('hosts','cards','packages','server_kW'):
            if r[k]:close(sum(D(p[k])for p in parts),r[k])
            else:assert not all(p[k] for p in parts)
    tested=table(R/'actual_vs_grid.csv')
    assert len(tested)==384 and all(r['same_support']=='true' for r in tested)
    for r in tested:close(r['delta_kW'],0)
    traces=jl(A/'day_node_calls.jsonl')
    assert len(traces)==144
    mapping={r['request_sha256']:r for r in traces}
    calls=table(R/'actual_gpu_calls.csv')
    assert len(calls)==4992 and len(mapping)==144
    for c in calls:
        d=mapping[c['request_sha256']];q=d['request'];z=d['response']
        assert q['anchor']['method']==c['mode'] and q['scope']=='active'
        assert not z['formal'] and z['B_W'] is None and z.get('unmapped_group_W') is None
        assert z['G_group_W'] is not None and z['prediction_key']==c['prediction_key'] and not z['uses_measured_reference']
        assert all(q[k]==z[k] for k in ('host_id','deployment_id','active_gpu_ids','installed_ids','scope','boundary'))
        assert z['gpu_count']==len(z['active_gpu_ids']) and z['gpu_model']==c['gpu_model']
        assert list(map(int,q['active_gpu_ids']))==json.loads(c['ids'])
        close(z['G_group_W'],c['G_group_W']);close(c['G_group_W'],grid[c['ref_id'],D(c['rho'])])
    bw={r['window_id']:r for r in table(H/'examples/upstream/bw_windows.csv')}
    loo=table(R/'non_gpu_loo.csv')
    assert len(bw)==10 and len(loo)==30
    for r in loo:
        ident=r['holdout'];q=bw[ident]
        keys={k for k in bw if k!=ident and (r['method']=='all_B' or bw[k]['deployment_id']==q['deployment_id'])}
        assert keys==set(r['train_keys'].split())
        def non_gpu(k):return D(bw[k]['N_W'])-D(bw[k]['G_W'])
        estimate=sum(non_gpu(i) for i in keys)/len(keys)
        close(r['pred_B_W'],estimate);close(r['eB_W'],estimate-non_gpu(ident))
    errors=collections.defaultdict(list)
    for r in table(R/'sensitivity_windows.csv'):
        key=(r['design'],r['factor'],r['direction'])
        close(D(r['stressed_server_kW'])-D(r['server_kW']),r['delta_kW'])
        close(D(r['delta_kW'])*D(r['duration_s'])/3600,r['delta_kWh'])
        if r['design']=='one':close(D(r['component_kW'])*D(r['direction'])/10,r['delta_kW'])
        errors[key].append(D(r['delta_kWh']))
    for r in table(R/'sensitivity.csv'):
        pts=errors[r['design'],r['factor'],r['direction']]
        assert len(pts)==96
        close(sum(pts),r['delta_kWh'])
    assert len(errors)==27
    assert load(A/'upstream_before.json')==load(A/'upstream_after.json')
    assert load(A/'freeze_before.json')==load(A/'freeze_after.json')
    assert all(not r['changes'] and not r['mismatches'] for r in [load(A/'freeze_after.json')])
    assert load(A/'history.json')['independent_cluster']['eligible_windows']==0
    assert all(c['agree']=='true' for c in table(A/'three.csv')) and len(table(A/'three.csv'))==63
    assert load(A/'random.json')['first_counterexample'] is None
    assert all(c['equal'] for c in load(A/'rebuild.json')['comparison'])
    print(json.dumps(dict(status='PASS',checked_files=len(files),cases=verification['cases'],windows=len(ss),
         actual_windows=len(tested),node_requests=len(traces),stress=len(errors),formal=False,field_accuracy='BLOCKED'),ensure_ascii=False))
if __name__=='__main__':inspect()
