"""Probe non-template inputs using a full Step1 fixture. No training, business changes or alternate physics."""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0,str(_Path(__file__).resolve().parents[1]/'tests'))
import stable111
import json,sys,copy,hashlib
from pathlib import Path
from copy import deepcopy
N=Path(__file__).resolve().parents[1]; R=N.parents[2];sys.path.insert(0,str(R))
from JointPower.step2.revision_1_1_1.src import hosts as h
from JointPower.step1.revision_1_3_2.src import features as f, catalog as cat
def read(p):return json.loads(p.read_bytes())
def need(ok,msg):
    if not ok:raise ValueError(msg)
src=R/'JointPower/step1/revision_1_3_2/configs/L4_B5.json'
d=read(src)['config']['deployments']['G']
profile={k:d[k] for k in ('features','context','gpu_profile_id','cards')}
cfg=read(N/'configs/B.json'); choice=dict(cfg['groups']['G01'],L='L4',B='B5')
hardware=h.read('B')
obs=[]
def resolve(p):
    z=h.deployment(dict(cfg,profiles={choice['profile']:p}),choice,'G01',hardware,p['cards'])
    return f.resolve_source(dict(z,L='L4',B='B5',reuse={h.gpu.GPU:hardware['gpu_model'],h.gpu.NG:p['cards']}))
def proof(tag,actual,expected,inv=False,**extra):
    need(actual==expected,f'{tag} expected {expected}, received {actual}')
    obs.append(dict(id='feature.'+tag,criterion='R1.03',status='PASS',expected=expected,actual=actual,negative=inv,
                command='python -B -X utf8 tests/biz_features.py',**extra))
def reject(tag,p,reason):
    try:resolve(p)
    except ValueError as e:
        need(reason in str(e),f'{tag}: expected {reason}, got {e}')
        proof(tag,'reject '+reason,'reject '+reason,True,error=str(e))
        return
    raise ValueError('incorrectly accepted '+tag)
def main():
    a=resolve(profile)
    need(a['available'] and len(a['values'])==63,'full fixture')
    data={}
    for i,key in cat.F.items():
        data[key]=dict(id=i,name=f.NAMES[i],unit=cat.DICT[key]['canonical_unit'],kind=cat.DICT[key]['kind'],formula=cat.DICT[key]['formula'],
           deps=a['ledger'][key]['dependencies'],source=a['ledger'][key]['source'],actual=a['values'][key],
           consumers=[x for x,cols in cat.COLS.items() if key in cols])
        if key in cfg['profiles']['P0010']['features']:continue
        p=deepcopy(profile); v=a['values'][key]
        if v is None:raise ValueError('missing signed fixture '+key)
        p['features'][key]=v
        z=resolve(p)
        proof(f'F{i}.explicit',z['values'][key],v,candidates=z['ledger'][key]['candidates'],field=key)
        q=deepcopy(p);q['features'][key]='A100' if i==1 else (int(1-v) if i in f.FLAGS else v+max(1,int(v*.1)))
        try:resolve(q)
        except ValueError as e:
            need((key in str(e) or f'F{i}' in str(e) or 'conflict' in str(e)) and
                 ('conflict' in str(e) or 'range' in str(e) or 'fraction' in str(e) or 'nonnegative' in str(e)),f'wrong reason F{i} {e}')
            proof(f'F{i}.conflict','rejected','rejected',True,error=str(e),injected=q['features'][key])
        else:raise ValueError('inconsistent supplied derivative accepted '+key)
    # Four-way context probes. Control and omission may be the same default, with explicit controls shown.
    plain=deepcopy(profile)
    plain['context']={}
    for i in range(47,54):del plain['features'][cat.F[i]]
    plain['features'].update({cat.F[i]:a['values'][cat.F[i]] for i in cat.STRUCT})
    def witness(v,name):
        a=v['auxiliary']
        data=dict(source=a['source_context'].get(name),available=v['available'],kv_bytes=a.get('kv_bytes'),mean=v['values'].get(cat.F[47]),
                  mlp=v['values'].get(cat.F[59]),query=v['values'].get(cat.F[60]),kv_source=a.get('kv_source'))
        if 'length_stats' in a:data['requests']=a['length_stats']['planned_request_count']
        if 'length_summary' in a:data['withheld']=len(a['length_summary']['withheld'])
        if 'static_deployment' in a:data['static_deployment']=a['static_deployment']
        return data
    def four(name,p,vs,invalid,token,valid_check=None):
        z=[]
        for mode,val in zip(('baseline','change','omitted','invalid'),[*vs,None,invalid]):
            q=deepcopy(p);x=q['context']
            parent=name.split('.')[0]
            if parent!=name:x=x.setdefault(parent,{})
            k=name.split('.')[-1]
            if mode=='omitted':
                x.pop(k,None)
                if name in ('as_of','prediction_time'):
                    q['context'].pop('as_of',None);q['context'].pop('prediction_time',None)
            else:x[k]=val
            tag='context.'+name+'.'+mode
            if mode=='invalid':
                reject(tag,q,token);continue
            result=resolve(q);out=witness(result,parent)
            proof(tag,result['auxiliary']['source_context'],q['context'],effect=out)
            z.append(result)
        if valid_check:need(valid_check(*z),'consumer failed '+name)
    K=cat.F
    four('planned_lengths',plain,([3,8],[9,9]),[0,3],'planned_lengths',lambda x,y,z:
         x['values'][K[47]]==5.5 and y['values'][K[47]]==9 and K[47] not in z['values'])
    pn=deepcopy(plain);pn['context']={'planned_lengths':[5,8]}
    four('repeat_count',pn,(2,3),True,'repeat_count',lambda *z:
         [v['auxiliary']['length_stats']['planned_request_count'] for v in z]==[4,6,2])
    four('length_summary_basis',profile,('exact','approximate'),'none','length_summary_basis',
         lambda x,y,z:K[47] in x['values'] and K[47] not in y['values'] and K[47] in z['values'])
    for k,base,err in [('length_unit','token','word'),('std_ddof',0,1),('scope','instance','host')]:
        q=deepcopy(pn);q['context'][k]=base; r=resolve(q)
        proof('context.'+k+'.guard',r['values'][K[47]],6.5,raw=base)
        q['context'][k]=err;reject('context.'+k+'.conflict',q,k if k!='scope' else 'instance')
    four('units',profile,({K[1]:cat.DICT[K[1]]['canonical_unit']},{K[47]:cat.DICT[K[47]]['canonical_unit']}),{K[7]:'MW'},'invalid unit')
    for k in ('as_of','prediction_time'):
        p=deepcopy(plain);p['context'].update(as_of='2026-01-01T12:00:00+08:00',prediction_time='2026-01-01T12:00:20+08:00')
        four(k,p,(p['context'][k],'2026-01-01T12:00:10+08:00'),'2026-01-01T12:00:10','precede')
    m=deepcopy(profile)
    m['features']={}
    m['context']=dict(model_profile=dict(model_id='Qwen/Qwen3-14B',
         config_revision='40c069824f4251a91eefaf281ebe4c544efd3e18'))
    four('static_deployment',m,('deployment_gpqa--Qwen--Qwen3-14B--B200.yaml',
          'deployment_lm-arena-chat--Qwen--Qwen3-14B--B200.yaml'),'bogus.yaml','unknown static_deployment',
          lambda x,y,z:x['auxiliary']['static_deployment']!=y['auxiliary']['static_deployment'] and
          z['auxiliary']['kv_source']=='missing_deployment')
    for k in ('dtype','kv-cache-dtype'):
        four('deployment_dtype.'+k,profile,('bfloat16','fp8'),True,'deployment_dtype',lambda x,y,z:
             x['auxiliary']['kv_bytes']!=y['auxiliary']['kv_bytes'])
    aux=deepcopy(plain);aux['context']=dict(planned_lengths=[3,6],deployment_dtype={'dtype':'bfloat16'},**{k:a['auxiliary'][k] for k in cat.AUX_KEYS})
    for k in ('moe_intermediate_size','active_expert_count'):
        v=a['auxiliary'][k]
        four(k,aux,(v,v+1),0,'expected positive integer',lambda x,y,z:x['values'][K[59]]!=y['values'][K[59]])
    # Presence of a shared absence proof does not itself imply a model type.
    p=deepcopy(aux);p['context'].pop('shared_absence_basis')
    four('model_type',p,('qwen3_moe','other'),False,'invalid auxiliary field')
    four('shared_absence_basis',aux,(cat.EXPERT_BASIS,'other'),False,'invalid auxiliary field',
         lambda x,y,z: x['auxiliary']['expert_basis_status']=='verified' and y['auxiliary']['expert_basis_status']=='unrecognized')
    need(set(f.CONTEXT)==set(k.split('.')[1] for k in (r['id'][8:] for r in obs) if k.startswith('context.'))|{'model_profile'},'context coverage')
    from JointPower.step2.revision_1_1_1.src import plant
    for key,v in dict(adjacent=[dict(id='wall',U_W_m2K=0.1,area_m2=25,T_C=18)],
                      solar_in_boundary=True,zone_shares={'zone2':0.4}).items():
        case=read(N/'configs/site_C.json');case['spec']['room'][key]=v
        try:plant.normalize(case)
        except ValueError as error:
            msg=str(error)
            need('spec.room.'+key in msg and 'supported keys' in msg,'wrong unsupported facility branch')
            proof('unsupported.'+key,'rejected','rejected',True,error=msg,request=v)
        else:raise ValueError('unknown facility branch accepted '+key)
    out=dict(status='PASS',cases=obs,level='revision profile resolution + frozen Step1, static only',
             fields=data,fixture=str(src.relative_to(R).as_posix()),fixture_sha256=hashlib.sha256(src.read_bytes()).hexdigest())
    stable111.save_text(N/'audit/biz/optional.json',json.dumps(out,ensure_ascii=False,indent=1),encoding='utf8')
    print('PASS',len(obs),'optional parameter probes,',len(data),'professional columns')
if __name__=='__main__':main()


