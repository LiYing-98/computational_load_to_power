"""Semantic checks use measured primary data, not the outer transport manifest."""
from evidence import *
import collections,re,cmd111
A=N/'audit';L=N/'logs';D=A/'core';P=A/'plan11'
H='fe9b579fa3c0a2c57f1cd0905711ac8582abcf3868ff4d0259a17de05d94c51c'
def exact(a,b):
    return json.dumps(a,sort_keys=True,allow_nan=False)==json.dumps(b,sort_keys=True,allow_nan=False)
def locked():
    need(sha(P/'lock.json')==H,'changed original plan lock')
    for k,v in read(P/'lock.json')['files'].items():need(sha(N/k)==v,'changed expectation '+k)
def close(a,b,reason,eps=1e-8):
    need(type(a) in (int,float) and math.isfinite(a) and math.isclose(a,b,rel_tol=1e-10,abs_tol=eps),reason+' measured='+str(a)[:90]+' target='+str(b))
def process(tag,script,args,code=0):
    m=read(L/(tag+'.json'));cmd=m['command'];prefix='ROOT/JointPower/step2/revision_1_1_1'
    need(type(m['exit']) is int and m['exit']==code,tag+' command exit')
    need(m['cwd']==prefix and m['version']=='3.12.14' and type(m['pid']) is int and m['pid']>0,tag+' cwd, environment or pid')
    need(read(P/'lock.json')['time_ns']<m['start_ns']<m['end_ns'] and abs((m['end_ns']-m['start_ns'])*1e-9-m['elapsed'])<1,tag+' time order')
    i=cmd.index('utf8')+1
    need(cmd[:i] in (['python','-B','-X','utf8'],['python','-I','-S','-B','-X','utf8']) and cmd[i].startswith(prefix+'/'),tag+' command')
    target=cmd[i][len(prefix)+1:]
    need((script is None or target==script) and '..' not in target.split('/') and sha(N/target)==m['script_sha256'],tag+' script version')
    need(script and type(args) is list,tag+' missing command declaration')
    cmd111.ordered(tag,cmd[i+1:],args)
    return m
def first(d):
    with gzip.open(d/'segments.csv.gz','rt') as f:return next(csv.DictReader(f))
def validate_user():
    obs=read(D/'user.json');items=read(D/'user_cases.json')
    m=process('core_one','tests/core.py',['user','isolation'])
    need(len(items)==len(obs)==16 and {r['id'] for r in items}=={'user.'+k for k in obs},'duplicate or missing user ID')
    pairs={}
    for t in items:
        v=t['id'].split('.')[1];key=t['criterion']+'/core.'+t['id']+' '
        need(type(t.get('exit')) is int and t['exit']==m['exit']==0,key+'exit expected successful production')
        a=t.get('actual');need(type(a) is dict and a,key+'actual object missing')
        def check(val,field):
            if v in ('reference','CPU'):
                for k,w in zip(('infer_cpu','server','it','center'),(0.4,11.6002297884,13.3605597884,15.0052643786) if v=='reference' else (.48,11.6802297884,13.4405597884,15.0938968297)):
                    close(val.get(k),w,key+field+' '+k)
        check(a,'increment');check(obs[v],'source')
        need(exact(a,obs[v]),key+'source and case disagree')
        folder=D/'raw'/v;d=folder/'run';binding=read(d/'binding.json');z=read(d/'summary.json')
        lock=binding['lock'];rid=lock['id'];r=first(d);seal=read(d/'seal.json')
        need(rid==z['run_id']==read(d/'complete.json')['run_id'] and z['hours']==1 and lock['run']==v,key+'run identity')
        need(('original '+v+' '+rid+' '+sha(d/'segments.csv.gz')+' '+sha(d/'seal.json')) in m['stdout'].splitlines(),key+'raw output vs process marker')
        need(all(sha(d/f)==sig for f,sig in seal.items()) and sha(d/'seal.json')==read(d/'complete.json')['seal'],key+'sealed bytes')
        for n,f in [('binding','研究园区.json'),('hardware','device.json'),('site','plant.json')]:need(sha(folder/f)==lock['inputs'][n]==a['input'][n],key+'raw '+n)
        ev=read(d/'effective.json')
        need(a['quarter_sha']==sha(d/'quarter.csv') and a['limit']==z['limit_W'] and a['origin']==z['limit_origin'] and a['n']==ev['user_fields'],key+'metadata')
        names='server center it shared train infer train_cpu train_R infer_cpu infer_R unused whole'.split()
        fields='server center it shared train_gpu infer_gpu train_cpu train_residual infer_cpu infer_residual bare whole'.split()
        for k,q in zip(names,fields):close(a[k],float(r[q+'_kW']),key+'raw event '+k)
        close(a['hits'],sum(int(r[q+'_capped_s']) for q in ['infer','train'])/int(r['duration_s']),key+'hits')
        if v not in ('reference','CPU'):continue
        c=240 if v=='CPU' else 200
        need(lock['cuts']==[] and int(r['duration_s'])==900 and z['quarters']==4,key+'uninterrupted')
        cfg=read(folder/'device.json')
        led=[x for x in ev['rows'] if x['path']=='hardware.inference.C_W']
        need(len(led)==1 and led[0]['status']=='used' and 'engine.dispatch' in led[0]['consumer'] and led[0]['raw']==led[0]['effective']==led[0]['adopted']==binding['profile']['inference']['C_W']==binding['rates']['C_W']==cfg['inference']['C_W']==c,key+'C_W binding')
        hosts={i for g in read(d/'deployments.json.gz').values() for pairs0 in g['instances'].values() for i,j in pairs0}
        need(hosts=={'H03','H04'},key+'host count')
        close(a['infer_cpu'],len(hosts)*c/1000,key+'host CPU')
        close(a['server'],sum(a[k] for k in names[4:])+float(r['direct_kW']),key+'server components')
        close(a['it'],a['server']+a['shared'],key+'IT')
        site=binding['site'];other=float(r['cooling_kW'])+float(r['aux_kW'])
        close(a['center'],a['it']+other+float(r['loss_kW']),key+'center sum')
        close(a['center'],a['it']/site['eta_IT']+other/site['eta_nonIT'],key+'center efficiency')
        pairs[v]=dict(obs=a,hosts=sorted(hosts),input_W=c,cooling=float(r['cooling_kW']),aux=float(r['aux_kW']),run_id=rid,first_s=900,energy_kWh=z['center_kWh'])
    x,y=pairs['reference']['obs'],pairs['CPU']['obs']
    cfg=read(D/'raw/CPU/device.json');cfg['inference']['C_W']=200
    need(exact(cfg,read(D/'raw/reference/device.json')) and all(x['input'][k]==y['input'][k] for k in ['binding','site']),'R3.16/core.user.CPU inputs')
    for k in names:
        close(y[k]-x[k],.08 if k in ['infer_cpu','server','it'] else .088632451061388 if k=='center' else 0.,'R3.16/core.user.CPU increment '+k)
    return pairs
def invalidate(core=False):
    # No mutation in verification mode. Invalid regeneration cannot retain a green verdict.
    if '--record' in sys.argv:
        targets=[N/'acceptance111.json',N/'acceptance_matrix111.csv',A/'evd11/check.json',N/'acceptance.json',N/'acceptance_matrix.csv',A/'tests.json',A/'gate11.json']
        if core:targets.append(D/'check.json')
        for p in targets:
            if p.exists():p.unlink()



def old_value(i,t,v):
    if i.startswith('R3.06/host.joint.'):
        field=t['field'].split('.')[1];receipt=v['receipt']
        need(receipt['status']=='available' and receipt['adopt_benchmark'] is True and receipt[field]==t['expected'] and receipt['model_id']=='Qwen/Qwen3-8B' and receipt['config_revision']=='b968826d9c46dd6066d109eabc6255188de91218',i+' paired identity')
        return
    need(type(v).__name__==t['type'] and ((v is None)==t['allow_null']),i+' actual type/null')
    if isinstance(v,(str,list,dict)) and not v:need(t.get('reference')==v,i+' empty actual')
    if 'reference' not in t:return
    ref=t['reference']
    if exact(v,ref):return
    # Changes in the ledger and the rejection paths are explicit, never wildcards on power.
    if '/core.isolated.' in i:
        b=v['lock'];need(b['state_version']=='JP2R-state-4' and b['dependencies']==read(D/'raw/reference/run/binding.json')['lock']['dependencies'],i+' lock')
        ref['lock'].update(state_version=b['state_version'],dependencies=b['dependencies'])
    elif '/core.' in i and t['negative']:
        if 'query_cli_' in i:
            u=json.loads(v);j=json.loads(ref)
            need({k:w for k,w in u.items() if k!='reason'}=={k:w for k,w in j.items() if k!='reason'},i+' cli error fields')
            v=u['reason'];ref=j['reason']
        if v=='uncommitted or altered checkpoint path 101.json':need(i.endswith('checkpoint.order'),i+' order');return
        m=re.fullmatch(r'(.+?) expected ([0-9a-f]{64}) found ([0-9a-f]{64}|missing)',v)
        need(m and m[2]!=m[3],i+' rejection digest or cause')
        if 'history digest' in ref:
            need(m[1].startswith('history digest segments.csv.gz ') and m[1].endswith(ref.split(' ')[-1]),i+' history');return
        need(m[1]==ref or m[1] in (ref+' 453.json',ref+' 101.json'),i+' wrong rejection '+str(ref));return
    elif '/host.' in i:
        if '.model_profile.' in i and t['negative']:
            fld=i.split('.model_profile.')[1].rsplit('.',1)[0]
            need(v.startswith('profiles.P0399.context.model_profile.'+fld+'='+('<absent>' if i.endswith('.omit') else '7')+':') and ('basis' if fld=='basis' else 'boolean') in v,i+' rejection');return
        if '.concurrency.' in i:
            for item,cur in zip(ref,v,strict=True):
                for k in ('source','derived'):
                    for f in ('projection','selected_dependencies'):
                        if f in cur[k]:
                            need(type(cur[k][f]) is list and all(w in ('L1','B3','x_p5_max_num_seqs_per_gpu') for w in cur[k][f]),i+' consumer')
                            item[k][f]=cur[k][f]
        if i.endswith('cap.proxy'):
            for old,new in zip(ref['mismatches'],v['mismatches'],strict=True):
                need(new['normalized']==old['raw'],i+' normalize');old['normalized']=new['normalized']
    elif '/site.' in i:
        if '.trajectory.' in i:ref['source']=sha(A/'site/partial'/i.split('.')[-1]/'events.json.gz')
        elif '.external.R4' in i:ref['input_sha256']=sha(A/'partial_windows.json')
        elif '.api.' in i and 'output' in v:
            d=A/'site/api'/i.split('.')[-1];out=N/v['output']
            need(out.parent==d and out.name.startswith('out'),i+' path')
            ref.update(output=v['output'],query=sha(d/'query.json'),ledger=sha(out/'effective.json'),run=read(out/'summary.json')['run_id'],seal=sha(out/'seal.json'))
        elif '.fc.profile.' in i:
            z=v['profile_pressure'];change=i.endswith('.change')
            need(z['value']==(700 if change else 820) and z['source']==('dry_plate_3x34' if change else 'manual'),i+' pressure')
            ref.update(profile_pressure=z)
        elif '.components.change' in i:
            data=[dict(id='solid',mass_kg=200,cp_kJ_kgK=.85,alpha=.7)]
            ref.update(processing='used',effective=data,site_solver_input=data,source='C2 component list')
        elif '.components.baseline' in i:ref.update(processing='validated')
        elif '.id.' in i:ref.update(processing='recorded')
    else:return advanced(i,t,v,ref)
    need(exact(v,ref),i+' actual differs from prescribed reference')
def advanced(i,t,v,ref):
    from new_cases11 import check_other
    check_other(i,t,v,ref)
def checked(i,row,t):
    need('actual' in row and row.get('status')=='PASS',i+' missing or failed actual')
    need(row.get('negative',False) is t['negative'] and exact(row.get('expected',...),t['expected']),i+' negative/expectation')
    rc=row.get('exit',row.get('process_exit',0))
    need(type(rc) is int and rc==t['expected_exit'],i+' exit')
    old_value(i,t,row['actual'])
def check_core():
    locked()
    cli=cmd111.check_cmd()
    pairs=validate_user()
    prev=read(P/'previous.json.gz')
    seen=set()
    for k,name,script,args in [('api','api','options',[]),('user','core_one','core',['user','isolation']),('isolation','core_one','core',['user','isolation']),('trace','damage','damage',['resume','trace']),('resume','damage','damage',['resume','trace'])]:
        producer=process(name,'tests/'+script+'.py',args)
        for row in read(D/(k+'_cases.json')):
            i=row['criterion']+'/core.'+row['id'];need(i not in seen,'duplicate '+i);seen.add(i)
            checked(i,row,prev[i])
            if '_cli_' in row['id']:
                r=process(row['id'],'run.py',cli[row['id']][5:],code=prev[i]['expected_exit'])
                need(producer['start_ns']<=r['start_ns']<r['end_ns']<=producer['end_ns'] and row['actual']==r['stderr'],i+' wrong subprocess')
    need(seen=={i for i in prev if '/core.' in i},'missing core case')
    return pairs

