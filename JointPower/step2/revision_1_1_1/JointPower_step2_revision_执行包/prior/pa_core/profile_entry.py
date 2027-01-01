"""Use pinned unmodified JP2 public resolve_bindings, C and JP132 feature resolution.
Python 3.12: python -B profile_entry.py REPO > profile_entry.json
No prediction. Selected levels must be checked for input availability separately from weights.
"""
import sys, json, tempfile, shutil
from pathlib import Path
from copy import deepcopy
root=Path(sys.argv[1]).resolve()
sys.path.insert(0,str(root))
import JointPower.step2 as jp
from JointPower.step2.src import bridge,hosts
from JointPower.step1.revision_1_3_2.src import gpu
s=root/'Workload/step2/results/C_crossday'
c=root/'JointPower/step2/configs'
raw=json.loads((c/'C.json').read_bytes())
h=json.loads((c/'hosts_C.json').read_bytes())
def brief(obj):
    vals=obj['values']
    take=['x_model_benchmark_weight_precision','x_model_benchmark_total_params_billions','x_model_num_layers','x_p5_precision_bits','x_p5_max_num_seqs_per_gpu','x_hardware_gpu_model','x_hardware_rated_power_w']
    return dict(static=bool(obj['available']),choice=[obj['L'],obj['B']],values={k:vals.get(k) for k in take},levels=[k for k,t in obj['levels'].items() if t['static_ready']],missing=obj['missing'][:5])
def query(key):
    cfg=deepcopy(raw);hw=deepcopy(h)
    p=cfg['profiles']['P0399'];f=p['features']
    if key=='levels_L0_B0':
        cfg['groups']['Mixed'].update(L='L0',B='B0')
    if key=='levels_L4_B5':
        cfg['groups']['Mixed'].update(L='L4',B='B5')
    if key=='override_feature':
        f['x_deployment_max_num_seqs']=64
    if key=='wrong_group_override':
        cfg['groups']['Mixed']['x_deployment_max_num_seqs']=64
    if key=='conflict_derived':
        f['x_p5_max_num_seqs_per_gpu']=31
    if key=='actual_tdp':
        hw.update(gpu_tdp_W=850,limit_W=None)
    if key=='omit_cap':
        del hw['limit_W']
    if key=='unknown_key':
        cfg.update(actions=[{'start':'2027-01-01T00:00:00+08:00'}],limit_W=440,weather_source='user_test')
    if key=='explicit_null_cap':hw['limit_W']=None
    if key.startswith('Qwen'):
        p['features']={k:v for k,v in f.items()if k.startswith(('x_deployment_','x_workload_'))}
        p['context']={'model_profile':dict(model_id='Qwen/Qwen3-14B',config_revision='40c069824f4251a91eefaf281ebe4c544efd3e18',adopt_benchmark=True,basis='Synthetic C-size input resolution probe, not a workload substitution')}
        if key=='Qwen_explicit_precision':p['features'][gpu.PREC]='bfloat16'
        if key=='Qwen_JP132':
            obj=gpu.resolve(dict(p,L='L1',B='B3',reuse={gpu.GPU:'B200',gpu.NG:2}))
            return brief(obj)
    with tempfile.TemporaryDirectory() as dr:
        file=Path(dr)/'check.json'
        file.write_text(json.dumps(cfg),encoding='utf8')
        (file.parent/cfg['hardware']).write_text(json.dumps(hw),encoding='utf8')
        shutil.copyfile(c/cfg['site'],file.parent/cfg['site'])
        q=jp.resolve_bindings(s,file)
        cand=brief(q['Mixed'])
        b,C,P,active=bridge.data(file,s)
        rate=hosts.rates(P)
        cand.update(limit_W=rate['limit_W'],source=rate['limit_source'],group_choices={k:[z['L'],z['B']] for k,z in q.items()},group_per_gpu={k:z['values'].get('x_p5_max_num_seqs_per_gpu')for k,z in q.items()})
        return cand
out={}
for key in ('C_original','levels_L0_B0','levels_L4_B5','override_feature','wrong_group_override','conflict_derived','actual_tdp','omit_cap','explicit_null_cap','unknown_key','Qwen_JP132','Qwen_auto_precision','Qwen_explicit_precision'):
    try:out[key]=query(key)
    except Exception as e:out[key]=dict(error=type(e).__name__,message=str(e)[:540])
print(json.dumps(out,ensure_ascii=False,indent=2))
