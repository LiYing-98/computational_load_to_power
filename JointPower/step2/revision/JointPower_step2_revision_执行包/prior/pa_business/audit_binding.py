"""Read-only tests at 0b2cb4ff163979c298953dc20aeaaf4a1bf87b3c. Run in the trusted project
environment using Python 3.12 and scikit-learn 1.7.2 with pandas, pyarrow and the B3 artifact.
python -B audit_binding.py /path/to/checkout
Uses real bridge, original Step1 feature resolution and B3, but not the private L weights.
The optional --results selects another copy of the same archived results. No originals are changed.
"""
import argparse, ast, csv, gzip, hashlib, json, sys, tempfile, shutil, subprocess
from pathlib import Path
from copy import deepcopy
import pandas as pd
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('repo',type=Path)
p.add_argument('--results',type=Path)
a=p.parse_args()
if not __debug__:raise RuntimeError('do not run with -O')
root=a.repo.resolve();jp=root/'JointPower/step2';results=a.results.resolve() if a.results else jp/'results'
sys.path.insert(0,str(root))
from JointPower.step2.src import bridge, profiles as pr, hosts, trace
from JointPower.step1.revision_1_3_2.src import schema,gpu
assert Path(bridge.__file__).resolve()==jp/'src/bridge.py'
def catch(call):
    try:return {'accepted':True,'value':call()}
    except Exception as exc:return {'accepted':False,'exception':type(exc).__name__,'message':str(exc)}
b,C,P,cfg=bridge.data("C")
path=bridge.opt("C")[0]
x=bridge.section(b,C,P,0,1)
result={'scope':'actual binding, CLI, static resolution, B3; hours is isolated expression; no L prediction or annual simulation','archived_static_levels':{}}
for code in 'ABCD':
    receipt=json.load(gzip.open(results/code/'base/selection.json.gz'))
    result['archived_static_levels'][code]={group:dict(active=[r['L'],r['B']],levels=[k for k,val in r['levels'].items() if val['static_ready']],pairs=len(r['available_pairs']))for group,r in receipt.items()}
# 1. Check source-to-config projection, then mutate a primary input in a design.
data=pd.read_parquet(root/cfg['source']).set_index('paper_row_id',verify_integrity=True)
checks=[]
for code in 'ABCD':
    config=bridge.opt(code)[1]
    for key,r in config['profiles'].items():
        col=r['features']
        assert all(data.at[key,k]==v for k,v in col.items())
        checks.append(dict(code=code,profile=key,count=len(col),match=True))
result['source_originals']=checks
key='P0399'; param='x_deployment_max_num_seqs'
q=deepcopy(cfg); q['profiles'][key]['features'][param]=64
c1,p1=bridge.view(b,path,q)
r=next(row for row in pr.ledger(b,c1,p1,q) if row['field']==param)
result['profile_change']=dict(source_file_value=int(data.at[key,param]),original_cfg=cfg['profiles'][key]['features'][param],changed_cfg=64,
  same_quoted_source_sha256=cfg['sha256']==q['sha256'],same_version=cfg['version']==q['version'],deployment_signature_changed=c1['deployments']['Mixed']['version']!=C['deployments']['Mixed']['version'],binding_ledger=r,
  groups_changed={g:d['features'][param]for g,d in c1['deployments'].items()})
# 2. Group-level model selectors work, but profile level entries can be silently overwritten.
q=deepcopy(cfg);q['groups']['Live'].update(L='L0',B='B0')
c2,_=bridge.view(b,path,q)
result['group_explicit']={g:[d['L'],d['B']]for g,d in c2['deployments'].items()}
q=deepcopy(cfg);q['profiles'][key].update(L='L0',B='B0')
c2,_=bridge.view(b,path,q)
result['profile_extra_selectors']={'profile_input':['L0','B0'],'bound':{g:[d['L'],d['B']]for g,d in c2['deployments'].items()}}
q=deepcopy(cfg);q['groups']['Mixed']['deployment_id']='not-present'
result['binding_conflict_control']=catch(lambda:bridge.view(b,path,q)[0]['deployments']['Mixed']['L'])
# 3. Non-schema user-looking top-level keys. They belong to none of the JP2 inputs.
q=deepcopy(cfg)
q.update(emit_host_power=True,actions=[dict(start=b.start,end=b.iso(3600),example=True)],weather='weather_custom.csv',hours=1,stress=dict(low=.75),limit_W=500)
c3,p3=bridge.view(b,path,q)
x3=bridge.section(b,c3,p3,0,1)
result['unknown_top_keys']={'keys':sorted(set(q)-set(cfg)),'binding_unchanged':C==c3 and P==p3,'section_unchanged':x3==x,
'bound_emit_host_power':c3['emit_host_power'],'bound_actions':x3['actions'],'bound_limit':p3['limit_W']}
result['unknown_top_keys']['single_key_section_equal']={}
for f in sorted(set(q)-set(cfg)):
    ec,ep=bridge.view(b,path,dict(cfg,**{f:q[f]}))
    result['unknown_top_keys']['single_key_section_equal'][f]=bridge.section(b,ec,ep,0,1)==x
assert all(result['unknown_top_keys']['single_key_section_equal'].values())
# 4. Source field change through static feature resolver and actual B3 prediction.
def ratio_call(source,name):
    selection=bridge.resolve_bindings(source,name)
    x=gpu._validate(selection['Live']['values'],'B3')
    y=gpu.raw.predict('B3',0.5,x)
    return dict(source_value=x[param],L=selection['Live']['L'],B=selection['Live']['B'],k_at_50pct=y['k'])
result['profile_change']['b3_original']=ratio_call(b.source,'C')
with tempfile.TemporaryDirectory() as tmp:
    d=Path(tmp)
    # Reference to the same original site and hardware; input file is a temporary copy.
    q=deepcopy(cfg)
    q['profiles'][key]['features'][param]=64
    for name in ['site','hardware']:q[name]=str((path.parent/q[name]).resolve())
    bridge.save(d/'case.json',q)
    result['profile_change']['b3_modified']=ratio_call(b.source,d/'case.json')
    # 5. Use a synthetic copy of the C tables, updating its index locally. Study semantics
    # of external identifiers, not delivery version validation or replacement of originals.
    source=d/'business_copy';source.mkdir()
    for f in ('business_index.csv','binding.json','inventory.csv'):shutil.copy(b.source/f,source/f)
    shutil.copytree(b.source/'business',source/'business')
    def changed(filename,s,t):
        p=source/filename
        old=p.read_bytes()
        new=old.replace(s.encode(),t.encode())
        assert new!=old
        p.write_bytes(new)
        if filename.startswith('business/'):
            index=source/'business_index.csv'
            with index.open(encoding='utf-8-sig') as f:rows=list(csv.DictReader(f))
            for row in rows:
                if row['file']==p.name:row.update(bytes=len(new),sha256=hashlib.sha256(new).hexdigest())
            bridge.write(index,rows)
    changes=[('power_key','business/card_states.csv','pending_inactive','explicit_other_inactive'),
             ('model_path','business/inference_groups.csv','artifact','unsupported_path')]
    for field,filename,old,new in changes:
        changed(filename,old,new)
        if field=='model_path':
            result['single_side_model_path']=catch(lambda:bridge.inspect_inputs(source)['seconds'])
            changed('binding.json',old,new)
        bm,cm,pm,_=bridge.data('C',source)
        result[field]={'from':old,'to':new,'input_digest_changed':bm.fingerprint!=b.fingerprint,
        'same_bound_devices':cm==C and pm==P,'same_host_counters':list(bm.events())==list(b.events()),
        'same_inference_ratios':bm.loads==b.loads,'same_host_rates':hosts.rates(pm)==hosts.rates(P),
        'inactive_W':hosts.rates(pm)['inactive'],'B3':ratio_call(source,'C')}
        changed(filename,new,old)
        if field=='model_path':changed('binding.json',new,old)
# 6. API and CLI differ at the zero query duration. Real sealed results; no annual rerun.
base=results/'C/base'
result['query_api_0']=catch(lambda:trace.query_window(b.source,'C',base,b.start,0)['end'])
cli=subprocess.run([sys.executable,'-B',str(jp/'run.py'),'query','--config','C','--source',str(b.source),'--out',str(base),'--start',b.start,'--seconds','0'],check=True,capture_output=True)
qr=json.loads(cli.stdout)
result['query_cli_0']=dict(start=qr['start'],end=qr['end'],duration_s=sum(x['overlap_s']for x in qr['segments']))
# A query with an unconsumed option still returns the output indicated by --out.
cli2=subprocess.run([sys.executable,'-B',str(jp/'run.py'),'query','--config','C','--source',str(b.source),'--out',str(base),'--start',b.start,'--seconds','1','--run','high'],check=True,capture_output=True)
result['query_extra_run']={'requested':'high','receipt':json.loads(cli2.stdout)['run']}
# Execute the two exact original statements only, before invoking yearly models.
engine=jp/'src/engine.py'
def selection(hours):
    e=ast.parse(engine.read_bytes()); fn=next(n for n in e.body if isinstance(n,ast.FunctionDef) and n.name=='simulate_annual')
    selected=[n for n in fn.body if 57<=n.lineno<=58]
    scope=dict(b=b,hours=hours,need=schema.need)
    exec(compile(ast.Module(selected,type_ignores=[]),str(engine),'exec'),scope)
    return scope['end']
result['spans']={str(v):catch(lambda:selection(v))for v in (None,0,1,-1,True,1.0)}
assert result['unknown_top_keys']['section_unchanged'] and result['query_extra_run']['receipt']=='base'
assert not result['binding_conflict_control']['accepted']
assert result['profile_change']['b3_original']['k_at_50pct']!=result['profile_change']['b3_modified']['k_at_50pct']
assert result['query_cli_0']['duration_s']==900 and not result['query_api_0']['accepted']
assert result['spans']['0']['value']==b.seconds
print(json.dumps(result,indent=2,ensure_ascii=False))
