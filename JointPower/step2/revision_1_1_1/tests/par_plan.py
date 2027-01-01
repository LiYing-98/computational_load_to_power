"""Pre-registration, requires BASE receipts as historical contracts. Never read NEW outputs."""
from pathlib import Path
import json, hashlib,csv,time
N=Path(__file__).resolve().parents[1]
W=N/'audit/par'
B=N.parent/'revision'
K=N/'JointPower_step2_revision_1_1_执行包'
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):
    return json.loads(p.read_bytes())
def save(p,o):
    with p.open('xb') as z:z.write(json.dumps(o,ensure_ascii=False,indent=1,allow_nan=False).encode())
models={'14B':['Qwen/Qwen3-14B','40c069824f4251a91eefaf281ebe4c544efd3e18',40,14],
        '8B':['Qwen/Qwen3-8B','b968826d9c46dd6066d109eabc6255188de91218',36,8]}
def build():
    W.mkdir(parents=True,exist_ok=True)
    old=read(B/'audit/parameter_index.json')
    origin=read(B/'manifest.json')['files']
    assert sha(B/'manifest.json')=='8053c2ef047776bc61c1c461de5cdc40bccb8c359606bd28d7a2d225d4a39b2b'
    plans={}
    req={r['id']:r['original_refs'] for r in csv.DictReader((K/'templates/acceptance_delta.csv').open(encoding='utf-8-sig'))}
    def trial(n,k,inp,expected,error='',entry='resolve_bindings',unit='as specified by field',source='KIT task and frozen professional methods',evidence='audit/par/probes.json',mode='C standalone'):
        label='PAR-%02d'%n
        key=label+'.'+k
        assert key not in plans
        plans[key]=dict(id=key,criterion=label,original=req[label],request=inp,scenario=mode,expected=expected,
            negative=bool(error),reason=error,stage=entry,allow_null='only explicit expected null or documented optional receipt members',
            independent=source,unit=unit,abs_tol=1e-6,rel_tol=1e-9,target='ValueError' if error else 'return',runner_exit=0,evidence=evidence)
    for k,d,why in [('invalid',{'dtype':'bf61'},'deployment_dtype.dtype'),('invalid.overridden',{'dtype':'bf61','kv-cache-dtype':'bfloat16'},'deployment_dtype.dtype'),('invalid.kv',{'kv-cache-dtype':'bf61'},'deployment_dtype.kv-cache-dtype'),('empty',{},'deployment_dtype'),('nonstring',{'dtype':False},'deployment_dtype.dtype'),('null',{'kv-cache-dtype':None},'deployment_dtype.kv-cache-dtype'),('nested',{'dtype':{'limit_W':1}},'deployment_dtype.dtype'),('unknown',{'kv_cache_dtype':'fp8'},'kv_cache_dtype')]:
        trial(1,'dtype.'+k,{'deployment_dtype':d},'reject in deployment resolver',why)
    for k,d,b,who in [('dtype',{'dtype':'bfloat16'},2,'dtype'),('kv',{'kv-cache-dtype':'fp8'},1,'kv-cache-dtype'),('dual',{'kv-cache-dtype':'bfloat16','dtype':'fp8'},2,'kv-cache-dtype'),('auto.kv',{'kv-cache-dtype':'auto','dtype':'float32'},4,'dtype'),('auto',{'dtype':'auto'},None,'text_config.torch_dtype'),('omitted',None,None,'missing_deployment'),('auto.profile',{'dtype':'auto'},2,'torch_dtype')]:
        trial(2,'kv.'+k,{'deployment_dtype':d,'registered':k=='auto.profile'},dict(kv_bytes=b,source=who,weight_precision='bfloat16' if k=='auto.profile' else 'explicit retained'),unit='B per KV element')
    for k,q,bad in [('yes',{},''),('no',dict(adopt_benchmark=False),''),('default',dict(adopt_benchmark='DROP'),''),('optional',dict(adopt_benchmark=False,basis='DROP'),''),('nested',dict(adopt_benchmark=False,basis={'limit_W':1}),'basis'),('empty',dict(basis=' '),'basis'),('no.empty',dict(adopt_benchmark=False,basis=''),'basis'),('null',dict(basis=None),'basis'),('wrong',dict(adopt_benchmark=1),'adopt_benchmark'),('misplaced',dict(dtype='fp8'),'dtype'),('unknown',dict(unknown=1),'unknown'),('required',dict(basis='DROP'),'basis')]:
        trial(3,'context.'+k,q,'reject' if bad else ('authorized' if k=='yes' else 'no benchmark adoption'),bad)
    for k,v in [('C0',{'mode':'C0','k_C':None,'components':None}),('C1',{'mode':'C1','k_C':5,'components':None}),('C2',{'mode':'C2','k_C':None,'components':[{'id':'probe','mass_kg':50,'cp_kJ_kgK':2,'alpha':0.5}]})]:
        trial(4,'mass.'+k,v,{'C0':'rho*V*cp','C1':'rho*V*cp*k_C','C2':'rho*V*cp+sum(alpha*m*cp)'}[k],entry='plant.normalize → facility.validate',unit='kJ/K')
        trial(4,'mass.bad.'+k,dict(v,**({'k_C':2} if k!='C1' else {'components':[{'id':'probe','mass_kg':50,'cp_kJ_kgK':2,'alpha':.5}]})),'reject','mass',entry='plant.normalize → facility.validate')
    for k in ('network','storage','rack_it','residual'):
        trial(5,'role.'+k,k,'change label only; identity/metadata separate from watts',entry='plant.ledger / hosts.ledger')
    for r in csv.DictReader((K/'reference/tracks.csv').open(encoding='utf-8-sig')):
        route=r['case']+'/'+r['track']
        trial(5,'track.'+route.replace('/','.'),route,'C1 components validated only, k_C adopted, labels excluded from numerical inputs',entry='compare_ledger',evidence='audit/par/diff.json.gz',mode=route)
    for k,v in models.items():
        for f,t in [('model_id',v[0]),('config_revision',v[1]),('layers',v[2]),('params_B',v[3]),('precision','bfloat16'),('adoption',True),('profile_proof','pinned config sha256')]:
            trial(6,'pair.'+k+'.'+f,v,t)
    for k,bad in [('name','version/status'),('version','version/status'),('mismatch','version/status'),('conflict','conflict'),('unauthorized',''),('nobasis','basis')]:
        trial(6,'pair.bad.'+k,k,'reject' if bad else 'adopt false, missing precision, static unavailable',bad)
    loaded={}
    for row in old:
        if row['kind'] not in ('input','recommended','experiment'):continue
        f=row['source']
        assert origin[f]['sha256']==row['evidence_sha256']
        if f not in loaded:
            assert sha(B/f)==row['evidence_sha256']
            data=read(B/f); cases=data if type(data)==list else data.get('cases',data.get('tests'))
            loaded[f]={x['id']:x for x in cases}
        for role,test in row['tests'].items():
            case=loaded[f][test]
            identifier=row['id']
            bad=role=='invalid' or role=='omitted' and case['negative']
            pair=role=='change' and identifier in ('profiles.context.model_profile.model_id','profiles.context.model_profile.config_revision')
            q=dict(parameter=identifier,role=role,legacy=test,file=f,legacy_negative=case['negative'],pair=pair)
            expected=(models['8B'][0 if identifier.endswith('.model_id') else 1] if pair else case['expected'])
            if bad:q['token']=case.get('error',case['expected'])
            if f.endswith('api_cases.json') and not bad:q['documented']=case['actual']
            if f.endswith('site/check.json'):q['edits']=case['raw']['edits']
            trial(7,identifier+'.'+role,q,expected,'contract refusal' if bad else '',entry=f+' → semantic validator',evidence='audit/par/references.json',source=row['evidence_sha256'],unit=row['unit'],mode='parameter contract')
    assert sum(v['criterion']=='PAR-07' for v in plans.values())==696
    save(W/'plan.json',plans)
    save(W/'lock.json',dict(sha256=sha(W/'plan.json'),generated_at_ns=time.time_ns(),case_count=len(plans),script=sha(Path(__file__)),baseline=sha(B/'audit/parameter_index.json')))
    print(len(plans),sha(W/'plan.json'))
if __name__=='__main__':build()

