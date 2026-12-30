"""Half-open execution intervals. Ownership is checked against the physical inventory."""
import hashlib,json,math
from datetime import datetime,timedelta
from decimal import Decimal,InvalidOperation,Inexact,localcontext
from itertools import pairwise
from pathlib import Path


N=Path(__file__).resolve().parents[1]
ROOT=N.parents[2]
KEYS=('site_id','facility_id','layout_version')
RULES=dict(joint='JP-1.3.1',assignment='bidirectional-2',non_gpu='host-AC-2',checkpoint='JP131-state-1',reference='S8R2.1',ratio='raw_ratio_v2',cooling='cooling21/2.1.2',training='Step7 revision + S01 F',formal=False)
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
        ctx.traps[Inexact]=True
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
        except Inexact as e: raise ValueError('rho endpoint precision: decimal sum or scale inexact') from e
        except InvalidOperation as e: raise ValueError('rho format') from e
def check_slot(hosts,key,tag=''):
    need(isinstance(key,(tuple,list)) and len(key)==2, f'{tag} host/slot {key}')
    h,i=key
    need(type(h) is str and h in hosts and type(i)==int and 0<=i<hosts[h]['cards'],f'{tag} host/slot {key}')
def limit(h,i):
    raw=h.get('limit_W')
    if type(raw)==list: raw=raw[i]
    if raw is not None: return raw,'actual_limit'
    return h.get('gpu_tdp_W'),'TDP' if h.get('gpu_tdp_W') is not None else 'unresolved'
def signature(host):
    return {k:host[k] for k in ('gpu_model','cpu_model','cards','cpu_tdps_W','hardware_id')}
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
    need(type(q.get('source')) is str and q['source'].strip() and q.get('boundary')=='host_AC','power source or boundary '+h)
    q['status']='override' if manual and matched else 'manual' if manual else 'catalog'
    for k in ('C_W','R_W','B_W','Rp_W','Cp_W'):
        if k in q:
            num(q[k],f"host {h} {q.get('path')} {q['status']} {q['source']} {k}={q[k]} W must be finite, nonnegative and not boolean")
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
    check_non_gpu(h,state,q)
    return q

def check_non_gpu(h,state,q,cpu=None,origin=None):
    """Check evidence only. Never infer the missing term or switch accounting paths."""
    b=q.get('B_W')
    if b is None: return
    cx,ry=('Cp_W','Rp_W') if state=='training' else ('C_W','R_W')
    x=q.get(cx,cpu)
    y=q.get(ry)
    if x is None and y is None: return
    source=f"{q['status']} {q['source']}"
    xs=source if cx in q else origin
    ys=source if 'borrow' not in q else f"donor {q['borrow']} {q['donor']['source']} {q['donor']['boundary']}"
    prefix=(f"host {h} {state} {q['path']} {q['boundary']} B_W={b} W ({source}), "
            f"{cx}={x} W ({xs}), {ry}={y} W ({ys})")
    # Reject an incomplete but physically impossible decomposition as well.
    for name,v in ((cx,x),(ry,y)):
        if v is not None:
            num(v,prefix)
            need(b>=v or math.isclose(b,v,rel_tol=1e-9,abs_tol=1e-6),
                 f"B conflicts with split {prefix}, require B_W >= {name}, deficit={v-b} W")
    if x is not None and y is not None:
        need(math.isclose(b,x+y,rel_tol=1e-9,abs_tol=1e-6),
             f"B conflicts with split {prefix}, require B_W = {cx} + {ry}, difference={b-(x+y)} W")

def _weights(dep,key,count):
    table=dep.get('slot_weights',{})
    need(isinstance(table,dict),'slot_weights must map instance IDs to ordered weights')
    if key not in table: return None
    values=table[key]
    source=dep.get('weight_source')
    need(isinstance(source,str) and source.strip(),'weight_source is required for slot_weights')
    need(isinstance(values,(tuple,list)) and values and (count is None or len(values)==count),
         f'slot_weights length must match {count} registered slots')
    for x in values:
        num(x,'slot_weights must be finite nonnegative non-boolean values')
        need(x<=1+1e-12,'slot_weights sum cannot be 1')
    need(abs(math.fsum(values)-1)<1e-12,'slot_weights sum must equal 1 within 1e-12')
    return values

def allocation(c,dep,key,slots,t):
    """Called after typed slot checks and registration equality. Return execution order."""
    hosts=c['hosts']
    limits=[limit(hosts[h],i) for h,i in slots]
    types={hosts[h]['gpu_model'] for h,_ in slots}
    need(len(types)==1 and all(types),'GPU mismatch: cannot share one instance')
    factors=_weights(dep,key,len(slots))
    if factors is None:
        cross=len({h for h,i in slots})>1
        need(not cross or (len({x[0] for x in limits})==1 and limits[0][0] is not None),
             'cross-host needs weights for unequal or unknown physical limits')
        basis='same type/limit, card share estimate' if cross else 'single host'
        return [1/len(slots)]*len(slots),basis,limits
    registered=active(c['bindings']['instance/'+key],t)[0]['slots']
    mapping={tuple(slot):weight for slot,weight in zip(registered,factors,strict=True)}
    return [mapping[tuple(slot)] for slot in slots],dep['weight_source'],limits

def _allocations(c,loads,t,u,issues):
    for row in loads:
        group=row['group']
        dep=c['deployments'][group]
        for key,slots in row['instances'].items():
            try:
                allocation(c,dep,key,slots,t)
            except (ValueError,OverflowError) as exc:
                table=dep.get('slot_weights',{})
                weights=table.get(key) if isinstance(table,dict) else table
                issues.append(dict(start=t,end=u,group=group,instance_id=key,
                    slots=[list(z) for z in slots],limits=[list(limit(c['hosts'][h],i)) for h,i in slots],
                    weights=repr(weights),weight_source=repr(dep.get('weight_source')),reason=str(exc)))

def same_assignment(registered, executed):
    """Both maps have independently validated unique typed slots, one row per identity."""
    for key in sorted(registered.keys() | executed.keys()):
        left,right=registered.get(key,set()),executed.get(key,set())
        if left != right:
            raise ValueError(f'layout binding {key} registered_only={sorted(left-right)} '
                             f'executed_only={sorted(right-left)}')

def _record(hosts,mapping,occupied,key,slots,side):
    tag=f'layout binding {side} {key}'
    need(type(key) is str and key.partition('/')[0] in ('job','instance') and key.partition('/')[2].strip(),
         f'{tag} invalid object {slots}')
    need(isinstance(slots,(tuple,list)) and slots,f'{tag} invalid slots {slots}')
    need(key not in mapping, f'{tag} overlapping identity {slots}')
    normalized=[]
    for slot in slots:
        check_slot(hosts,slot,tag)
        pair=tuple(slot)
        need(pair not in occupied,f'{tag} slot collision {pair} with {occupied.get(pair)}')
        occupied[pair]=key
        normalized.append(pair)
    mapping[key]=set(normalized)

def _host_cpu_policy(q,h,candidates):
    """Host AC profile override is unrelated to overriding a job's explicit Cp."""
    granted=q.get('override_job_cpu',False)
    basis=q.get('override_job_cpu_basis')
    need(type(granted) is bool,'invalid override_job_cpu '+h)
    if granted or basis is not None:
        need(q.get('status') in ('manual','override'),'override_job_cpu requires explicit manual host choice '+h)
        need(granted and isinstance(basis,str) and basis.strip() and 'Cp_W' in q,
             'override_job_cpu requires explicit host Cp_W and nonempty override_job_cpu_basis '+h)
    for item in candidates:
        if item.get('cpu_policy')!='direct': continue
        basis=item.get('basis')
        key=item['job_id']
        origin=f"job {key} direct {basis}"
        direct=num(item.get('Cp_W'),f"job Cp_W {key} host {h} {q.get('path')} {item.get('Cp_W')} W ({basis})")
        need(isinstance(basis,str) and basis.strip(),'job direct Cp_W basis '+key)
        if len(candidates)!=1: continue  # Separate whole-host suggestions cannot specify a joint CPU.
        if 'Cp_W' in q:
            need(math.isclose(direct,q['Cp_W'],rel_tol=1e-9,abs_tol=1e-6) or granted,
                 f"job direct Cp_W conflict {key} host {h} {q.get('path')}: {direct} W ({basis}) vs "
                 f"{q['Cp_W']} W ({q['source']}), require override_job_cpu and override_job_cpu_basis")
        else:
            check_non_gpu(h,'training',q,direct,origin)

def _frame(c,s,t):
    hosts=c['hosts']
    registered,reg_slots={},{}
    for key,rows in c['bindings'].items():
        for row in active(rows,t):
            _record(hosts,registered,reg_slots,key,row.get('slots'),'registered')
    executed,exe_slots={},{}
    jobs=active(s['jobs'],t)
    for j in jobs:
        key='job/'+j['job_id']
        slots=j.get('slots')
        need(type(j['N'])==int and j['N']>0 and isinstance(slots,(list,tuple)) and len(slots)==j['N'],
             f'job N/slots {key} {slots}')
        _record(hosts,executed,exe_slots,key,slots,'executed')
    loads=active(s['loads'],t)
    groups=set()
    for row in loads:
        group=row['group']
        need(group not in groups,'load overlap '+str(group)+' '+str(row.get('instances')))
        groups.add(group)
        need(group in c['deployments'],'unknown group '+str(group))
        dep=c['deployments'][group]
        ratio(row)
        need(isinstance(row.get('instances'),dict) and set(dep['instances'])==set(row['instances'])
             and len(row['instances'])>0,'instance identity '+str((group,dep['instances'],row.get('instances'))))
        f=dep.get('features',{})
        for key,slots in row['instances'].items():
            need(isinstance(key,str) and key.strip(),'instance identity')
            _record(hosts,executed,exe_slots,'instance/'+key,slots,'executed')
            n=len(slots)
            cards=dep.get('cards',n)
            need(type(cards) is int and n==cards and cards==f.get('x_hardware_num_gpus',cards),
                 f'instance cards {key} {slots}')
            labels={hosts[h].get('gpu_model') for h,i in slots}
            need(len(labels)>1 or (all(labels) and f.get('x_hardware_gpu_model',next(iter(labels))) in labels),
                 f'GPU mismatch {key} {slots}')
    same_assignment(registered,executed)
    states=active(s['states'],t)
    st={r['host_id']:r['state'] for r in states}
    need(set(st)==set(hosts) and len(states)==len(st),'missing or overlapping host state '+str(states))
    owner={}
    for pair,key in exe_slots.items():
        mode,_,identity=key.partition('/')
        role='training' if mode=='job' else 'inference'
        need(st[pair[0]]==role,f'state collision {key} {pair} {st[pair[0]]}')
        owner[pair]=(role,identity)
    for row in active(s['bare'],t):
        pair=(row['host_id'],row['slot'])
        mode=row.get('state','bare')
        need(mode in ('bare','inactive','resident'),'nonrun state '+str(pair))
        check_slot(hosts,pair,'bare')
        need(st[pair[0]] in ('training','inference'),'state collision bare '+str(pair))
        need(pair not in owner,f'bare slot collision {pair} with {owner.get(pair)}')
        owner[pair]=('bare',mode)
    profiles={}
    for h,v in hosts.items():
        need(st[h] in ('training','inference','idle','standby','off'),'host state '+h)
        if st[h] in ('training','inference'):
            missing=[i for i in range(v['cards']) if (h,i) not in owner]
            need(not missing,f'missing active slot {h} {missing}')
        profiles[h]=profile(c,h,st[h],t)
        if st[h]=='training':
            _host_cpu_policy(profiles[h],h,[j for j in jobs if any(host==h for host,i in j['slots'])])
    return st,loads,jobs,profiles,owner

def frame(c,s,t,u=None):
    try:
        return _frame(c,s,t)
    except (ValueError,TypeError,KeyError) as ex:
        raise ValueError(f'[{t},{u or s["end"]}) {ex}') from ex

def _check_full_rows(s):
    # Only the requested report window may be shortened. Multiple changes of assignment are legitimate.
    by_id={}
    for job in s['jobs']:
        by_id.setdefault(job['job_id'],[]).append(job)
    for jid,rows in by_id.items():
        rows.sort(key=lambda j:j['start'])
        left=rows[0].get('actual_start',rows[0]['start'])
        right=rows[0].get('actual_end',rows[0]['end'])
        if right<=s['start'] or left>=s['end']: continue
        cursor=left
        for row in rows:
            need(row['start']==cursor,f'job/{jid} retain original allocation intervals [{left},{right}), '
                 f'expected {cursor}, got {row["start"]}; 仅裁报告窗，保留原分配区间')
            cursor=row['end']
        need(cursor==right,f'job/{jid} retain original allocation intervals [{left},{right}), '
             f'got end {cursor}; 仅裁报告窗，保留原分配区间')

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

def _physical(c,s):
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
        need(isinstance(h,str) and h.strip() and type(v['cards'])==int and v['cards']>0,'host cards '+h)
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
        need(isinstance(dep.get('instances'),list) and dep['instances'] and all(isinstance(v,str) and v.strip() for v in dep['instances']),'instance identity')
        need(key and dep['deployment_id'] and dep['service_id'] and len(set(dep['instances']))==len(dep['instances']),'deployment IDs')
    need(len(set(d['deployment_id'] for d in c['deployments'].values()))==len(c['deployments']),'deployment_id collision')
    instance_ids=[i for dep in c['deployments'].values() for i in dep['instances']]
    need(len(instance_ids)==len(set(instance_ids)),'duplicate instance across deployments')
    seen={}
    for j in s['jobs']:
        key=j['job_id']
        need(isinstance(key,str) and key.strip(),'invalid job_id')
        origin=(j.get('actual_start',j['start']),j.get('actual_end',j['end']),j['N'],j['template'])
        need(key and stamp(origin[0])<=stamp(j['start'])<stamp(j['end'])<=stamp(origin[1]),'job actual times')
        need(seen.setdefault(key,origin)==origin,'job identity conflict')
    plan=intervals(c,s)
    unresolved=set()
    allocation_issues=[]
    used=set()
    for t,u,_ in plan:
        st,loads,jobs,profiles,owner=frame(c,s,t,u)
        _allocations(c,loads,t,u,allocation_issues)
        used.update(row['group'] for row in loads)
        need(len(jobs)==len(set(x['job_id'] for x in jobs)),'duplicate job')
        unresolved.update(h for h,v in profiles.items() if v.get('status')=='no_match')
        for h,x in st.items():
            if not profiles[h] and x not in c['hosts'][h].get('states_W',{}): unresolved.add(h+'/'+x)
    _check_full_rows(s)
    for group,dep in c['deployments'].items():
        table=dep.get('slot_weights',{})
        for key in (table if isinstance(table,dict) else ['<unknown>']):
            if group in used and key in dep['instances']: continue
            try:
                need(key in dep['instances'],'slot_weights for unknown instance')
                _weights(dep,key,dep.get('cards'))
            except (ValueError,OverflowError) as exc:
                allocation_issues.append(dict(start=s['start'],end=s['end'],group=group,instance_id=key,
                    slots=[],limits=[],weights=repr(table),reason='static '+str(exc)))
    return dict(physical_layout_valid=True,allocation_valid=not allocation_issues,allocation_issues=allocation_issues,
                start=s['start'],end=s['end'],business_segments=len(plan),
                bidirectional_segments=len(plan),binding_conflicts=0,
                unresolved_hosts=sorted(unresolved),scope='structural + static predictions; site totals require real run')

def enriched(c,s):
    from . import gpu
    return dict(c,deployments={g:gpu.enrich(dep,c,s) for g,dep in c['deployments'].items()})

def prepare(config,schedule):
    """Validate the two raw maps before taking hardware facts from an effective registration."""
    from . import gpu
    check=_physical(config,schedule)
    if not check['allocation_valid']:
        raise ValueError('invalid allocation '+json.dumps(check['allocation_issues'],ensure_ascii=False))
    c=enriched(config,schedule)
    check['models']={}
    for key,dep in c['deployments'].items():
        row=gpu.resolve(dep)
        check['models'][key]={k:row.get(k) for k in ('available','L','B','missing','weights_ready','weight_issues')}
    return c,check

def validate_config(config,schedule):
    return prepare(config,schedule)[1]

def resolve_models(config,schedule=None):
    """Allow static resolution with missing scheduling information. Never certify an uncomputed site."""
    from . import gpu
    s=schedule or {}
    try:
        layout=_physical(config,s)
    except (ValueError,KeyError,TypeError) as e:
        layout=dict(physical_layout_valid=False,issue=str(e))
    rows={}
    c=config
    for key,dep in c['deployments'].items():
        allocation_issues=[x for x in layout.get('allocation_issues',[]) if x['group']==key]
        if not any('GPU mismatch' in issue['reason'] for issue in allocation_issues):
            dep=gpu.enrich(dep,c,s)
        # Invalid allocations can include Python NaN/Inf, which are not JSON numbers.
        # They are not professional features. Keep the defect in readiness, not in
        # the static source hash; prediction still rejects the unmodified request.
        if allocation_issues:
            dep={k:v for k,v in dep.items() if k not in ('slot_weights','weight_source')}
        r=rows[key]=gpu.resolve(dep)
        issues=[]
        applicable=[x for x in s.get('loads',[]) if x.get('group')==key and
                    x.get('start','')<s.get('end','~') and s.get('start','')<x.get('end','~')]
        known=bool(applicable)
        for x in applicable:
            try:
                ratio(x)
            except (ValueError,KeyError,TypeError) as ex:
                issues.append(str(ex))
            for slots in x.get('instances',{}).values():
                for slot in slots:
                    try:
                        check_slot(c['hosts'],slot)
                        h,i=slot
                        known &= limit(c['hosts'][h],i)[0] is not None
                    except (ValueError,KeyError,TypeError,IndexError):
                        known=False
        valid=bool(applicable) and not issues
        ok=layout['physical_layout_valid']
        r['readiness']=dict(static_available=r['available'],weights_ready=r['weights_ready'],
            execution_ratio_valid=valid if applicable else None,ratio_issues=issues,
            physical_limits_known=known if ok and applicable else None,layout=layout,
            allocation_valid=not allocation_issues if ok else None,allocation_issues=allocation_issues,
            allocation_omitted_from_static_query=bool(allocation_issues),
            instance_metering_ready=bool(ok and not allocation_issues and known and valid and r['available'] and r['weights_ready']),
            site_inputs_complete=None,site_assessment='requires site simulation with thermal state, weather and actions')
    return rows


