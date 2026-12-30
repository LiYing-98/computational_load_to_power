"""Half-open execution intervals. Ownership is checked against the physical inventory."""
import hashlib,json,math
from datetime import datetime,timedelta
from decimal import Decimal,InvalidOperation,localcontext
from itertools import pairwise
from pathlib import Path
from functools import lru_cache

N=Path(__file__).resolve().parents[1]
ROOT=N.parents[2]
KEYS=('site_id','facility_id','layout_version')
RULES=dict(joint='JP-1.2',reference='S8R2.1',ratio='raw_ratio_v2',cooling='cooling21/2.1.2',training='Step7 revision + S01 F',formal=False)
def need(ok,msg):
    if not ok: raise ValueError(msg)
def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,allow_nan=False,separators=(',',':')).encode()).hexdigest()
def read(p):
    def unique(items):
        need(len(items)==len(dict(items)),'duplicate JSON key')
        return dict(items)
    return json.loads(Path(p).read_text('utf-8-sig'),object_pairs_hook=unique)
def save(p,data):
    p=Path(p)
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(data,ensure_ascii=False,allow_nan=False,indent=1)+'\n',encoding='utf8')
def stamp(t):
    d=datetime.fromisoformat(t)
    need(d.utcoffset()==timedelta(hours=8) and d.isoformat(timespec='seconds')==t,'clock +08:00 integral second: '+t)
    return int(d.timestamp())
def iso(t): return datetime.fromtimestamp(t,datetime.fromisoformat('2000-01-01T00:00:00+08:00').tzinfo).isoformat()
def active(rows,t): return [r for r in rows if r['start']<=t<r['end']]
def num(v,name,positive=False):
    need(type(v) in (int,float) and math.isfinite(v) and (v>0 if positive else v>=0),name)
    return v
def ratio(row):
    unit=row['unit']
    need(unit in ('fraction','percent'),'rho unit')
    with localcontext() as ctx:
        ctx.prec=128
        try:
            vals=[Decimal(str(row[k])) for k in ('rho_exec','rho_online_exec','rho_batch_exec')]
            if any(not x.is_finite() or len(x.as_tuple().digits)>100 or x<0 or x>(100 if unit=='percent' else 1) for x in vals):
                raise ValueError('rho range')
            a,b,c=vals
            need(a==b+c,'rho_exec != online + batch')
            v=a/(100 if unit=='percent' else 1)
            f=float(v)
            need((f==1)==(v==1) and (f==0)==(v==0),'rho endpoint precision: use representable input')
            return f
        except InvalidOperation as e: raise ValueError('rho format') from e
def check_slot(hosts,key):
    h,i=key
    need(h in hosts and type(i)==int and 0<=i<hosts[h]['cards'],f'host/slot {key}')
def limit(h,i):
    raw=h.get('limit_W')
    if type(raw)==list: raw=raw[i]
    if raw is not None: return raw,'actual_limit'
    return h.get('gpu_tdp_W'),'TDP' if h.get('gpu_tdp_W') is not None else 'unresolved'
def signature(host):
    return {k:host[k] for k in ('gpu_model','cpu_model','cards','cpu_tdps_W','hardware_id')}
def same_assignment(c,key,slots,t):
    records=active(c['bindings'].get(key,[]),t)
    need(len(records)==1 and sorted(records[0]['slots'])==sorted(slots),'layout binding '+key+' '+t)

def profile(c,h,state,t):
    host=c['hosts'][h]
    if state not in ('training','inference'): return {}
    key=host.get('profile')
    matched=[x for x in c.get('catalog',[]) if x['key']==key and x['hardware']==signature(host)
             and x['state']==state and x['start']<=t<x['end'] and x['boundary']=='host_AC']
    need(len(matched)<=1,'ambiguous profile '+h)
    manual=host.get('power')
    need(not(manual and matched) or host.get('override') is True,'manual + catalog require override '+h)
    q=dict(manual or (matched[0] if matched else {}))
    if not q: return dict(source='unresolved',status='no_match',profile=key)
    need(q.get('source') and q.get('boundary')=='host_AC','power source or boundary '+h)
    q['status']='override' if manual and matched else 'manual' if manual else 'catalog'
    for k in ('C_W','R_W','B_W','Rp_W','Cp_W'):
        if k in q: num(q[k],h+'/'+k)
    path=q.get('path')
    need(path in ('direct','split'),'explicit path '+h)
    need(not(set(q)&({'C_W','R_W'} if state=='training' else {'Cp_W','Rp_W','borrow'})),'wrong component domain '+h)
    if 'borrow' in q:
        need('Rp_W' not in q and path=='split','Rp and borrow exclusive')
        donor=c['donors'].get(q['borrow'])
        need(donor and donor['hardware']==signature(host) and donor['state']=='active' and donor.get('source'),'donor mismatch '+h)
        mismatch=donor['boundary']!='host_AC_minus_G_Cp'
        need(not mismatch or (q.get('allow_engineering') is True and q.get('difference')),'donor boundary '+h)
        q.update(Rp_W=num(donor['R_W'],'donor R'),donor=donor,target=h,unverified=True)
    if path=='direct' and 'B_W' in q and state=='inference' and 'C_W' in q and 'R_W' in q:
        need(math.isclose(q['B_W'],q['C_W']+q['R_W'],rel_tol=1e-9,abs_tol=1e-6),'B conflicts with split '+h)
    return q

def frame(c,s,t):
    hosts=c['hosts']
    states=active(s['states'],t)
    st={r['host_id']:r['state'] for r in states}
    need(set(st)==set(hosts) and len(states)==len(st),'missing or overlapping host state '+t)
    owner={}
    def put(slot,role,identity):
        check_slot(hosts,slot)
        h,i=slot
        need(st[h]==role if role!='bare' else st[h] in ('training','inference'),'state collision '+str(slot))
        need((h,i) not in owner,'slot collision '+str(slot))
        owner[h,i]=(role,identity)
    jobs=active(s['jobs'],t)
    for j in jobs:
        need(type(j['N'])==int and j['N']>0 and len(j['slots'])==j['N'],'job N/slots '+j['job_id'])
        for slot in j['slots']: put(slot,'training',j['job_id'])
        same_assignment(c,'job/'+j['job_id'],j['slots'],t)
    loads=active(s['loads'],t)
    need(len(loads)==len({r['group'] for r in loads}),'load overlap')
    instances=set()
    for row in loads:
        need(row['group'] in c['deployments'],'unknown group '+row['group'])
        dep=c['deployments'][row['group']]
        ratio(row)
        need(set(dep['instances'])==set(row['instances']) and len(row['instances'])>0,'instance identity')
        f=dep['features']
        for key,slots in row['instances'].items():
            need(isinstance(key,str) and key.strip(),'instance identity')
            need(key not in instances,'duplicate instance '+key)
            instances.add(key)
            need(len(slots)==dep['cards'] and dep['cards']==f.get('x_hardware_num_gpus',dep['cards']),'instance cards '+key)
            for slot in slots:
                put(slot,'inference',key)
                h=hosts[slot[0]]
                need(h['gpu_model']==f.get('x_hardware_gpu_model',h['gpu_model']),'GPU mismatch '+key)
                if h.get('gpu_tdp_W') and f.get('x_hardware_rated_power_w'):
                    need(h['gpu_tdp_W']==f['x_hardware_rated_power_w'],'rated power conflict '+key)
            same_assignment(c,'instance/'+key,slots,t)
    for r in active(s['bare'],t):
        need(r.get('state','bare') in ('bare','inactive','resident'),'nonrun state')
        put([r['host_id'],r['slot']],'bare',r.get('state','bare'))
    for h,v in hosts.items():
        need(st[h] in ('training','inference','idle','standby','off'),'host state '+h)
        if st[h] in ('training','inference'):
            need(all((h,i) in owner for i in range(v['cards'])),'missing active slot '+h)
    return st,loads,jobs,{h:profile(c,h,x,t) for h,x in st.items()},owner

def intervals(c,s,weather=(),actions=(),windows=True):
    a,b=stamp(s['start']),stamp(s['end'])
    need(a<b,'report time')
    points={a,b}
    if windows: points.update(range((a//900+1)*900,b,900))
    for rows in [s[k] for k in ('jobs','states','loads','bare')]+[weather,actions,c.get('catalog',[])]+list(c['bindings'].values()):
        for row in rows:
            l,r=stamp(row['start']),stamp(row['end'])
            need(l<r,'empty interval')
            if 'duration_s' in row: need(type(row['duration_s']) is int and row['duration_s']==r-l,'duration_s')
            points.update(v for v in (l,r) if a<v<b)
    for ts in s.get('cuts',[]):
        u=stamp(ts)
        if a<u<b: points.add(u)
    return [(iso(l),iso(r),r-l) for l,r in pairwise(sorted(points))]

def validate_config(config,schedule):
    c,s=config,schedule
    site=c['site']
    for k in KEYS: need(site[k] and site[k]==s['meta'][k],'site mismatch '+k)
    need(s['meta']['timezone']=='Asia/Shanghai' and site['timezone']==site['spec']['timezone']=='+08:00','timezone')
    need(s['meta']['schema_version']=='JP-annual-1.0','schema_version')
    need(s['meta']['policy_version']=='JP-rho-1','policy_version')
    from .facility import validate
    need(s['meta']['business_version'] and s['meta']['mode']=='planning','business mode/version')
    need(site['n_hosts']==len(c['hosts']) and site['n_cards']==sum(h['cards'] for h in c['hosts'].values()),'site inventory mismatch')
    need(site['strategy'] in ('capacity','fixed') and site['spec']['site_id']==site['site_id'],'thermal site/strategy')
    validate(site,s['start'])
    for k in ('eta_IT','eta_nonIT'): need(num(site[k],k,True)<=1,k)
    for h,v in c['hosts'].items():
        need(v.get('host_id',h)==h,'host_id mismatch '+h)
        need(h and type(v['cards'])==int and v['cards']>0,'host cards '+h)
        for p in v['cpu_tdps_W']:
            if p is not None: num(p,h+' CPU TDP',True)
        if isinstance(v.get('limit_W'),list): need(len(v['limit_W'])==v['cards'],'limit size')
        if v.get('gpu_tdp_W') is not None: num(v['gpu_tdp_W'],'GPU TDP',True)
        for i in range(v['cards']):
            x,_=limit(v,i)
            if x is not None: num(x,'limit',True)
        for k,x in v.get('states_W',{}).items(): num(x,h+k)
        need(not v.get('states_W') or v.get('states_source'),'states source '+h)
    for key,dep in c['deployments'].items():
        need(all(isinstance(v,str) and v.strip() for v in dep['instances']),'instance identity')
        if dep.get('gpu_profile_id'):
            from .gpu import resolve
            features=resolve(dep)['features']
            for key_id in dep['instances']:
                for mapping in c['bindings'].get('instance/'+key_id,[]):
                    for h,i in mapping['slots']:
                        need(h in c['hosts'],'binding host')
                        rated=c['hosts'][h].get('gpu_tdp_W')
                        need(rated is None or rated==features.get('x_hardware_rated_power_w'),'rated power conflict '+key_id)
        need(key and dep['deployment_id'] and dep['service_id'] and len(set(dep['instances']))==len(dep['instances']),'deployment IDs')
    need(len(set(d['deployment_id'] for d in c['deployments'].values()))==len(c['deployments']),'deployment_id collision')
    seen={}
    for j in s['jobs']:
        key=j['job_id']
        origin=(j.get('actual_start',j['start']),j.get('actual_end',j['end']),j['N'],j['template'])
        need(key and stamp(origin[0])<=stamp(j['start'])<stamp(j['end'])<=stamp(origin[1]),'job actual times')
        need(seen.setdefault(key,origin)==origin,'job identity conflict')
    plan=intervals(c,s)
    unresolved=set()
    for t,_,_ in plan:
        st,loads,jobs,profiles,owner=frame(c,s,t)
        need(len(jobs)==len(set(x['job_id'] for x in jobs)),'duplicate job')
        unresolved.update(h for h,v in profiles.items() if v.get('status')=='no_match')
        for h,x in st.items():
            if not profiles[h] and x not in c['hosts'][h].get('states_W',{}): unresolved.add(h+'/'+x)
    return dict(physical_layout_valid=True,start=s['start'],end=s['end'],business_segments=len(plan),unresolved_hosts=sorted(unresolved),scope='structural; model availability via resolve_models')
def resolve_models(config,schedule):
    from . import gpu
    return {key:gpu.resolve(dep) for key,dep in config['deployments'].items()}
