"""Exercise revised host and inference controls. Run from REV via tests/host_run.py."""
from pathlib import Path
from copy import deepcopy
from itertools import product
from collections import Counter
import math,json,sys,hashlib,gzip,tempfile,os,csv
N=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(N.parents[2]))
from JointPower.step2.revision_1_1.src import hosts as h, profiles as pr, bridge as br, engine, plant
from JointPower.step2.revision_1_1 import resolve_bindings
from JointPower.step1.revision_1_3_2.src import train,gpu,catalog
from runner import read, save,sha
if not __debug__:raise RuntimeError('Assertions required')
OUT=N/'audit/host'
PARAM=N/'configs'
legacy=N/'audit/host_before'
rows=[]
def case(id,rule,ex,ob,ok,*,negative=False,layer='revision',**kw):
    assert ok,(id,ex,ob)
    assert id not in ids,id
    ids.add(id)
    rows.append(dict(id=id,criterion=rule,expected=ex,actual=ob,status='PASS',negative=negative,
                     layer=layer,command='python -B -X utf8 tests/host_parameters.py',**kw))
ids=set()
def reject(id,rule,why,func,**kw):
    try:func()
    except ValueError as err:
        actual=str(err)
        assert why in actual,(id,why,actual)
        case(id,rule,'reject: '+why,actual,True,negative=True,error=why,**kw)
    else:raise AssertionError(('accepted',id))
def close(x,y):return math.isclose(x,y,rel_tol=1e-9,abs_tol=1e-6)
def panel(name,key):
    return br.read(N/'audit'/name/(key+'.json.gz'))
def same(k,v,w):case(k,'R3.09',v,w,close(v,w))
def put(obj,p,value):
    *start,k=p.split('.')
    for s in start:obj=obj[s]
    if k.isnumeric():k=int(k)
    if value=='DROP':del obj[k]
    else:obj[k]=value
def mutate(x,changes):
    y=deepcopy(x)
    for k,v in changes.items():put(y,k,v)
    return y
def before():
    q=read(legacy/'profile_entry.json')
    p=read(legacy/'host_controls.json')
    for k,token in [('omit_cap','missing host parameter limit_W'),('Qwen_auto_precision',gpu.PREC)]:
        case('old.'+k,'R2.05' if k=='omit_cap' else 'R3.06',token,q[k],token in q[k]['message'],layer='old_reproduction')
    for key in ('typo_cap','typo_state','misplaced_Rp_W'):
        event=p['events'][key]
        case('old.'+key,'R3.02','accepted without effect',event,event['status']=='accepted' and event['delta_server_W']==0,layer='old_reproduction')
    s=p['stress'];v=[s[i]['single_gpu_W']['128'] for i in (0,3)]
    case('old.base','R2.03','base reads injected 0.9',v,close(v[0]*.9,v[1]),layer='old_ast_isolation')
    case('old.disabled','R2.03','disabled method still runs',s[-1],s[-1]['status']=='accepted' and s[-1]['factor']==1.1,layer='old_ast_isolation')

def stress(tmp):
    x=read(PARAM/'stress.json');fp=tmp/'test.json'
    def trial(z,tier='low'):
        save(fp,z)
        return h.stress(fp,tier)
    expected={'version':'JP2-stress-1','method':'upper only','low':.9,'high':1.1,'only_above':max(train.BANDS['B0'])}
    assert x==expected and h.UPPER==64
    for k,v in x.items():
        test='H4.stress.'+k+'.'
        change=dict(low=.95,high=1.05,version='v2',method='disabled',only_above=63)[k]
        for tag,y in [('base',v),('change',change),('omit','DROP'),('invalid',False)]:
            z=mutate(x,{k:y})
            if tag=='base' or tag=='change' and k in ('low','high'):
                chosen='high' if k=='high' else 'low'
                r=trial(z,chosen)
                t=h.table(h.read('C'),[128]);pr.train_profile(t,r[chosen],r['only_above'])
                actual=dict(factor=t[128]['factor'],adopted=r[k],pre_W=t[128]['scenario_pre_W'])
                case(test+tag,'R2.03',y,actual,r[k]==y and close(actual['pre_W'],t[128]['precap_W']*z[chosen]),request=z)
            else:reject(test+tag,'R2.03','stress.'+k,lambda:trial(z),request=z)
    for i,(key,val) in enumerate([('base',.9),('restart',1),('low',0),('high',-1),('high',2),('low',1.1),('method','fake')]):
        z={**x,key:val};reject('stress.bad.'+str(i),'R2.03','stress.'+key,lambda:trial(z),request=z)
    for j,num in enumerate((math.nan,math.inf,-math.inf)):
        reject('stress.finite.'+str(j),'R2.03','non-finite',lambda:trial({**x,'low':num}),request=repr(num))
    reject('stress.disabled','R2.03','stress tier',lambda:trial(x,'off'))
    for k in ('low','high'):
        design=trial(x,k)
        ns=sorted(set(train.BANDS['B0'])|{1,63,64,65,128,1024})
        t=h.table(h.read('A'),ns);pr.train_profile(t,design[k],design['only_above'])
        for n,r in t.items():
            factor=design[k] if n>max(train.BANDS['B0']) else 1
            expected=r['precap_W']*factor
            case('tier.'+k+'.'+str(n),'R2.04',dict(factor=factor,N=n,pre_W=expected,post_W=min(expected,750)),
                r,r['N']==n and (r['method']=='above')==(n>64) and r['factor']==factor and close(r['scenario_pre_W'],expected)
                and close(r['scenario_W'],min(expected,750)) and r['hosts_n']==math.ceil(n/8))
        guard=deepcopy(t);guard[128]['method']='exact'
        reject('tier.guard.'+k,'R2.04','training tier mismatch',lambda:pr.train_profile(guard,design[k],h.UPPER))

def hosts(tmp):
    raw=read(PARAM/'hosts_C.json'); b,C,P,cfg=br.data('C')
    file=tmp/'trial.json'
    current,counts=b.state(0)
    assert current=={'C1'} and counts['inactive']==3
    weather=plant.weather(C['site'],b.start,b.iso(3600))
    point=plant.bind(C['site'],b.start)
    th=plant.initial(C['site'],b.start)
    short=br.section(b,C,P,0,1)
    selection=br.jp.resolve_models(short['config'],short['schedule'])
    # Reuse this period's truly evaluated unbounded prediction only when inputs match.
    _,receipts,groups,calls=pr.estimate(b,C,cfg,selection,1)
    save(OUT/'first_calls.json',dict(groups=groups,calls=calls,receipts=receipts))
    def readhost(x):
        save(file,x)
        return h.read(file)
    def probe(x,rebind=True):
        p=readhost(x)
        cc=h.bind(p,b.hosts)
        r=h.rates(p);tab=h.table(p,[5],b)
        pr.train_profile(tab,1.,h.UPPER)
        a=[0.]*4
        for row in receipts:
            for slots in b.instances[row['group']].values():
                pairs=[br.jp.limit(cc['hosts'][i],s) for i,s in slots]
                z=gpu._physical(dict(precap_W=row['precap_W']),slots,pairs)
                for i,v in enumerate((z['used_W'],row['precap_W'],z['capped_cards'],row['model_W'])):a[i]+=v
        event,_,_=engine.dispatch(b,C,r,weather,tab,[a],current,0,900,counts,point,th)
        token={k:tab[5][k] for k in ('method','lower_cards','upper_cards','card_W','precap_W','used_W','Cp_W','cpu_ratio','gpu_ratio','limit_source','limit_W')}
        expected=(a[0]+min(token['precap_W'],r['limit_W'])*5+token['Cp_W']*2+2*(r['C_W']+r['R_W']+r['Rp_W'])+3*r['inactive']+r['standby'])/1000
        assert close(event['server_kW'],expected)
        return dict(rates=r,training=token,counts=counts,sample={k:v for k,v in event.items() if k.endswith('_kW') or k.endswith('_s')})
    base=probe(raw)
    def m(**changes):return mutate(raw,changes)
    def delta(r,key='server'):return (r['sample'][key+'_kW']-base['sample'][key+'_kW'])*1000
    # Preserve the same actual schedule. CPU, donor, limit and state perturbations affect only the bound inputs.
    for tag,v,kind in [('omit','DROP','omitted'),('null',None,'null'),('explicit',1000,'explicit'),('lower',650,'explicit')]:
        r=probe(m(limit_W=v));w=650 if tag=='lower' else 1000
        d=-1300 if w==650 else 1950.730
        case('cap.'+tag,'R2.05',dict(origin=kind,limit_W=w,delta_W_rounded_3=d),dict(**r,delta_W=delta(r)),
             r['rates']['limit_origin']==kind and r['rates']['limit_W']==w and abs(delta(r)-d)<.00051
             and (w!=650 or r['sample']['infer_capped_s']+r['sample']['train_capped_s']==13*900))
    alt=probe(m(gpu_tdp_W=850,limit_W=None))
    step=h.ledger(readhost(m(gpu_tdp_W=850,limit_W=None)),cfg,C,selection,b,900)
    mismatches=[x for x in step if x.get('mismatch')]
    case('cap.proxy','R3.08','physical 850, proxy 1000, acknowledged for three groups',dict(result=alt,mismatches=mismatches),
        len(mismatches)==3 and all(x['target_W']==850 and x['reference_W']==1000 for x in mismatches) and alt['rates']['limit_W']==850)
    alternate=deepcopy(cfg);alternate['profiles']['P0399']['hardware_mode']='same_rated'
    reject('cap.direct','R3.08','same_rated requires',lambda:h.deployment(alternate,cfg['groups']['Mixed'],'Mixed',readhost(m(gpu_tdp_W=850)),2))
    for gp,cp in product(('keep','ratio'),repeat=2):
        z=m(gpu_tdp_W=900,cpu_tdps_W=[300,300],**{'training.gpu_policy':gp,'training.cpu_policy':cp})
        r=probe(z);u=r['training']
        eg=1. if gp=='keep' else 900/700; ec=1. if cp=='keep' else 600/720
        case('migration.'+gp+'.'+cp,'R3.09',dict(gpu_multiplier=eg,cpu_multiplier=ec),r,
             close(u['precap_W'],u['card_W']*eg) and close(u['Cp_W'],train.CPU['B0']['W']*ec)
             and close(u['used_W'],min(u['precap_W'],750)))
    for key in ('gpu','cpu'):
        src='training.source_'+('gpu_tdp_W' if key=='gpu' else 'cpu_tdps_W')
        z=mutate(raw,{src:'DROP'})
        reject('missing.'+key+'.ratio','R3.09',src,lambda:probe(z))
        z['training'][key+'_policy']='keep'
        r=probe(z)
        case('missing.'+key+'.keep','R3.09','no source TDP used',r,r['training'][key+'_ratio']==1.)
    reject('missing.target','R2.05','independently of limit_W',lambda:probe(m(gpu_tdp_W=None)))
    reject('missing.both','R2.05','required for missing limit_W',lambda:probe(m(gpu_tdp_W=None,limit_W=None)))
    keep=probe(m(gpu_tdp_W=None,**{'training.gpu_policy':'keep'}))
    case('missing.target.keep','R2.05','explicit limit without GPU transfer',keep,keep['rates']['limit_W']==750)
    for name,changes,expected in [('R',{'inference.R_W':250},400),('C',{'inference.C_W':250},100),
       ('standby',{'states_W.standby':180},10),('inactive',{'states_W.inactive':70},30),
       ('bare',{'states_W.bare':90},0),('idle',{'states_W.idle':370},0),('off',{'states_W.off':100},0),('cpu_name',{'cpu_model':'alternative_label'},0)]:
        r=probe(mutate(raw,changes))
        case('changed.'+name,'R3.10' if name in ('C','R') else 'R3.09' if name=='cpu_name' else 'R3.11',expected,
            dict(**r,delta_W=delta(r),train_R_W=delta(r,'train_residual'),infer_R_W=delta(r,'infer_residual')),
            close(delta(r),expected) and (name!='R' or close(delta(r,'train_residual'),200) and close(delta(r,'infer_residual'),200)),request=changes)
    # Controlled isolated state vectors never overwrite operational or business data.
    for st in ('standby','idle','off','bare','inactive'):
        p=readhost(mutate(raw,{'states_W.bare':40,'states_W.inactive':70,'states_W.off':13}))
        r=h.rates(p);tab=h.table(p,[5],b);pr.train_profile(tab,1.,h.UPPER)
        c=dict(counts)
        if st in ('bare','inactive'):
            c.update(bare=3 if st=='bare' else 0,inactive=3 if st=='inactive' else 0)
            k='bare_kW';n=3
        else:
            c.update(idle=0,standby=0,off=0);c[st]=1;k='whole_kW';n=1
        energy=pr.estimate(b,C,cfg,selection,1)[0]
        ev=engine.dispatch(b,C,r,weather,tab,energy,current,0,900,c,point,th)[0]
        case('isolate.'+st,'R3.11',r[st]*n,dict(counts=c,event_W=ev[k]*1000,state_W=r[st],occupied_s=n*900,field=k),
             close(ev[k]*1000,r[st]*n) and ev[st+'_s']==n*900,layer='isolated dispatch')
    for n,v in enumerate([0,-5,False,'600 kW',[500,600,700,800],math.nan,math.inf,-math.inf]):
        reject('limit.invalid.'+str(n),'R2.05','non-finite' if n>=5 else 'hardware.limit_W',lambda:readhost(m(limit_W=v)),request=repr(v))
    for path,v in [('Rp_W',250),('limits_W',650),('states_W.stand_by',180),('residual.Rp_W',0),('training.Rp_W',0),('gpu_tdp_kW',.85)]:
        reject('host.extra.'+path,'R3.02','hardware.'+path,lambda:readhost(mutate(raw,{path:v})),request=v)
    for k,v,token in [('limit_W',[100]*4,'limit_W'),('training.template','SD','requires B0'),('training.gpu_policy','direct','keep or ratio'),
                      ('residual.donor','override','inference split'),('cpu_tdps_W',[360],'sockets'),
                      ('training.source_cpu_tdps_W',[360],'two source sockets')]:
        reject('host.unsupported.'+k,'R3.11' if 'sockets' not in token else 'R3.09',token,lambda:probe(mutate(raw,{k:v})),request=v)
    test_hosts(raw,probe,b)
    return base

def test_hosts(raw,probe,b):
    # Contract-only keys deliberately receive conflicting alternatives rather than fictitious supported values.
    fixed={'version':'v2','source':'observed','formal':True,'residual.donor':'other',
           'training.template':'SD'}
    change={'gpu_model':'H100','cpu_model':'EPYC_scenario','cooling':'liquid','cards':8,'gpu_tdp_W':900,
            'limit_W':650,'cpu_tdps_W.0':300,'cpu_tdps_W.1':300,'sockets_placeholder':True,
            'training.gpu_policy':'keep','training.cpu_policy':'keep','training.source_gpu_tdp_W':800,
            'training.source_cpu_tdps_W.0':400,'training.source_cpu_tdps_W.1':400,
            'inference.R_W':250,'inference.C_W':250,'platform':'planning_host',
            'business_version':'changed'}
    original=dict(h.leaves(raw))
    for k,old in original.items():
        changevalue=fixed.get(k,change.get(k,old+' revised' if isinstance(old,str) else old+10))
        for tag,value in [('base',old),('change',changevalue),('omit','DROP'),('invalid','' if isinstance(old,str) else 'bad' if type(old)==bool else False)]:
            key='H4.hardware.'+k+'.'+tag
            sample=mutate(raw,{k:value})
            # Changes to a resource dimension use a matched controlled inventory. Actual C never changes.
            def evaluate():
                if tag=='change' and k in ('cooling','cards','sockets_placeholder','business_version'):
                    if k in ('sockets_placeholder','business_version'):
                        p=h.normalize(sample)
                        return h.table(p,[5],b)
                    inv=deepcopy(b.hosts)
                    for rr in inv.values():
                        if k=='cooling':rr[k]=value
                        if k=='cards':rr['installed_gpus']=str(value)
                    pp=h.normalize(sample);hw=h.bind(pp,inv)['hosts']
                    return dict(sample=hw['H01'],rated=h.rates(pp),t=h.table(pp,[5])[5],changed_inventory_dimension=k)
                return probe(sample)
            allow=tag=='base' or tag=='change' and k not in {*fixed,'sockets_placeholder','business_version'} or tag=='omit' and k in ('limit_W','limit_basis')
            if allow:
                z=evaluate()
                norm=h.normalize(sample); normval=dict(h.leaves(norm)).get(k)
                expected=value if tag!='omit' else None
                ok=normval==expected if k!='limit_basis' else norm['limit_note']==expected
                case(key,'R1.03',expected,dict(normalized=normval,**z),ok,request={k:value})
            else:
                token=k
                if tag=='omit' and k.startswith('cpu_tdps_W.'):token='sockets'
                if tag=='omit' and k.startswith('training.source_cpu_tdps_W.'):token='source_cpu_tdps_W'
                if tag=='change' and k=='training.template':token='B0'
                reject(key,'R1.03',token,evaluate,request={k:value})

def static(cfg,P,g):
    choice=cfg['groups'][g]
    cards=2 if g=='Mixed' else 8
    d=h.deployment(cfg,choice,g,P,cards)
    x=dict(d,L=choice['L'],B=choice['B'],reuse={gpu.GPU:P['gpu_model'],gpu.NG:cards})
    a=gpu.resolve(x)
    return x,a

def test_profiles():
    cfgs={k:read(PARAM/(k+'.json')) for k in 'ABCD'}
    all_paths={};n=0
    panels={}
    for c,cfg in cfgs.items():
        P=h.read(c)
        name=next(iter(cfg['profiles']))
        row,base=h.source_row(cfg,name)
        for k,actual in cfg['profiles'][name]['features'].items():
            test=f'{c}.{name}.{k}'
            case('cell.'+test,'R3.05',base[k],actual,base[k]==actual,
                 source=dict(path=h.REF,sha256=h.REF_SHA,paper_row_id=row,column=k))
            all_paths.setdefault(k,[]).append(f"{c}.json#profiles.{name}.features.{k}")
            n+=1
        g=next(iter(cfg['groups']))
        d=cfg['profiles'][name]
        model=h.deployment(cfg,cfg['groups'][g],g,P,d['cards'])
        a=gpu.resolve(dict(model,L=cfg['groups'][g]['L'],B=cfg['groups'][g]['B'],reuse={gpu.GPU:P['gpu_model'],gpu.NG:d['cards']}))
        summary=[]
        for combination in a['combinations']:
            L=combination['L'];B=combination['B'];req=sorted(set(gpu.COLS[L]+gpu.COLS[B]))
            missing=sorted(set(req)-set(a['values']))
            assert missing==combination['missing']
            summary.append(dict(combination,required=req,derived=[k for k in req if k in a['ledger'] and a['ledger'][k]['source']!='supplied'],
                                actual_call=False,scope='static only; actual joint choices in forecast directories'))
        count=sum(x['static_ready'] for x in summary);expect=30 if c in 'AB' else 15
        case('static.'+c,'R3.07',expect,count,count==expect and len(summary)==36 and all(x['weights_ready'] for x in summary),
             evidence='audit/host/combinations.json.gz#'+c)
        panels[c]=summary
    assert n==72
    br.save(OUT/'combinations.json.gz',panels)
    save(OUT/'profile_paths.json',all_paths)
    # All legal alternatives are synthetic pre-run design probes. Joint layer fixtures adjust depth with layer counts.
    C,A=cfgs['C'],cfgs['A']
    cfeatures=C['profiles']['P0399']['features']
    changes={
        'diag_architecture_class':'MoE',gpu.PREC:'fp8',gpu.T:71,gpu.A:65,gpu.C:64,gpu.TP:1,gpu.DP:2,gpu.EP:2,
        'x_workload_max_output_tokens':2048,'x_model_attention_variant':'mla','x_model_mlp_structure':'non_gated',
        'x_model_num_layers':95,'x_model_hidden_size':5120,'x_model_intermediate_size':13568,'x_model_head_dim':96,
        'x_model_context_length':131072,'x_model_num_attention_heads':48,'x_model_num_key_value_heads':8,
        'x_model_dense_layer_count':1,'x_model_moe_layer_count':93,
        **{gpu.TOK+k:v for k,v in dict(mean=225,p50=190,p90=350,p95=435,min=49,max=2778,std=216).items()}}
    assert changes.keys()==all_paths.keys(),(changes.keys()-all_paths.keys(),all_paths.keys()-changes.keys())
    for k in all_paths:
        c='C' if k in cfeatures and k!='x_workload_max_output_tokens' else 'A'
        cfg=cfgs[c];g=next(iter(cfg['groups']));name=next(iter(cfg['profiles']))
        original=cfg['profiles'][name]['features'][k]
        for tag,v in [('base',original),('change',changes[k]),('omit','DROP'),('invalid',False)]:
            test='H4.profiles.features.'+k+'.'+tag
            z=deepcopy(cfg);ff=z['profiles'][name]['features']
            put(ff,k,v)
            if tag=='change':
                if k=='x_model_num_layers':ff['x_model_moe_layer_count']=95
                if k in ('x_model_dense_layer_count','x_model_moe_layer_count'):ff.update(x_model_dense_layer_count=1,x_model_moe_layer_count=93)
                if k==gpu.DP:ff[gpu.TP]=1
            def apply():return static(z,h.read(c),g)
            if tag=='invalid':
                reject(test,'R1.03',k,apply,request={k:v});continue
            x,q=apply()
            active=[level for level in gpu.COLS if k in gpu.COLS[level] and q['levels'][level]['static_ready']]
            used=[level for level in active if k in gpu._validate(q['values'],level)]
            observed=q['values'].get(k)
            act=dict(value=observed,available=q['available'],projection=used,missing=q['missing'],levels_ready=sum(x['static_ready'] for x in q['combinations']),
                     projected_sha=gpu.signature(q['values']),provenance=q['ledger'].get(k))
            if tag in ('base','change'):
                assert used and x['L'] in used or used and x['B'] in used,(test,used)
                slots=[('host',i) for i in range(x['cards'])]
                act['expert']=gpu.predict(x,.5,physical=(slots,[(750,'actual_limit')]*len(slots)))
                assert act['expert']['reference_input_sha256']==gpu.signature(gpu._validate(q['values'],x['L']))
                assert act['expert']['ratio_input_sha256']==gpu.signature([.5,gpu._validate(q['values'],x['B'])])
            expected=None if tag=='omit' else v
            case(test,'R1.03',expected,act,observed==expected and used==active,request={k:v},coverage=all_paths[k])


def inference(tmp):
    cfg=read(PARAM/'C.json')
    for key in ('site','hardware'):
        fp=tmp/cfg[key];fp.write_bytes((PARAM/cfg[key]).read_bytes())
    td=tmp/'synthetic-test.json'
    def query(z):
        save(td,z)
        return resolve_bindings(None,td)
    qwen=deepcopy(cfg)
    p=qwen['profiles']['P0399']
    p['features']={k:v for k,v in p['features'].items() if k.startswith(('x_deployment_','x_workload_'))}
    reg=dict(model_id='Qwen/Qwen3-14B',config_revision='40c069824f4251a91eefaf281ebe4c544efd3e18',adopt_benchmark=True,
             basis='S8 exact model registry adopted for one static synthetic check only')
    p['context']=dict(model_profile=reg)
    cache={}
    pref='profiles.P0399.'
    def apply(z):
        key=gpu.signature(z)
        if key not in cache:cache[key]=query(z)['Mixed']
        return cache[key]
    for tag,v in [('auto','DROP'),('alias','BF16'),('explicit','bfloat16'),('conflict','FP16')]:
        z=deepcopy(qwen)
        if v!='DROP':z['profiles']['P0399']['features'][gpu.PREC]=v
        if tag=='conflict':
            reject('qwen.'+tag,'R3.06','conflict '+gpu.PREC,lambda:apply(z),request=v)
            continue
        a=apply(z)
        fmt=a['values'][gpu.PREC]
        d,r=static(z,h.read('C'),'Mixed')
        receipt=gpu.predict(d,.5,physical=([('H03',0),('H03',1)],[(750,'actual_limit')]*2))
        obs=dict(ready=a['readiness']['instance_metering_ready'],precision=fmt,
            transfer=a['ledger'][gpu.PREC],model=a['auxiliary']['model_profile'],prediction=receipt)
        case('qwen.'+tag,'R3.06','L1+B3 ready with bfloat16',obs,obs['ready'] and fmt=='bfloat16'
             and a['values'][gpu.T]==14 and receipt['L']=='L1' and receipt['B']=='B3' and receipt['rho']==.5,request=v)
    pair={'model_id':'Qwen/Qwen3-8B','config_revision':'b968826d9c46dd6066d109eabc6255188de91218'}
    nextcfg=deepcopy(qwen)
    nextcfg['profiles']['P0399']['context']['model_profile'].update(pair)
    for z,entry,layers,params in [(qwen,reg,40,14),(nextcfg,pair,36,8)]:
        a=apply(z)
        rec=a['auxiliary']['model_profile']
        obs=dict(receipt=rec,ready=a['available'],layers=a['values']['x_model_num_layers'],params_B=a['values'][gpu.T],precision=a['values'][gpu.PREC])
        assert obs['ready'] and obs['precision']=='bfloat16' and obs['params_B']==params and obs['layers']==layers
        assert all(rec[k]==entry[k] for k in pair)
        if z is nextcfg:
            for k in pair:case('joint.'+k+'.change','R3.06',pair[k],obs,rec[k]==pair[k],request=pair)
    for k,v in reg.items():
        path='context.model_profile.'+k
        for tag,val in [('base',v),('change',False if k=='adopt_benchmark' else v+'-updated'),('omit','DROP'),('invalid',7)]:
            key='H4.profiles.'+path+'.'+tag
            z=mutate(qwen,{pref+path:val})
            if tag=='base' or tag=='change' and k=='basis':
                a=apply(z);rec=a['auxiliary']['model_profile']
                case(key,'R3.06',val,dict(receipt=rec,ready=a['available']),a['available'] and rec[k]==val)
            elif tag in ('change','omit') and k=='adopt_benchmark':
                a=apply(z)
                case(key,'R3.06','not ready: no precision supplied without consent',dict(missing=a['missing'],ready=a['available']),
                     not a['available'] and gpu.PREC not in a['values'] and gpu.PREC in a['missing'])
            else:
                why='adopt_benchmark' if k in ('basis','adopt_benchmark') else ('model_id/config_revision' if tag=='invalid' else 'version/status')
                reject(key,'R3.06',why,lambda:apply(z),request=val)
    p0=cfg['profiles']['P0399']
    for k,v,alternative,wrong in [('cards',2,4,True),('gpu_profile_id',p0['gpu_profile_id'],'no_matching_profile',False),
               ('source_row','P0399','P0010','unknown'),('hardware_mode','reference_proxy','same_rated','direct')]:
        for tag,val in [('base',v),('change',alternative),('omit','DROP'),('invalid',wrong)]:
            key='H4.profiles.'+k+'.'+tag
            z=deepcopy(cfg)
            if val=='DROP':z['profiles']['P0399'].pop(k,None)
            else:z['profiles']['P0399'][k]=val
            if tag=='base' or k in ('source_row','hardware_mode') and tag!='invalid':
                a=apply(z)
                adopted=h.source_row(z,'P0399')[0] if k=='source_row' else z['profiles']['P0399'].get(k,'reference_proxy')
                expected=v if tag=='omit' else val
                case(key,'R1.03',expected,dict(adopted=adopted,static=a['available']),adopted==expected and a['available'])
            else:
                reason='instance width' if k=='cards' else k
                reject(key,'R1.03',reason,lambda:apply(z),request=val)
    for level in ('L','B'):
        bad=mutate(cfg,{pref+level:cfg['groups']['Mixed'][level]})
        reject('wrong.profile.'+level,'R3.02','L/B permitted only',lambda:apply(bad))
    for k in ('bogus',gpu.C):
        bad=mutate(cfg,{'groups.Mixed.'+k:64})
        reject('wrong.group.'+k,'R3.02',k,lambda:apply(bad))
    for k in ('bogus','x_p5_max_num_seqs_per_gpu'):
        bad=mutate(cfg,{pref+'features.'+k:31})
        reject('wrong.feature.'+k,'R3.01',k,lambda:apply(bad))
    baseline=deepcopy(cfg);common=mutate(cfg,{pref+'features.'+gpu.C:64})
    local=deepcopy(cfg)
    local['profiles']['copy']=dict(common['profiles']['P0399'],source_row='P0399')
    local['groups']['Mixed']['profile']='copy'
    seen={}
    for tag,z in [('base',baseline),('common',common),('single',local),('reopen',baseline)]:
        a=query(z)
        b,C,P,active=br.data(td)
        log=h.ledger(P,active,C,a,b,900)
        info=[]
        for g,q in a.items():
            obj=C['deployments'][g]
            limits=[(750,'actual_limit')]*2
            slots=next(iter(b.instances[g].values()))
            obj=dict(obj,reuse={gpu.GPU:P['gpu_model'],gpu.NG:2})
            row=gpu.predict(obj,.5,cache=seen,physical=(slots,limits))
            cell=next(x for x in log if x.get('group')==g and x['path'].endswith('.'+gpu.C))
            drv=next(x for x in log if x.get('group')==g and x['path'].endswith('.x_p5_max_num_seqs_per_gpu'))
            expected=32 if tag=='common' or tag=='single' and g=='Mixed' else 64
            expect_k=.959927975 if expected==32 else .960649637
            assert cell['original']==128 and cell['effective']==2*expected and cell['override']==(expected==32)
            assert drv['effective']==expected and gpu.C in drv['dependencies']
            assert close(row['k_raw'],expect_k) and q['values']['x_p5_max_num_seqs_per_gpu']==expected
            if tag in ('common','base'):assert not row['cache_hit']
            if tag=='reopen' or tag=='single' and g!='Mixed':assert row['cache_hit']
            info.append(dict(expected=expected,group=g,source=cell,derived=drv,receipt=row))
        case('concurrency.'+tag,'R3.05','only modified deployment changes; source 128 retained',info,len(info)==3)
    assert read(PARAM/'C.json')==baseline

def multi():
    for key,expected in [('multi_cpu_explicit',240),('multi_cpu_unknown',None)]:
        x=read(br.O/'cases'/(key+'.json'))
        y=br.jp.simulate_period(**x)
        r=y['segments'][0]['hosts'][0]
        case('joint.'+key,'R3.11',expected,dict(host=r,summary=y['summary']),r['C_W']==expected and len(r['cpu_resolution']['jobs'])==2
            and r['R_W']==150 and (y['summary']['server_kWh'] is None)==(expected is None),layer='JP132 unit')
        br.save(OUT/(key+'.json.gz'),dict(input=x,reply=y))

def evidence():
    import host_choices_check as c
    import host_panels_check as p
    c.main(N/'audit/choices',False)
    p.main(OUT/'panels',False)
    ph=read(OUT/'panels/check.json')
    ch=read(N/'audit/choices/check.json')
    assert ph['status']==ch['status']=='PASS'
    def rejected(data,rule,prefix):
        for k,v in data.items():
            case(prefix+'.'+k,rule,v['expected_reason'],v['actual'],v['expected_reason'] in v['actual'],
                 negative=True,error=v['expected_reason'],request=v.get('specimen'),layer='JP132 / revision integration')
    tests=panel('choices','layers')
    for row,q in zip(tests['receipts'],tests['checks'],strict=True):
        for actual in row['points']:
            d=actual['actual'];L,B=row['L'],row['B']
            req=set(gpu.COLS[L]+gpu.COLS[B])
            case(f"model.{L}.{B}."+actual['load']['rho_exec'],'R3.07','verified individual vs raw batch, identity, physical card limits',dict(
                receipt=d,required=sorted(req),derived=sorted(k for k in req if q['ledger'][k]['source']!='supplied'),
                missing=q['missing_inputs'],available=q['readiness']['instance_metering_ready']),
                d['L']==L and d['B']==B and q['readiness']['instance_metering_ready'] and not q['missing_inputs'],layer='JP132 expert call')
    rejected(panel('choices','boundaries'),'R3.07','bounds')
    for title,rule in [('bindings','J03'),('precision','J04'),('ratios','J04')]:
        points=panel('choices',title)
        rejected(points['rejections'],rule,title)
        case('choice.'+title,rule,'independent verification with sealed inputs',ch['receipt_sha256'][title+'.json.gz'],
             sha(N/'audit/choices'/(title+'.json.gz'))==ch['receipt_sha256'][title+'.json.gz'],layer='offline independent')
    for title,rule in [('training','J06'),('physical','J05')]:
        rejected(panel('host/panels',title+'_reject'),rule,title+'.reject')
    cases=panel('host/panels','training')['calls']
    for i,v in enumerate(cases):
        r=v['receipt'];case('train.'+str(i),'J06','independent slot and band recomputation',
            dict(job=r['job_id'],method=r['method'],route=r['route'],cpu_domain=r['cpu_domain'],card_W=r['card_W'],slots=len(v['inputs']['job']['slots'])),
            r['N']==len(v['inputs']['job']['slots']) and r['method'] in ('above','below','exact','interpolation','direct'),
            evidence=f'audit/host/panels/training.json.gz#calls/{i}',layer='Step7 or S01 transfer')
    for k,r in panel('host/panels','physical').items():
        y=r['receipt']
        case('physical.'+k,'J05','all segments independently checked',dict(summary=y['summary'],events=len(y['segments'])),
            bool(y['segments']),layer='JP132 unit')
    case('same.limit','R7.04','same sum, different power',ph['physical'],ph['physical']['spread_W']<ph['physical']['equal_W'],layer='JP132 unit')
    for k,v in ph['physical']['tamper'].items():
        case('tamper.'+k,'J05','offline integrity rejected',v,bool(v),negative=True,error='independent component mismatch',layer='offline independent')
    deriv=panel('host/panels','derivatives')
    rejected(deriv['negative'],'J06','swap')
    for k,p in deriv['cases'].items():
        r=p['receipt']['summary']
        case('state.'+k,'R7.04' if k in ('no_training','empty','zero','withdraw') else 'J06',p['change'],r,
            r['duration_s']==(86400 if k in ('no_training','empty') else 900),layer='JP132 unit with C derivative')
    return dict(choices=ch,panels=ph)

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as d:
        before();stress(Path(d))
        hosts(Path(d));test_profiles();inference(Path(d));multi()
    summary=evidence()
    assert rows and all(r['status']=='PASS' for r in rows)
    r=dict(status='PASS',cases=rows,summary=summary,tests=len(rows),negatives=sum(x['negative'] for x in rows),
        counts=dict(Counter(x['criterion'] for x in rows)),input_hashes={p.relative_to(N).as_posix():sha(p) for p in
        [*[N/'src'/k for k in ['hosts.py','paramledger.py','guard.py','profiles.py','bridge.py','business.py','engine.py','plant.py','partial.py','windows.py']],
         *[N/'tests'/k for k in ('host_choices.py','host_panels.py','host_choices_check.py','host_panels_check.py','host_parameters.py')],
         *[PARAM/(stem+c+'.json') for c in 'ABCD' for stem in ('','hosts_','site_')],PARAM/'precision.json',PARAM/'stress.json',
         *sorted(legacy.glob('*.json'))]})
    save(OUT/'check.json',r)
    print(r['counts'],r['tests'],r['negatives'])
if __name__=='__main__':main()

