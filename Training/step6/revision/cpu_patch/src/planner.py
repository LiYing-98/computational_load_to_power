"""Offline, research-only server CPU proxy planner, UTC (or a single caller-defined clock).
No workload size, realized end, telemetry, utilization or GPU power in the public schema.
"""
from __future__ import annotations
from common import *
from datetime import timedelta
import argparse
def ensure(ok,why):
    if not ok:raise ValueError(why)
def keys(obj,allow,where):
    ensure(isinstance(obj,dict) and set(obj)<=set(allow.split()),'invalid fields in '+where)
def ident(x):return isinstance(x,str) and bool(x.strip()) and x==x.strip()
def count(x):return type(x) is int and x>0
def validation_order(v):
    """Deterministic first failure even for several malformed JSON rows.
    Used only to order validation. Equality for deduplication is handled separately.
    """
    if isinstance(v,dict):
        return 'dict',sorted((validation_order(k),validation_order(x)) for k,x in v.items())
    if isinstance(v,list):
        return 'list',sorted(validation_order(x) for x in v)
    return type(v).__name__,v if type(v) in (str,int,float,bool) else None
def moment(t):
    ensure(isinstance(t,str) and len(t)>=16 and 'T' in t,'expected ISO timestamp')
    try:return datetime.fromisoformat(t)
    except ValueError:raise ValueError('invalid timestamp')
def value(v):
    ensure(v is None or (type(v) in (int,float) and math.isfinite(v) and v>=0),'invalid power')
    return v
def packing(total,capacity=4):
    """Pure packing scenarios with no imputation for explicitly partial nodes."""
    ensure(count(total) and capacity==4,'positive total and four-card reference required')
    low=(total+capacity-1)//capacity
    result=[]
    for label,n in [('compact',low),('spread',total)]:
        full=total//capacity if label=='compact' else 0
        part=n-full
        result.append(dict(label=label,occupied_nodes=n,four_card_nodes=full,partial_nodes=part,
            active_per_partial=total%capacity if label=='compact' and part else 1 if part else None,
            condition='one task per occupied node; homogeneous pooled resources; no competing jobs'))
    return result
PARAMETERS=S/'registry/candidates.csv'
def index_library():
    F=read(PARAMETERS)
    library=collections.defaultdict(dict)
    for z in F:
        ensure(z['platform']==PLATFORM and z['cpu_scope']==DOMAIN and z['state']=='running' and z['use_stage']=='candidate',
            'incompatible parameter registry')
        e=(z['model'],z['business'],z['nodes'])
        a=library[e]
        ensure(z['parameter'] not in a,'duplicate candidate')
        a.update(ref=z['params_id'],jobs=int(z['jobs']),**{z['parameter']:value(float(z['value']))})
    return dict(library)
def unknown(message):
    return dict(W=None,method='unknown',ref='',reason=message,scope='unidentified',jobs=None)
def known(v,m,r,reason,scope,n=None):
    return dict(W=value(v),method=m,ref=r,reason=reason,scope=scope,jobs=n)
def fixture(cfg,state,entry,t):
    """Explicit hypothetical parameter provenance for unit tests, never mixed with fitted coefficients."""
    if state=='running' and entry.get('anchor') is not None and 'head' in cfg and 0<=(t-entry['anchor']).total_seconds()<cfg.get('boundary_s',300):
        k='head'
    else:k=state
    if cfg.get(k) is None:return unknown('no_hypothetical_'+k)
    return known(cfg[k],'hypothetical_'+k,'synthetic/'+k,'test_only','synthetic')
def lookup(machine,current,t,library,model,fixture_parameters,named):
    if not current:return unknown('no_state_in_interval')
    state=current[0]['state'] if len(current)==1 else 'mixed'
    z=current[0]
    if fixture_parameters is not None:
        if machine['platform']!='TEST':return unknown('wrong_test_platform')
        return fixture(fixture_parameters,state,z,t)
    if machine['platform']!=PLATFORM:return unknown('platform_unverified')
    if machine['domain']!=DOMAIN:return unknown('different_measurement_domain')
    if state!='running':return unknown('no_reference_for_'+state)
    biz=z.get('business');num=z.get('active_cards')
    n=z.get('job_nodes')
    if num is not None and num!=4:return unknown('partial_node_unidentified')
    if biz is not None and biz not in ('LoRA','SD'):return unknown('business_unsupported')
    if n is not None and (n not in (1,2,4,8,16) or (n==1 and biz=='LoRA')):return unknown('job_size_outside_reference')
    if n is None and not machine['pool'] and named[z['task']]>16:
        return unknown('job_size_lower_bound_above_16')
    if z.get('offload') not in (None,'unspecified','unknown'):return unknown('offload_setting_unvalidated')
    if z.get('loader_workers') is not None:return unknown('loader_setting_unvalidated')
    reasons=[]
    if num is None:reasons.append('assume_reference_four_card_occupation')
    anchor=z.get('anchor')
    if model=='auto':model='C1' if biz else 'C0'
    requested=model
    if model.startswith('C3') and (t is None or anchor is None):
        reasons.append('no_start_anchor');model='C1' if model=='C3B300' else 'C0'
    if model in ('C1','C2N','C3B300') and not biz:
        reasons.append('no_business');model='C0'
    if model=='C2N' and n is None:
        reasons.append('job_size_unknown');model='C1'
    for m in dict.fromkeys([model]+(['C1'] if biz and model in ('C2N','C3B300') else [])+['C0']):
        param=library.get((m,'pooled' if m in ('C0','C3P300') else biz,str(n) if m=='C2N' else ''))
        if not param:reasons.append('no_reference_'+m);continue
        if m in ('C0','C3P300'):reasons.append('archive_mix_21_LoRA_25_SD')
        if m.startswith('C3'):
            key='start300_W' if (t-anchor).total_seconds()<300 else 'body300_W'
            reasons.append('conditional_anchor_'+key)
        else:key='full_W'
        if m=='C2N':reasons.append('size_sensitivity_only')
        if key not in param:reasons.append('parameter_missing');continue
        if m!=requested:reasons.append('fallback_from_'+requested)
        if n is None:
            reasons.append('independent_pool_multiple_jobs' if machine['pool'] else 'job_size_unverified_lower_bound')
        return known(param[key],m,param['ref']+'/'+key,'|'.join(reasons),'per_occupied_server_S01_proxy_conditional',param['jobs'])
    return unknown('no_compatible_parameter')
def normalize(plan):
    keys(plan,'plan_id platform domain start end step_s servers periods model','plan')
    pid=plan.get('plan_id','plan');model=plan.get('model','auto')
    ensure(ident(pid) and model in ('auto','C0','C1','C2N','C3P300','C3B300'),'unknown plan or model')
    ensure(('start' in plan)==('end' in plan),'need both external endpoints')
    dated='start' in plan
    a=moment(plan['start']) if dated else None;b=moment(plan['end']) if dated else None
    def compatible(t):ensure(a.utcoffset()==t.utcoffset(),'mixed clock offsets')
    step=plan.get('step_s',900)
    ensure(type(step) is int and step in (900,3600),'step must be 900 or 3600 seconds')
    if dated:
        compatible(b);ensure(a<b,'nonpositive external horizon')
    servers=plan.get('servers')
    ensure(isinstance(servers,list) and servers,'physical servers or independent pools required')
    machines={};lines=collections.defaultdict(list);bounds=set()
    for x in sorted(servers,key=validation_order):
        keys(x,'id platform domain pool_size independent','physical server')
        id=x.get('id');platform=x.get('platform',plan.get('platform'));domain=x.get('domain',plan.get('domain',DOMAIN))
        ensure(ident(id) and id not in machines,'duplicate or conflicting physical server')
        ensure((platform is None or ident(platform)) and ident(domain),'invalid platform or scope')
        for f in ('platform','domain'):
            ensure(f not in x or f not in plan or x[f]==plan[f],'contradictory server attributes')
        multi='pool_size' in x
        ensure((multi and x.get('independent') is True and count(x['pool_size'])) or (not multi and 'independent' not in x),'pool independence and count must be explicit')
        machines[id]=dict(id=id,platform=platform,domain=domain,pool=multi,count=x.get('pool_size',1))
    periods=plan.get('periods')
    ensure(isinstance(periods,list),'periods required')
    validated=[]
    for y in sorted(periods,key=validation_order):
        keys(y,'entity state task start end start_at business_known business cards active_cards job_nodes offload loader_workers','occupancy')
        z=y.copy();e=z.get('entity');state=z.get('state')
        ensure(ident(e) and e in machines and state in ('running','idle','off','ready','unknown'),'invalid server or status')
        ensure(('start' in z)==('end' in z) and (dated or not {'start','start_at'}&set(z)),'incomplete period')
        s=moment(z['start']) if 'start' in z else a;u=moment(z['end']) if 'end' in z else b
        if dated:
            compatible(s);compatible(u);ensure(a<=s<u<=b,'period outside plan, retain original start_at when clipping')
            bounds.update([s,u])
        z.update(s=s,u=u)
        if state!='running':
            ensure(not (set(y)-set('entity state start end'.split())),'non-running state has task fields')
        else:
            ensure(ident(z.get('task')),'running task ID required')
            biz=z.get('business');known_b=z.get('business_known',biz is not None)
            ensure(type(known_b) is bool and known_b==(biz is not None) and (biz is None or ident(biz)),'business fields conflict')
            ensure(z.get('offload') is None or ident(z['offload']),'invalid offload')
            ensure(z.get('loader_workers') is None or (type(z['loader_workers']) is int and z['loader_workers']>=0),'invalid worker count')
            if 'job_nodes' in z:ensure(count(z['job_nodes']) and z['job_nodes']>=machines[e]['count'],'inconsistent job_nodes')
            if 'cards' in z:
                g=z['cards']
                ensure(isinstance(g,list) and len(g)>0 and all(type(i) is int and 0<=i<4 for i in g) and len(set(g))==len(g),'invalid local card IDs')
                ensure('active_cards' not in z or (count(z['active_cards']) and z['active_cards']==len(g)),'card count conflict')
                z.update(cards=sorted(g),active_cards=len(g))
            if 'active_cards' in z:ensure(count(z['active_cards']) and z['active_cards']<=4,'invalid active count')
            # Four explicitly occupied cards determine the entire reference set.
            if z.get('active_cards')==4:z['cards']=[0,1,2,3]
            if 'start_at' in z:
                anchor=moment(z['start_at']);compatible(anchor);ensure(anchor<=s,'start_at later than occupancy')
                z['anchor']=anchor
        validated.append(z)
    # Check every occurrence before removing any row. Dates are parsed, card sets sorted,
    # and business_known is implied by business after strict boolean validation.
    config=('business','job_nodes','offload','loader_workers','anchor')
    def typed(z,k):
        v=z.get(k)
        return type(v),v
    tasks=collections.defaultdict(lambda:collections.defaultdict(set))
    for z in validated:
        if z['state']=='running':
            for k in config:tasks[z['task']][k].add(typed(z,k))
    for tid in sorted(tasks):
        for k in config:
            if len(tasks[tid][k])>1:
                field='start_at' if k=='anchor' else k
                raise ValueError(f'one task has conflicting configuration or start ({field}, task={tid})')
    intervals=set()
    for z in validated:
        # None and omitted are equivalent only where the input contract permits both.
        key=(z['entity'],z['state'],z['s'],z['u'],z.get('task'),tuple(z.get('cards',())),
             z.get('active_cards'),tuple(typed(z,k) for k in config))
        if key not in intervals:
            intervals.add(key);lines[z['entity']].append(z)
    return pid,model,a,b,step,dict(sorted(machines.items())),lines,bounds
def active(lines,t,machine):
    assigned=[z for z in lines if t is None or z['s']<=t<z['u']]
    if len(assigned)>1:
        ensure(not machine['pool'],'overlapping aggregate pools')
        ensure(all(z['state']=='running' and 'cards' in z for z in assigned),'ambiguous allocation or state')
        ensure(len({z['task'] for z in assigned})==len(assigned),'overlapping rows of one task')
        ids=[i for z in assigned for i in z['cards']]
        ensure(len(set(ids))==len(ids),'overlapping local GPU assignment')
    return assigned
US=timedelta(microseconds=1)
HOUR_US=3_600_000_000

def check_node_time(rows,start,end,counts):
    """Reconcile the actual segments with the external horizon and inventory."""
    expected=((end-start)//US)*sum(counts.values())
    cursor=dict.fromkeys(counts,start)
    known=unknown=0
    contiguous=True
    for row in rows:
        entity=row['node_or_pool']
        left,right=moment(row['start']),moment(row['end'])
        assert entity in counts and count(row['nodes']) and row['nodes']==counts[entity]
        assert start<=left<right<=end and type(row['complete']) is bool
        if left!=cursor[entity]:contiguous=False
        cursor[entity]=right
        node_us=((right-left)//US)*row['nodes']
        if row['complete']:known+=node_us
        else:unknown+=node_us
    assert known+unknown==expected,('node_us',known,unknown,expected)
    # A gap and an equal overlap can cancel in the global sum.
    assert contiguous and all(t==end for t in cursor.values()),'discontinuous node coverage'
    return known,unknown

def rollup(L,power_only=False,*,time_ref=None):
    flags=[r['complete'] for r in L];complete=all(flags)
    status='ok' if complete else 'partial' if any(flags) else 'unknown'
    if power_only:
        w=math.fsum(r['power_kW'] for r in L if r['complete'])
        return dict(status=status,complete=complete,power_kW=w if complete else None,known_kW=w if any(flags) else None,known_kWh=None,
                    unknown_node_h=None,unknown_nodes=sum(x['nodes'] for x in L if not x['complete']),total_kWh=None)
    if time_ref is None:
        # Standalone rollups have only the local interval and inventory.
        time_ref=(min(moment(r['start']) for r in L),max(moment(r['end']) for r in L),
                  {r['node_or_pool']:r['nodes'] for r in L})
    known_us,unknown_us=check_node_time(L,*time_ref)
    seconds=(time_ref[1]-time_ref[0]).total_seconds()
    e=math.fsum(r['known_kWh'] for r in L)
    return dict(status=status,complete=complete,power_kW=e*3600/seconds if complete else None,known_kW=e*3600/seconds if any(flags) else None,
                known_kWh=e,unknown_node_h=unknown_us/HOUR_US,total_kWh=e if complete else None,known_node_h=known_us/HOUR_US,seconds=seconds)
def check_grid_energy(windows,segment_kWh):
    """Compare regrouped nonnegative kWh with the direct segment fsum."""
    grid_kWh=math.fsum(r['known_kWh'] for r in windows)
    assert math.isfinite(grid_kWh) and math.isfinite(segment_kWh)
    # One ULP for rounding window subtotals, one for both final sums.
    tolerance=max(1e-9,2*math.ulp(max(grid_kWh,segment_kWh)))
    close(grid_kWh,segment_kWh,tolerance)
def plan_cpu(plan,*,fixture_parameters=None):
    """Accept an external schedule, return elementary node balances and grid aggregates.
    Without a horizon this is a power-only query. One clock offset per call. All intervals [start,end).
    fixture_parameters is reserved for TEST platform contract tests.
    """
    pid,model,a,b,step,machines,lines,bounds=normalize(plan)
    if fixture_parameters is not None:
        keys(fixture_parameters,'running head boundary_s idle ready mixed off','synthetic parameters')
        ensure(all(x['platform']=='TEST' for x in machines.values()),'test parameters cannot override measured library')
        for k,v in fixture_parameters.items():value(v)
        ensure(count(fixture_parameters.get('boundary_s',300)),'choose positive startup duration')
        lib={};split=fixture_parameters.get('boundary_s',300)
    else:
        lib=index_library();split=300
    if a is not None:
        duration_us=(b-a)//US
        step_us=step*1_000_000
        counts={id:m['count'] for id,m in machines.items()}
        for m in machines:
            for z in lines[m]:
                if z.get('anchor') is not None and (model.startswith('C3') or fixture_parameters is not None):
                    t=z['anchor']+timedelta(seconds=split)
                    if a<t<b:bounds.add(t)
        bounds.update([a,b])
        bounds.update(a+timedelta(microseconds=i) for i in range(step_us,duration_us,step_us))
        bounds=sorted(bounds);parts=zip(bounds,bounds[1:])
    else:parts=[(None,None)]
    out=[];grid=collections.defaultdict(list)
    for l,u in parts:
        seconds=(u-l).total_seconds() if a is not None else None
        occ={id:active(lines[id],l,m) for id,m in machines.items()}
        # active() guarantees at most one occurrence of a task per entity in this
        # [l,u) slice. Undeclared independent pools are groups of separate jobs.
        # Declared job_nodes still has to cover the whole declared physical allocation.
        totals=collections.Counter();named=collections.Counter()
        for id,current in occ.items():
            for z in current:
                if z.get('task'):
                    totals[z['task']]+=machines[id]['count']
                    if not machines[id]['pool']:named[z['task']]+=1
        for current in occ.values():
            for z in current:
                if z.get('job_nodes'):ensure(totals[z['task']]<=z['job_nodes'],'physical task count exceeds declared job_nodes')
        for id,m in machines.items():
            current=occ[id];n=m['count']
            h=lookup(m,current,l,lib,model,fixture_parameters,named)
            complete=h['W'] is not None;kw=h['W']*n/1000 if complete else None
            e=(kw*seconds/3600 if complete else 0.) if a is not None else None
            state=('mixed' if len(current)>1 else current[0]['state']) if current else 'unscheduled'
            key=((l-a)//US)//step_us if a is not None else 0
            node_h=((u-l)//US)*n/HOUR_US if a is not None else None
            row=dict(plan_id=pid,start=l.isoformat() if l else None,end=u.isoformat() if u else None,node_or_pool=id,state=state,
                concurrent_tasks=len([z for z in current if z.get('task')]),tasks='|'.join(sorted(z['task'] for z in current if z.get('task'))),
                known_kWh=e,unknown_node_h=((0. if complete else node_h) if a is not None else None),complete=complete,
                total_kWh=e if complete else None,power_kW=kw,method=h['method'],reason=h['reason'],params_id=h['ref'],per_node_W=h['W'],
                nodes=n,platform=m['platform'],scope=h['scope'],nominal_domain=m['domain'],support_jobs=h['jobs'],grid_index=key,
                known_node_h=(node_h if complete else 0.) if a is not None else None)
            out.append(row);grid[key].append(row)
    def zone(L,k=None):
        if a is None:return dict(start=None,end=None,**rollup(L,True))
        left=a if k is None else a+timedelta(microseconds=k*step_us)
        right=b if k is None else a+timedelta(microseconds=min((k+1)*step_us,duration_us))
        return dict(start=left.isoformat(),end=right.isoformat(),**rollup(L,time_ref=(left,right,counts)))
    windows=[dict(plan_id=pid,grid_index=k,**zone(v,k)) for k,v in sorted(grid.items())]
    summary=zone(out)
    if a is not None:
        check_grid_energy(windows,summary['known_kWh'])
    return dict(plan_id=pid,step_s=step if a is not None else None,mode='external_schedule' if a else 'power_only',
               library='test' if fixture_parameters is not None else 'registry/candidates.csv',**summary,windows=windows,balance=out)
def call(query):
    try:
        keys(query,'plan fixture_parameters packing','request')
        if 'packing' in query:
            ensure(set(query)=={'packing'},'packing is not an allocation')
            return dict(status='allocation_required',cases=packing(query['packing']),total_kWh=None)
        return plan_cpu(query.get('plan'),fixture_parameters=query.get('fixture_parameters'))
    except (TypeError,ValueError,OverflowError) as e:
        return dict(status='reject',error=str(e))
def cli():
    p=argparse.ArgumentParser()
    p.add_argument('file',help='one UTF-8 JSON request or an array of requests; use - for stdin')
    opt=p.parse_args()
    try:
        raw=sys.stdin.read() if opt.file=='-' else Path(opt.file).read_text(encoding='utf-8-sig')
        data=json.loads(raw)
        output=[call(q) for q in data] if isinstance(data,list) else call(data)
    except (ValueError,OSError) as e:
        print(json.dumps(dict(status='reject',error=str(e)),ensure_ascii=False))
        return 2
    print(json.dumps(output,allow_nan=False,ensure_ascii=False,indent=2))
    return int(isinstance(output,dict) and output['status']=='reject')
if __name__=='__main__':sys.exit(cli())
