"""Read-only parameter probes on the pinned JointPower source.
Run with Python 3.12: python -B host_controls.py /path/to/repository
Uses unchanged C inventory and the first 900 s, recorded pre-cap inference and weather,
real annual configuration parsing, training, per-slot metering, dispatch and facility code.
Loads selected pure functions via AST to avoid unavailable L model binaries. It does not
rerun any L/B weights. The isolated stress controls use an in-memory dictionary only.
"""
import sys,csv,json,ast,math,time,gzip,tempfile,hashlib
from collections import Counter
from copy import deepcopy
from pathlib import Path
root=Path(sys.argv[1]).resolve()
if not __debug__: raise RuntimeError('assertions required')
sys.path.insert(0,str(root))
from JointPower.step1.revision_1_3_2.src import train,schema
from JointPower.step2.src import business,hosts,plant
folder=root/'JointPower/step2'
src=folder/'src'
old=root/'JointPower/step1/revision_1_3_2/src'
def take(path,names):
    tree=ast.parse(path.read_bytes())
    tree.body=[n for n in tree.body if isinstance(n,ast.FunctionDef)and n.name in names]
    assert len(tree.body)==len(names)
    exec(compile(tree,str(path),'exec'),globals())
def read_rows(p):
    with gzip.open(folder/'results/C/base'/p,'rt',encoding='utf-8-sig',newline='')as fp:
        yield from csv.DictReader(fp)
take(src/'engine.py',['dispatch'])
take(src/'profiles.py',['train_profile'])
take(src/'bridge.py',['dump'])
take(old/'gpu.py',['_positive','meter_cards','_physical'])
POLICY=next(ast.literal_eval(t.value) for t in ast.parse((old/'gpu.py').read_bytes()).body if isinstance(t,ast.Assign)and getattr(t.targets[0],'id',None)=='POLICY')
clock=time.perf_counter
need=schema.need
sig=schema.digest
tree=ast.parse((src/'windows.py').read_bytes())
tree.body=[n for n in tree.body if isinstance(n,ast.Assign) and n.targets[0].id in {'COMP','EXTRA'}]
exec(compile(tree,'window-keys','exec'))
b=business.load(root/'Workload/step2/results/C_crossday')
p0=hosts.read('C')
site=plant.site('C')
y=next(read_rows('weather.csv.gz'))
wx=[dict(T_out_C=float(y['T_out_C']),solar_W_m2=float(y['solar_W_m2']),source=y['source'])]
s0=next(read_rows('segments.csv.gz'))
receipts=[r for r in read_rows('inference.csv.gz')if r['start']==b.start]
active,counts=b.state(0)
assert len(receipts)==3 and active=={'C1'} and int(s0['duration_s'])==900
def modify(changes):
    p=deepcopy(p0)
    for key,v in changes.items():
        a=p
        *path,k=key.split('.')
        for node in path:a=a[node]
        if v=='DROP':del a[k]
        else:a[k]=v
    return p
def event(p):
    with tempfile.TemporaryDirectory() as d:
        file=Path(d)/'hosts-probe.json'
        file.write_text(json.dumps(p),encoding='utf8')
        p=hosts.read(file)
    bound=hosts.bind(p,b.hosts)
    rates=hosts.rates(p)
    tab=hosts.table(p,[5],b)
    train_profile(tab,1,64)
    acc=[0.]*4
    for r in receipts:
        g=r['group']
        for slots in b.instances[g].values():
            pairs=[schema.limit(bound['hosts'][h],slot)for h,slot in slots]
            z=_physical(dict(precap_W=float(r['precap_W'])),slots,pairs)
            for k,v in enumerate([z['used_W'],z['precap_W'],z['capped_cards'],float(r['model_W'])]):acc[k]+=v
    th=plant.initial(site,b.start)
    out,_,_=dispatch(b,dict(site=site),rates,wx,tab,[acc],active,0,900,counts,plant.point,th)
    keys=['server','center','infer_gpu','train_gpu','train_cpu','train_residual','infer_cpu','infer_residual','whole','bare']
    return dict(segment_kW={k:out[k+'_kW'] for k in keys},policy={k:tab[5][k]for k in ['precap_W','used_W','Cp_W','limit_W','limit_source','gpu_ratio','cpu_ratio']})
cases=[
('baseline',{}),('null_cap',{'limit_W':None}),('missing_cap_key',{'limit_W':'DROP'}),
('cap_650',{'limit_W':650}),('gpu_keep',{'training.gpu_policy':'keep'}),
('gpu_tdp_900',{'gpu_tdp_W':900}),('cpu_ratio_2x300',{'cpu_tdps_W':[300,300]}),
('cpu_keep_2x300',{'cpu_tdps_W':[300,300],'training.cpu_policy':'keep'}),
('gpu_source_800',{'training.source_gpu_tdp_W':800}),
('cpu_source_2x400',{'training.source_cpu_tdps_W':[400,400]}),
('source_missing_but_keep',{'training.gpu_policy':'keep','training.source_gpu_tdp_W':'DROP'}),
('cpu_name_only',{'cpu_model':'DIFFERENT_CPU'}),('cpu_target_socket_conflict',{'cpu_tdps_W':[360]}),
('cpu_one_source_socket',{'training.source_cpu_tdps_W':[360]}),
('C_W_plus_50',{'inference.C_W':250}),('R_W_plus_100',{'inference.R_W':250}),
('standby_plus_10',{'states_W.standby':180}),('inactive_plus_10',{'states_W.inactive':70}),
('bare_plus_10',{'states_W.bare':70}),('idle_plus_10',{'states_W.idle':310}),('off_plus_10',{'states_W.off':10}),
('unsupported_vector',{'limit_W':[500,500,700,700]}),('unsupported_training_direct',{'training.gpu_policy':'direct'}),('unsupported_trained_template',{'training.template':'LoRA'}),
('unsupported_Rp_mode',{'residual.donor':'manual'}),('misplaced_Rp_W',{'Rp_W':250}),('typo_cap',{'limits_W':650}),('typo_state',{'states_W.stand_by':180}),
('wrong_scenario_label',{'scenario':'A'}),('missing_limit_note',{'limit_basis':''})]
output={}
for name,changes in cases:
    try:
        r=event(modify(changes))
        if name=='baseline':
            for k,v in r['segment_kW'].items():assert math.isclose(v,float(s0[k+'_kW']),rel_tol=1e-12)
        baseline=output.get('baseline',r)
        r.update(status='accepted',delta_server_W=1000*(r['segment_kW']['server']-baseline['segment_kW']['server']))
    except ValueError as e:r=dict(status='rejected',why=str(e))
    output[name]=dict(changes=changes,**r)
for name,w in [('cap_650',-1300),('C_W_plus_50',100),('R_W_plus_100',400),('standby_plus_10',10),('inactive_plus_10',30),('cpu_keep_2x300',0),('idle_plus_10',0),('off_plus_10',0),('bare_plus_10',0)]:
    assert math.isclose(output[name]['delta_server_W'],w,abs_tol=1e-7)
assert output['null_cap']['policy']['limit_W']==1000
# Execute the original annual branch that reads the global stress design and applies it to the frozen training table.
body=next(t for t in ast.parse((src/'engine.py').read_bytes()).body if isinstance(t,ast.FunctionDef)and t.name=='simulate_annual').body
setup=ast.Module(body=[t for t in body if 60<=t.lineno<=63],type_ignores=[])
assert len(setup.body)==4
stress0=schema.read(folder/'configs/stress.json')
def stress_test(run,changes):
    def read(path):
        assert path==folder/'configs/stress.json'
        return {**stress0,**changes}
    ns=dict(read=read,N=folder,run=run,need=need)
    try:
        exec(compile(setup,'engine.py:60-63','exec'),ns)
        table=hosts.table(hosts.read('A'),[64,128])
        train_profile(table,ns['factor'],ns['stress']['only_above'])
        return dict(status='accepted',run=run,changes=changes,factor=ns['factor'],single_gpu_W={n:t['scenario_W'] for n,t in table.items()})
    except ValueError as e:return dict(status='rejected',run=run,changes=changes,why=str(e))
stress=[stress_test(*t) for t in [('base',{}),('low',{}),('high',{}),('base',{'base':.9}),('restart',{'base':.9}),('base',{'only_above':128}),('high',{'method':'disabled'})]]
assert stress[0]['single_gpu_W'][128]!=stress[3]['single_gpu_W'][128] and stress[0]['single_gpu_W'][64]==stress[3]['single_gpu_W'][64]
print(json.dumps(dict(commit='0b2cb4ff163979c298953dc20aeaaf4a1bf87b3c',scope=__doc__,counts=counts,events=output,stress=stress),indent=2,ensure_ascii=False))
