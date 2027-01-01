"""Independent offline PAR-01..07 verification. No runtime imports. --record requires a read-only BASE."""
import json,hashlib,gzip,sys,math,argparse,collections
from pathlib import Path
if not __debug__:raise RuntimeError('assertions required')
N=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(N/'tests'))
from stable111 import atomic,compressed,encode,require_bytes
A=N/'audit/par'
BASE=N.parent/'revision'
P='x_model_benchmark_weight_precision'
B='x_model_benchmark_total_params_billions'
L='x_model_num_layers'
# Digests of original profile config.json, independently pinned from the Step8 source snapshots.
D={'Qwen/Qwen3-14B':'e73c3664ca09b10a673fef0c22e8a6b456201d49bd4713c9691f775720e8857a',
   'Qwen/Qwen3-8B':'f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30'}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def unique(seq):
    obj=dict(seq)
    assert len(obj)==len(seq),'duplicate JSON member'
    return obj
def read(p):
    data=p.read_bytes()
    if p.suffix=='.gz':data=gzip.decompress(data)
    return json.loads(data,object_pairs_hook=unique,parse_float=finite,parse_constant=finite)
def finite(s):
    x=float(s)
    assert math.isfinite(x),'non-finite number '+s
    return x
def code(v):return json.dumps(v,ensure_ascii=False,allow_nan=False,sort_keys=True,separators=(',',':'))
def match(x,y):return code(x)==code(y)
def digest(v):return hashlib.sha256(code(v).encode()).hexdigest()
def save(p,v):
    data=encode(v)
    if p.suffix=='.gz':data=compressed(data)
    atomic(p,data)
def near(x,y):
    assert type(x) in (int,float) and type(y) in (int,float) and math.isclose(x,y,abs_tol=1e-6,rel_tol=1e-9),(x,y)
def rows(items):
    return unique([(r['path'],r) for r in items])
def site_power(obs):
    near(obs['it_kW']+obs['aux_kW']+obs['cooling_kW']+obs['loss_kW'],obs['center_kW'])
    assert obs['center_valid_s']>0
def validate_rejection(k,p,c):
    assert c['failure']=='ValueError' and 'result' not in c
    stack=c['stack'];msg=c['error'];reason=p['reason']
    assert stack[:2]==['main','run']
    if p['criterion']=='PAR-04':
        assert 'normalize' in stack
        mode=p['request']['mode']
        if mode=='C1':assert 'site.spec.mass.components' in msg and 'expected C2 array' in msg
        else:assert '_building' in stack and msg=={'C0':'C0 air only','C2':'C2 needs components alone'}[mode]
    else:
        assert 'deployment' in stack and 'profiles.P0399' in msg and reason in msg
        if p['criterion']=='PAR-01':
            raw=p['request']['deployment_dtype']
            sub='profiles.P0399.context.deployment_dtype'
            key=reason.rsplit('.',1)[-1]
            if raw:sub+='.'+key+'='+repr(raw[key])
            else:sub+='={}'
            assert '_check_context' in stack and sub in msg and any(t in msg for t in ('omit','use ['))
        if p['criterion']=='PAR-03':
            assert '_check_context' in stack and '.model_profile.'+reason+'=' in msg
            if k.endswith('.nested'):assert "'limit_W': 1" in msg and 'nonempty text' in msg
        if k.endswith('.conflict'):assert 'conflict '+P in msg
    return dict(message=msg,stage=stack[-2:],exception=c['failure'])
def mass(o,p):
    s=o['room'];mode=o['mass']['mode']
    assert match(o['mass'],p['request'])
    cap=s['rho_kg_m3']*s['cp_kJ_kgK']*s['air_volume_m3']
    d=rows(o['ledger'])
    def branch(key,role):
        row=d['spec.mass.'+key]
        assert row['status']==role
        if role=='used':assert row['adopted'] is not None and row['adopted']==row['raw']
        else:assert row['adopted'] is None
    branch('mode','used')
    branch('k_C','used' if mode=='C1' else 'validated')
    if mode=='C1':cap*=o['mass']['k_C']
    if mode!='C2':branch('components','validated')
    else:
        for i,item in enumerate(o['mass']['components']):
            for f in item:branch('components.'+str(i)+'.'+f,'recorded' if f=='id' else 'used')
            cap+=item['mass_kg']*item['cp_kJ_kgK']*item['alpha']
    near(o['capacity'],cap)
    near(d['spec.mass.mode']['driver']['C_kJ_K'],cap)
    y=o['output'];site_power(y)
    near(y['it_kW'],o['server']+y['shared_kW'])
    return dict(mode=mode,C_kJ_K=o['capacity'],recalculated=cap,abs_error=abs(o['capacity']-cap),center_kW=y['center_kW'])
def identity(k,o):
    x,y=o['baseline'],o['changed']
    if k=='residual':
        assert match(x,y)
        d=rows(o['rows'])
        v=d['hardware.residual.difference']
        assert v['status']=='recorded' and v['adopted'] is None and 'changed only' in v['raw']
        assert d['hardware.residual.donor']['status']=='used'
        near(y['Rp_W'],y['R_W']);near(x['Rp_W'],y['Rp_W'])
        return dict(status=v['status'],proof=v['raw'],R_W=x['R_W'],Rp_W=y['Rp_W'])
    p='plan.groups.'+k+'.0.'
    def values(z):
        site_power(z['output'])
        tr=z['external']['trace']['items']
        obj=next(m for m in tr if m['group']==k)
        near(obj['kW'],obj['count']*(obj['unit_W']+obj['extra_optics_W'])/1000)
        near(obj['kW'],z['external'][k+'_kW'])
        near(z['external']['shared_kW'],sum(r['kW'] for r in tr))
        d=rows(z['ledger'])
        assert d[p+'id']['status']=='recorded' and d[p+'id']['adopted'] is None and d[p+'id']['raw']==obj['id']
        assert all(d[p+f]['status']=='used' and d[p+f]['adopted']==obj[f] for f in ('count','device'))
        return obj
    a,b=values(x),values(y)
    assert match(dict(a,id=a['id']+'-relabel'),b) and match(x['output'],y['output'])
    return dict(before=a['id'],after=b['id'],device=b['device'],kW=b['kW'],status='recorded')
def resolver(k,p,o,models):
    group=p['criterion']
    aux=o['auxiliary'];v=o['values'];d=rows(o['rows'])
    context=o['input'].get('context',{})
    def get(f):
        r=d['profiles.P0399.context.'+f]
        assert r['parsed'] and r['group']=='Mixed'
        return r
    if group=='PAR-02':
        e=p['expected']
        assert o['static'] is True and v[P]=='bfloat16'
        assert e['source']==aux['kv_source'] and match(e['kv_bytes'],aux['kv_bytes'])
        settings=context.get('deployment_dtype')
        assert match(settings,p['request']['deployment_dtype'])
        roles={}
        if settings:
            assert aux['kv_status']==('resolved' if e['kv_bytes'] is not None else 'unsupported_or_missing_dtype')
        for key,val in (settings or {}).items():
            x=get('deployment_dtype.'+key)
            role=('overridden' if key=='dtype' and e['source']=='kv-cache-dtype' else
                  'missing' if e['kv_bytes'] is None else 'used' if key==e['source'] else 'validated')
            # This inherited fixture explicitly uses the non-KV L1 + B3 pair.
            # Higher projections and external values are independently checked by dep111_check.
            assert o['scope']=='C Mixed L1+B3, 900 s'
            assert x['status']==role and x['raw']==val
            assert x['selected_outputs']=={'L1':[],'B3':[]} and x['selected_dependencies']==[]
            assert x['model_used'] is bool(x['selected_dependencies'])
            assert x['effective']==(val if role=='used' else None)
            assert x['kv_bytes']==e['kv_bytes'] and x['kv_source']==e['source']
            a,b,c=x['consumers']
            assert a['status']==role and a['effective']==(e['kv_bytes'] if role=='used' else None)
            assert b['name']=='selected L/B via KV features' and b['features']==[]
            assert b['status']==c['status']=='not_triggered' and c['source']==P
            roles[key]=role
        return dict(kv_bytes=aux['kv_bytes'],source=aux['kv_source'],status=aux.get('kv_status'),precision=v[P],roles=roles)
    profile=aux['model_profile'];inp=context['model_profile']
    adopt=p['expected']=='authorized' if group=='PAR-03' else not k.endswith('.unauthorized')
    assert profile['status']=='available' and profile['adopt_benchmark'] is adopt
    assert o['static'] is adopt and inp.get('adopt_benchmark',False) is adopt
    basis='profiles.P0399.context.model_profile.basis'
    if 'basis' in inp:
        r=d[basis]
        assert r['raw']==inp['basis'] and r['status']==('validated' if adopt else 'recorded')
        assert r['effective'] is None and r['model_used'] is False
    else:assert basis not in d
    if not adopt:
        assert P not in v and B not in v and P in o['missing'] and 'basis' not in profile
        return dict(authorized=False,static=False,missing=o['missing'],layers=v[L])
    assert v[P]=='bfloat16' and profile['basis']==inp['basis']
    m,rev,layers,params=(p['request'] if group=='PAR-06' else ('Qwen/Qwen3-14B','40c069824f4251a91eefaf281ebe4c544efd3e18',40,14))
    assert profile['model_id']==m==inp['model_id'] and profile['config_revision']==rev==inp['config_revision']
    proof=profile['config']
    assert proof['sha256']==D[m] and proof['revision']==rev
    assert models[m]==dict(version=rev,digest=D[m],layers=layers,dtype='bfloat16')
    near(v[L],layers);near(v[B],params)
    for f,t in [(P,'Step8.benchmark_opt_in'),(B,'Step8.benchmark_opt_in'),(L,'Step8.architecture')]:
        assert o['sources'][f]['source']==t and o['sources'][f]['value']==v[f]
        row=d['profiles.P0399.features.'+f]
        assert row['source']==t+'#'+m+'@'+rev+'/'+o['sources'][f]['record_key']
        assert row['profile_sha256']==D[m] and row['model_id']==m and row['config_revision']==rev
        assert row['adopt_benchmark'] is True and row['basis']==inp['basis']
        assert row['adopted_source']==t and row['supplied'] is False
        if f==B:
            near(row['original'],70)
            near(row['effective'],params)
            assert row['model_used'] and f in get('model_profile.model_id')['selected_dependencies']
    for f in ('model_id','config_revision','adopt_benchmark'):
        x=get('model_profile.'+f)
        assert x['status']=='used' and x['effective']==inp[f] and x['profile_sha256']==D[m]
    return dict(authorized=True,static=True,model_id=m,config_revision=rev,layers=v[L],params_B=v[B],precision=v[P],config_sha256=D[m])
def probes(plan):
    raw=read(A/'probes.json')
    log=read(N/'logs/par_live.json')
    root='ROOT/JointPower/step2/revision_1_1_1'
    assert log['cwd']==root and log['command']==['python','-B','-X','utf8',root+'/tests/par_live.py']
    assert log['script_sha256']==sha(N/'tests/par_live.py') and type(log['exit']) is int and log['exit']==0
    assert read(A/'extra_lock.json')['generated_at_ns']<log['start_ns']<=raw['start']<=raw['end']<=log['end_ns']
    assert raw['plan']==sha(A/'plan.json') and raw['files']
    for name,value in raw['files'].items():assert sha(N/name)==value,name
    ids={k for k,p in plan.items() if p['evidence']=='audit/par/probes.json'}
    assert set(raw['cases'])==ids
    result={}
    for k,c in raw['cases'].items():
        p=plan[k]
        try:
            assert c['rejected'] is p['negative'] and raw['start']<=c['start']<=c['end']<=raw['end']
            if c['rejected']:obs=validate_rejection(k,p,c)
            elif p['criterion']=='PAR-04':obs=mass(c['result'],p)
            elif p['criterion']=='PAR-05':obs=identity(p['request'],c['result'])
            else:obs=resolver(k,p,c['result'],raw['models'])
            result[k]=obs
        except Exception as exc:raise ValueError(k+' fails independent checks: '+str(exc)) from exc
    return result


# Reference contracts were prespecified per item from BASE, before any execution of these NEW cases.
def edited(source,patch):
    out=json.loads(code(source))
    for field,val in patch.items():
        keys=field.split('.');obj=out
        for k in keys[:-1]:obj=obj[int(k) if k.isdigit() else k]
        key=int(keys[-1]) if keys[-1].isdigit() else keys[-1]
        if val in ('DROP','(remove)'):
            if type(obj)==dict:obj.pop(key,None)
            else:del obj[key]
        else:obj[key]=json.loads(code(val))
    return out
def get_value(obj,path):
    for v in path.split('.'):
        if type(obj)==list:obj=obj[int(v)]
        elif type(obj)==dict and v in obj:obj=obj[v]
        else:return None
    return obj
def host_hardware(param,e,x,c):
    path=param.removeprefix('hardware.')
    assert match(x['normalized'],e) and set(c['request'])=={path}
    u=edited(read(N/'configs/hosts_C.json'),c['request'])
    assert match(get_value(u,path),e)
    z=x['training'];s=x['sample'];r=x['rates'];n=x['counts']
    t=u['training']
    for field in u['states_W']:near(r[field],u['states_W'][field])
    for field in ('C_W','R_W'):near(r[field],u['inference'][field])
    near(r['Rp_W'],u['inference']['R_W'])
    near(z['cpu_ratio'],1 if t['cpu_policy']=='keep' else sum(u['cpu_tdps_W'])/sum(t['source_cpu_tdps_W']))
    near(z['gpu_ratio'],1 if t['gpu_policy']=='keep' else u['gpu_tdp_W']/t['source_gpu_tdp_W'])
    expected_limit=u.get('limit_W',u['gpu_tdp_W'])
    near(r['limit_W'],expected_limit);near(z['limit_W'],expected_limit)
    near(z['precap_W'],z['card_W']*z['gpu_ratio'])
    near(z['used_W'],min(z['precap_W'],expected_limit))
    near(s['train_gpu_kW'],z['used_W']*n['train_gpu']/1000)
    near(s['residual_split_kW'],(r['Rp_W']*n['training']+r['R_W']*n['inference'])/1000)
    near(s['cpu_split_kW'],(z['Cp_W']*n['training']+r['C_W']*n['inference'])/1000)
    near(s['server_kW'],sum(s[k+'_kW'] for k in ('infer_gpu','train_gpu','bare','cpu_split','residual_split','direct','whole')))
    return dict(normalized=x['normalized'],limit_W=expected_limit,cpu_ratio=z['cpu_ratio'],gpu_ratio=z['gpu_ratio'],server_kW=s['server_kW'])
def reference_host(q,c):
    param=q['parameter'];x=c['actual'];e=c['expected'];role=q['role'];key=param.rsplit('.',1)[-1]
    if param.startswith('hardware.'):return host_hardware(param,e,x,c)
    if param.startswith('stress.'):
        near(x['factor'],e);near(x['adopted'],e)
        assert x['pre_W']>0
        return x
    if '.features.' in param:
        assert type(x['available']) is bool and type(x['missing']) is list and type(x['projection']) is list
        if role=='omitted':
            assert e is None and x['value'] is None and 'expert' not in x and not x['available'] and key in x['missing']
            return dict(value=None,missing=key,ready=x['available'])
        if type(e) in (float,int):near(x['value'],e)
        else:assert match(x['value'],e)
        assert x['provenance']['value']==e and x['available'] and x['projection']
        b=x['expert'];meter=b['card_meter']
        assert meter and b['values_sha256']==x['projected_sha'] and (b['L'] in x['projection'] or b['B'] in x['projection'])
        near(b['rho'],.5)
        for r in meter:
            near(r['precap_W'],b['precap_W']/len(meter))
            near(r['used_W'],min(r['precap_W'],r['limit_W']))
        near(b['used_W'],sum(r['used_W'] for r in meter))
        return dict(value=x['value'],projection=x['projection'],precap_W=b['precap_W'],used_W=b['used_W'])
    if '.model_profile.' in param:
        if key=='adopt_benchmark' and role in ('change','omitted'):
            assert x['ready'] is False and P in x['missing']
            return dict(accepted=True,ready=False,missing=x['missing'])
        info=x['receipt']
        assert match(info[key],e) and x['ready'] is True and info['status']=='available' and info['adopt_benchmark'] is True
        model='Qwen/Qwen3-8B' if q['pair'] else 'Qwen/Qwen3-14B'
        assert info['model_id']==model and info['config']['sha256']==D[model] and info['config_revision']==info['config']['revision']
        if q['pair']:
            assert x['layers']==36 and x['params_B']==8 and x['precision']=='bfloat16'
        return dict(value=info[key],model=model,revision=info['config_revision'],config=info['config']['sha256'])
    assert x['adopted']==e and x['static'] is True
    return x
def reference_site(q,c):
    path=q['parameter'].removeprefix('site.')
    assert c['raw']['path']==path and match(c['raw']['edits'],q['edits'])
    d=edited(read(N/'configs/site_C.json'),q['edits'])
    v=get_value(d,path)
    x=c['actual']
    assert match(c['raw']['value'],v) and match(x['site_solver_input'],v)
    m=d['spec']['mass'];s=d['spec']['room']
    a=s['length_m']*s['width_m'];vol=s.get('air_volume_m3',a*s['height_m'])
    expected={'spec.room.wall_exposed_m2':2*(s['length_m']+s['width_m'])*s['height_m'],
              'spec.room.roof_exposed_m2':a,'spec.room.air_volume_m3':vol,'spec.dx.cop_min_outdoor_C':15,'spec.initial_preference':'DX',
              'spec.strategies.fixed.cap_reentry_fraction':.005,'spec.strategies.capacity.cap_reentry_fraction':.005}
    if q['role']=='omitted' and path in expected:assert x['effective']==expected[path]
    else:assert match(x['effective'],v)
    if path=='spec.mass.components':
        if m['mode']=='C1':assert x['processing']==('validated' if 'components' in m else 'omitted') and v is None
        else:assert v and x['processing']=='used'
    cap=s['rho_kg_m3']*s['cp_kJ_kgK']*vol
    if m['mode']=='C1':cap*=m['k_C']
    if m['mode']=='C2':cap+=sum(r['alpha']*r['mass_kg']*r['cp_kJ_kgK'] for r in m['components'])
    near(x['solver']['C'],cap)
    verdict=dict(resolved=x['effective'],status=x['processing'],C_kJ_K=x['solver']['C'],center_kW=x['center_kW'])
    if path=='spec.fc.profile':
        manual=q['role']!='change'
        dp=x['profile_pressure']
        assert dp['value']==(820 if manual else 700) and dp['source']==('manual' if manual else 'dry_plate_3x34')
        assert dp['overridden'] is (q['role']=='baseline')
        fc=d['spec']['fc']
        near(x['solver']['fc_a'],fc['epsilon_net']*fc['rho_kg_m3']*fc['cp_J_kgK']*fc['eta_eq']/dp['value'])
        verdict.update(profile_pressure=dp)
    if x['center_kW'] is None:
        assert q['role']=='omitted' and path.startswith('plan.') and x['center_valid_s']==0 and x['reason']=='missing_input'
        assert x['it_kW'] is x['shared_kW'] is None and 'independent_center_kW' not in x
    else:
        site_power(x)
        near(x['center_kW'],x['independent_center_kW'])
        near(x['center_kW'],x['it_kW']/d['eta_IT']+(x['aux_kW']+x['cooling_kW'])/d['eta_nonIT'])
    return verdict
def reference_failure(q,c):
    f=q['file'];x=c['actual'];token=q['token']
    assert type(x) is str and x and c.get('error')
    if f.endswith('site/check.json'):
        assert match(c['raw']['edits'],q['edits']) and c['raw']['path']==q['parameter'].removeprefix('site.')
        assert x==token==c['error']
    elif f.endswith('api_cases.json'):
        assert c['error']==token and c['expected'] in x
    elif f.endswith('binding.json'):
        assert c['error']==token and x==c['expected'] and c['expected'].removeprefix('reject: ') in c['detail']
    elif f.endswith('optional.json'):
        assert x==c['expected']
        if '.deployment_dtype.' in q['parameter']:
            key=q['parameter'].split('.')[-1]
            assert c['error'].startswith('profiles.P0010.context.deployment_dtype.'+key+'=True: unsupported deployment dtype.')
        else:assert c['error']==token
    else:
        assert token==c['error'] and token in x
    return dict(rejected=True,observed=x,reason=c['error'],detail=c.get('detail'))
def verify_reference(q,c,p):
    role=q['role']
    assert match(c['expected'],p['expected']) and c['negative'] is p['negative'] and c['status']=='PASS'
    assert (role!='invalid' or c['negative']) and (role not in ('baseline','change') or not c['negative'])
    if p['negative']:return reference_failure(q,c)
    f=q['file'];a=c['actual']
    if 'host/' in f:return reference_host(q,c)
    if 'site/' in f:return reference_site(q,c)
    if 'biz/' in f:
        assert match(a,p['expected'])
        return dict(received=a)
    assert f.endswith('api_cases.json') and match(a,q['documented'])
    assert c['command']=='tests/options.py' and c['evidence']==('selected' if role=='change' else 'base' if role=='baseline' else 'omitted')
    return dict(received=a,consumer=c['evidence'])
LOGS={'audit/core/api_cases.json':('api','options.py',[]),'audit/host/check.json':('host_parameters','host_parameters.py',[]),
      'audit/biz/binding.json':('biz_binding','biz_run.py',['binding']),'audit/biz/optional.json':('biz_optional','biz_run.py',['optional']),
      'audit/site/check.json':('site_fields','site_fields.py',[])}
def references(plan,index):
    sources={};result={};coverage=collections.defaultdict(dict)
    folder='ROOT/JointPower/step2/revision_1_1_1'
    for f,(name,script,args) in LOGS.items():
        path=N/'logs'/(name+'.json')
        log=read(path)
        assert log['command']==['python','-B','-X','utf8',folder+'/tests/'+script,*args] and log['cwd']==folder
        assert log['script_sha256']==sha(N/'tests'/script) and type(log['exit']) is int and log['exit']==0
        assert read(A/'extra_lock.json')['generated_at_ns']<log['start_ns']<log['end_ns']
        d=read(N/f);items=d if isinstance(d,list) else d.get('cases',d.get('tests'))
        sources[f]=(sha(N/f),unique([(c['id'],c) for c in items]),path.relative_to(N).as_posix(),sha(path),log['command'])
    for k,p in plan.items():
        if p['criterion']!='PAR-07':continue
        q=p['request'];param=q['parameter'];role=q['role'];f=q['file']
        try:
            digest_file,d,log,h,cmd=sources[f]
            rec=index[param]
            expected_id=('joint.'+param.rsplit('.',1)[1]+'.change') if q['pair'] else q['legacy']
            assert rec['source']==f and rec['evidence_sha256']==digest_file and rec['tests'][role]==expected_id
            if q['pair']:
                a=d[q['legacy']]
                assert a['negative'] is True and 'version/status' in a['actual'] and 'version/status' in a['expected']
            c=d[expected_id]
            verdict=verify_reference(q,c,p)
            coverage[param][role]=verdict
            result[k]=dict(source=f,sha256=digest_file,log=log,log_digest=h,command=cmd,exit=0,former=q['legacy'],test=c['id'],
                observed=verdict,observation_sha256=digest(c),negative=c['negative'],role=role)
        except Exception as exc:raise ValueError(k+' fails reference '+q['legacy']+': '+str(exc)) from exc
    assert set(index)==set(coverage) and len(coverage)==174 and len(result)==len({r['test'] for r in result.values()})==696
    for param,roles in coverage.items():
        assert set(roles)==set(index[param]['tests'])=={'baseline','change','omitted','invalid'}
        assert not match(roles['baseline'],roles['change']),param+' has no evidence of a legal change'
    return result


FIELDS='path status raw effective consumer reason source unit'.split()
REQUIRED=set(FIELDS+'run_id start end parsed normalized accepted original derived_value evidence priority condition adopted scope version model_used consumers'.split())
def track_baseline(plan,record):
    path=A/'base_evidence.json.gz'
    if record:
        m=BASE/'manifest.json'
        assert sha(m)=='8053c2ef047776bc61c1c461de5cdc40bccb8c359606bd28d7a2d225d4a39b2b'
        files=read(m)['files'];org={}
        for p in plan.values():
            if p['stage']!='compare_ledger':continue
            route=p['request']
            name='results/'+route+'/effective.json'
            b=BASE/name
            assert sha(b)==files[name]['sha256']
            org[route]=dict(path=name,sha256=files[name]['sha256'],utf8=b.read_bytes().decode('utf8'))
        save(path,dict(scope='Historical BASE ledger evidence only, never a NEW prediction',manifest=sha(m),original=org))
    z=read(path)
    assert z['manifest']=='8053c2ef047776bc61c1c461de5cdc40bccb8c359606bd28d7a2d225d4a39b2b'
    return z['original']
def ledger_delta(route,baseline,metadata):
    def ix(q):
        return unique([((r['path'],r.get('group','')),r) for r in q['rows']])
    file=N/'results'/route/'effective.json'
    raw=baseline['utf8'].encode()
    assert hashlib.sha256(raw).hexdigest()==baseline['sha256'] and baseline['path']==file.relative_to(N).as_posix()
    old=json.loads(raw,object_pairs_hook=unique,parse_float=finite,parse_constant=finite)
    new=read(file)
    assert old['run_id']!=new['run_id'] and old['user_fields']==new['user_fields']
    assert new['run_id']==read(file.parent/'binding.json')['lock']['id']
    a,b=ix(old),ix(new)
    assert set(a)==set(b)
    changes=[]
    counts=collections.Counter()
    for (path,group),y in b.items():
        x=a[path,group]
        assert REQUIRED<=set(y) and y['parsed'] is True and y['run_id']==new['run_id'],path
        assert y['consumers'] and y['priority'] and y['condition'] and y['unit'] and y['source'] and y['evidence'],path
        assert x['start']==y['start'] and x['end']==y['end'] and x['run_id']==old['run_id']
        if path!='runtime.dependencies':assert match(x['raw'],y['raw']),path
        assert match(y['adopted'],y['effective']) and type(y['model_used']) is bool
        assert y['status'] in ('used','clipped','validated','recorded','inactive','not_triggered','overridden','missing'),path
        if y['status'] in ('used','clipped'):
            assert y['effective'] is not None and match(y['effective'],x['effective']),path
        else:assert y['effective'] is None and not y['model_used'],path
        if path in metadata:assert y['status']=='recorded',path
        if y['model_used']:assert y['status']=='used' and (y.get('projection') or y.get('selected_dependencies')),path
        if path.startswith('hardware.states_W.'):assert bool(y['exposure_s'])==(y['status']=='used')
        if path.startswith('training.'):
            near(y['effective'],min(y['pre_W'],y['limit_W']))
            assert (y['status']=='clipped')==(y['pre_W']>y['limit_W'])
        if path.startswith('groups.') and path.endswith('.pool_mode'):assert y['status']=='validated'
        dif=[k for k in FIELDS if not match(x[k],y[k])]
        if dif:
            counts.update(dif)
            changes.append(dict(path=path,group=group or None,changed=dif,before={k:x[k] for k in FIELDS},
                    after={k:y[k] for k in FIELDS+['model_used','adopted','condition','priority','consumers']}))
    def check(k,state,val):
        z=b[k,'']
        assert z['status']==state and z['effective']==val,k
        return z
    check('site.spec.mass.mode','used','C1')
    m=check('site.spec.mass.k_C','used',5)
    z=check('site.spec.mass.components','validated',None)
    assert z['raw'] is None and a['site.spec.mass.components','']['status']=='used'
    def field(p):return b['site.spec.room.'+p,'']['effective']
    near(m['driver']['C_kJ_K'],field('rho_kg_m3')*field('air_volume_m3')*field('cp_kJ_kgK')*5)
    r=check('hardware.residual.difference','recorded',None)
    donor=check('hardware.residual.donor','used','inference')
    near(donor['borrowed_Rp_W'],b['hardware.inference.R_W','']['effective'])
    assert r['raw'] and a['hardware.residual.difference','']['status']=='used'
    for g in ('network','storage','rack_it'):
        path='site.plan.groups.'+g+'.0.'
        ident=check(path+'id','recorded',None)
        assert a[path+'id','']['status']=='used' and ident['raw']
        item=next(v for v in ident['driver']['items'] if v['group']==g and v['id']==ident['raw'])
        for f in ('device','count'):check(path+f,'used',item[f])
        near(item['kW'],item['count']*(item['unit_W']+item['extra_optics_W'])/1000)
    assert changes
    details=dict(before_sha256=baseline['sha256'],after_sha256=sha(file),before_run=old['run_id'],after_run=new['run_id'],
                 rows=len(a),changed_rows=len(changes),changed_fields=dict(counts),thermal_capacity_kJ_K=m['driver']['C_kJ_K'],
                 before_roles=dict(collections.Counter(r['status'] for r in a.values())),
                 after_roles=dict(collections.Counter(r['status'] for r in b.values())))
    return details,changes
def tracks(plan,metadata,record):
    org=track_baseline(plan,record)
    expected={p['request'] for p in plan.values() if p['stage']=='compare_ledger'}
    assert set(org)==expected and len(expected)==16
    diff={};summary={}
    for k,p in plan.items():
        if p['stage']!='compare_ledger':continue
        route=p['request']
        try:head,detail=ledger_delta(route,org[route],metadata)
        except Exception as exc:raise ValueError(k+' ledger: '+str(exc)) from exc
        diff[route]=dict(check=head,deltas=detail)
        summary[k]=head
    path=A/'diff.json.gz'
    if record:save(path,diff)
    require_bytes(path,compressed(encode(diff)))
    assert match(read(path),diff),'ledger comparison stale'
    return summary
def main(record=False,mode='full'):
    lock=read(A/'lock.json');extra=read(A/'extra_lock.json')
    assert lock['sha256']==sha(A/'plan.json')=='ff498b40e588b926ac9f446f212f70e2340a75b87fa06447ac287a587eed0bc8'
    assert sha(N/'tests/par_plan.py')==lock['script']
    assert extra['original_lock']==lock and extra['sha256']==sha(A/'extra_plan.json')=='07e6e042e1d02a14f427c55d2a8b4c470217009edd0db37f661e7be65265fa56'
    plan=read(A/'plan.json')
    assert lock['case_count']==len(plan)
    obs=probes(plan)
    print('probes verified',len(obs))
    if mode=='probes':return
    all_params=read(N/'audit/parameter_index.json')
    idx=unique([(r['id'],r) for r in all_params if r['kind'] in ('input','recommended','experiment')])
    refs=references(plan,idx)
    assert {r['test'] for r in refs.values() if r['former']!=r['test']}=={r['id'] for r in read(A/'extra_plan.json')}
    print('parameter references verified',len(refs),collections.Counter((r['role'],r['negative']) for r in refs.values()))
    if mode=='references':return
    rp=A/'references.json'
    if record:save(rp,refs)
    require_bytes(rp,encode(refs))
    assert match(read(rp),refs),'reference table stale'
    roles={r['id'] for r in all_params if r['kind']=='metadata'}
    history=tracks(plan,roles,record)
    print('annual trajectory ledger differences verified',len(history),digest(history))
    if mode=='tracks':return
    log=read(N/'logs/par_tracks.json')
    root='ROOT/JointPower/step2/revision_1_1_1'
    assert log['command']==['python','-I','-S','-B','-X','utf8',root+'/tests/par_check.py','--record','--mode','tracks']
    assert log['script_sha256']==sha(Path(__file__)) and log['cwd']==root
    assert log['stdout'].endswith(digest(history)) and type(log['exit']) is int and log['exit']==0
    assert log['end_ns']>=log['start_ns']>=read(A/'extra_lock.json')['generated_at_ns']
    obs.update({k:r['observed'] for k,r in refs.items()})
    obs.update(history)
    assert set(obs)==set(plan)
    tags={p['evidence'] for p in plan.values()}
    tags.update(['audit/par/plan.json','audit/par/lock.json','audit/par/extra_plan.json','audit/par/extra_lock.json','audit/par/field_fix.json',
                 'audit/par/base_evidence.json.gz','logs/par_tracks.json','logs/par_live.json','tests/par_check.py','audit/parameter_index.json'])
    pins={k:sha(N/k) for k in sorted(tags)}
    tests=[]
    for k,p in plan.items():
        item=obs[k]
        if k in refs:source=refs[k]['log'];cmd=refs[k]['command']
        elif k in history:source='logs/par_tracks.json';cmd=log['command']
        else:source='logs/par_live.json';cmd=read(N/source)['command']
        negative=p['negative']
        case=dict(id=k,criterion=p['criterion'],requirement=p['original'],status='PASS',request=p['request'],expected=p['expected'],
            actual=item,unit=p['unit'],negative=negative,stage=p['stage'],scenario=p['scenario'],independent=p['independent'],
            abs_tol=p['abs_tol'],rel_tol=p['rel_tol'],abs_error=item.get('abs_error') if isinstance(item,dict) else None,
            evidence=p['evidence'],sha256=pins[p['evidence']],source=source,source_sha256=sha(N/source),command=cmd,
            exit=refs[k]['exit'] if k in refs else read(N/'logs/par_live.json')['exit'] if k not in history else log['exit'])
        if negative:case['error']=item['message'] if 'message' in item else item['reason']
        tests.append(case)
    out=dict(status='PASS',scope='Separate assertions incl. cross-checks of 696 historic semantic references. No sum with original cases.',
             verified=len(tests),negative=sum(r['negative'] for r in tests),failed=sum(r['status']=='FAIL' for r in tests),blocked=sum(r['status']=='BLOCKED' for r in tests),not_run=len(set(plan)-set(obs)),files=pins,
             by_criterion={x:dict(verified=sum(r['criterion']==x for r in tests),negative=sum(r['criterion']==x and r['negative'] for r in tests))
              for x in sorted({r['criterion'] for r in tests})},cases=tests)
    file=A/'check.json'
    if record:save(file,out)
    require_bytes(file,encode(out))
    assert match(read(file),out),'stale PAR receipt'
    print('PASS',out['verified'],'expected rejections',out['negative'])
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--record',action='store_true')
    parser.add_argument('--mode',choices=('probes','references','tracks','full'),default='full')
    args=parser.parse_args()
    if args.record and args.mode not in ('tracks','full'):raise ValueError('recording requires full suite')
    main(args.record,args.mode)

