"""Accounting for an externally supplied allocation. No scheduler and no trace fitting."""
from datetime import date,timedelta
from collections import defaultdict
from core import Q,PLATFORM,num,need,exact_keys,energy,integer
from plan import valid_memo,fixed,condition,terms,warning

def sequence(obj):
    need(type(obj)is list,'需要清单')
    return obj

def slots(xs):
    xs=sequence(xs)
    need(all(type(i)is int and 0<=i<4 for i in xs)and len(set(xs))==len(xs),'卡槽重复或越界')
    return tuple(sorted(xs))

def check_assets(deployed,summ):
    """Known physical attributes persist across gaps and jobs. State may change."""
    for host in sorted(deployed):
        known={};conflicts=[]
        for job in sorted(deployed[host]):
            row=summ[job]
            bundle=(row['condition'] or {}).get('equipment')
            # Validated catalogue grammar: memory.disk.activity.NIC_load.
            disk=bundle.split('.')[1] if bundle else None
            for field,value in (('hardware',row['hardware']),('disk',disk)):
                if value is None:
                    continue
                other,prior=known.setdefault(field,(job,value))
                if prior!=value:
                    conflicts.append(f'{field} {other}={prior} {job}={value}')
        if conflicts:
            raise ValueError(f'HARDWARE_CONFLICT host={host} '+', '.join(conflicts))

def schedule(x):
    exact_keys(x,'op kind platform midnight_date utc_offset_min start_s end_s inventory jobs deployments',
               'budget_W reserve_W per_host_limit_W grid_s')
    need(x['platform']==PLATFORM,'此日程仅限同平台四卡物理机')
    D=date.fromisoformat(x['midnight_date'])
    z=x['utc_offset_min'];need(type(z)is int and -720<=z<=840,'固定时区偏移越界')
    b,h=terms(x);unit=num(x['per_host_limit_W'],'pos') if 'per_host_limit_W'in x else None
    need(unit is None or b is not None,'分机限额须配合预算给出')
    start,end=num(x['start_s']),num(x['end_s'])
    need(0<=start<86400 and start<end<=start+366*86400,'日程始于基准日，最长366天')
    inv=sequence(x['inventory'])
    for name in inv:valid_memo(name)
    need(inv and len(inv)==len(set(inv)),'物理机清单为空或有重复')
    grid=integer(x.get('grid_s',86400));need(grid>=60 and 86400%grid==0,'网格须整除自然日且不小于60秒')
    marks={start,end};marks.update(Q(t)for t in range((start//grid+1)*grid,int(end)+1,grid)if t<end)
    def span(row,a,b):
        l,r=num(row['start_s']),num(row['end_s'])
        need(a<=l<r<=b,'开始或结束越界')
        marks.update((l,r));return l,r
    jobs={};summ={}
    for spec in sequence(x['jobs']):
        exact_keys(spec,'job configuration start_s end_s','scenario hardware')
        jid=valid_memo(spec['job']);cfg=spec['configuration']
        need(jid not in jobs,'作业标识重复')
        l,r=span(spec,start,end);v,g,c=fixed(cfg);m=int(v['job_nodes'])
        branch=spec.get('hardware')
        if 'hardware'in spec:need(branch in ('K384','K768','K1536'),'内存分支未知')
        if 'scenario'in spec:need(type(spec['scenario'])is dict,'情景不能为空')
        sc=condition(cfg,branch,spec.get('scenario'),g,c)
        jobs[jid]=(l,r,m,g+c,sc['node_W']if sc else None)
        summ[jid]=dict(job=jid,configuration=cfg,hosts_per_job=m,expected_node_s=(r-l)*m,missing_node_s=Q(0),
            unsupported_node_s=Q(0),unresolved_scenario_node_s=Q(0),mapped_s=Q(0),full_active_s=Q(0),
            warning=warning(v,sc),condition=sc,hardware=branch,known_unit_W=g+c)
    need(jobs,'未声明任何作业')
    changes=defaultdict(list);seen=set();dup=0;deployed=defaultdict(set)
    for row in sequence(x['deployments']):
        exact_keys(row,'job host start_s end_s state exclusive active')
        j,host=row['job'],row['host'];need(j in jobs and host in inv,'未知作业或资产')
        a,e=span(row,*jobs[j][:2]);state=row['state'];ex=row['exclusive'];active=slots(row['active'])
        need(type(ex)is bool and state in ('active','idle','resident','wait','unknown'),'部署状态或独占标记不符')
        need((bool(active)==(state=='active'))or state=='unknown','非工作态与工作卡不符')
        key=(j,host,a,e,state,ex,active)
        if key in seen:dup+=1;continue
        seen.add(key)
        deployed[host].add(j)
        changes[a].append((1,host,j,state,ex,active));changes[e].append((-1,host,j,state,ex,active))
    check_assets(deployed,summ)
    marks=sorted(marks);current={};previous={};slices=[];daily=defaultdict(lambda:defaultdict(Q))
    expected=missing=unusable=unused=unknown=knowns=conds=Q(0)
    known_J=cond_J=Q(0);moves=[];peak=[];ok=[];ok_unit=[]
    for l,r in zip(marks,marks[1:]):
        dt=r-l
        for inc,host,j,state,ex,active in sorted(changes[l]):
            if inc<0:del current[host]
            else:
                need(host not in current,'同一物理机记录重叠或冲突，先校清归属')
                current[host]=(j,state,ex,active)
        running={j:v for j,v in jobs.items() if v[0]<=l<v[1]}
        by=defaultdict(list)
        for host,(j,state,ex,active)in sorted(current.items()):by[j].append(host)
        exp=sum(v[2]for v in running.values())
        need(exp<=len(inv),'预期台数超过所列库存，无法部署')
        a_s=sub_s=bad=0;kw=pw=Q(0);hosts=[];full=[];unmapped=[];conditional=[]
        for j,(a,e,m,k,p)in running.items():
            group=by[j];need(len(group)<=m,'同一作业映射超过所需台数')
            if len(group)==m:
                summ[j]['mapped_s']+=dt
                if j in previous and previous[j]!=group:
                    moves.append(dict(job=j,at_s=l,old=previous[j],new=group))
                previous[j]=group
            else:
                previous.pop(j,None);unmapped.append(dict(job=j,missing_hosts=m-len(group)))
                summ[j]['missing_node_s']+=(m-len(group))*dt
            unsupported=[v for v in group if current[v][1:]!=('active',True,(0,1,2,3))]
            for host in group:
                _,state,ex,active=current[host]
                hosts.append(dict(job=j,host=host,state=state,active_slots=list(active),exclusive=ex,
                    installed=4,idle_slots=sorted(set(range(4))-set(active)) if state!='unknown' else None,
                    supports_unit=host not in unsupported,counted_as_full=len(group)==m and not unsupported,
                    known_W=k if len(group)==m and not unsupported else None,
                    known_kWh=energy(k,dt) if len(group)==m and not unsupported else None,
                    scenario_W=p if len(group)==m and not unsupported else None,
                    scenario_kWh=energy(p,dt) if len(group)==m and not unsupported else None))
            bad+=len(unsupported);summ[j]['unsupported_node_s']+=len(unsupported)*dt
            if len(group)==m and not unsupported:
                full.append(j);kw+=k*m;a_s+=m;summ[j]['full_active_s']+=dt
                if p is not None:
                    pw+=p*m;sub_s+=m;conditional.append(dict(job=j,hosts=m,unit_W=p))
            summ[j]['unresolved_scenario_node_s']+=dt*(0 if len(group)==m and not unsupported and p is not None else m)
        miss=exp-len(current);outside=len(inv)-exp
        expected+=dt*exp;missing+=dt*miss;unusable+=dt*bad;unused+=dt*outside
        knowns+=dt*a_s;conds+=dt*sub_s;unknown+=dt*(exp-sub_s)
        known_J+=kw*dt;cond_J+=pw*dt
        good=exp>0 and exp==sub_s
        if good:peak.append(pw)
        within=good and b is not None
        margin=b-pw-h*exp if within else None
        per=all(q['unit_W']+h<=unit for q in conditional)if good and unit is not None else None
        if within:ok.append(margin>=0)
        if per is not None:ok_unit.append(per)
        day=(D+timedelta(days=l//86400)).isoformat()
        d=daily[day]
        for name,v in [('expected_node_s',exp*dt),('missing_node_s',miss*dt),('unsupported_node_s',bad*dt),
            ('outside_jobs_node_s',outside*dt),('known_node_s',a_s*dt),('scenario_node_s',sub_s*dt),
            ('known_J',kw*dt),('scenario_J',pw*dt)]:d[name]+=v
        slices.append(dict(date=day,start_s=l,end_s=r,expected_hosts=exp,physical=hosts,missing=unmapped,
                     full_active_jobs=full,known_subtotal_W=kw if a_s else None,
                     scenario_subtotal_W=pw if sub_s else None,conditional_jobs=conditional,
                     planned_scope_W=pw if good else None,margin_W=margin,
                     within_batch=(margin>=0 if within else None),within_per_host=per))
    for v in summ.values():
        v['all_mapped']=v['mapped_s']*v['hosts_per_job']==v['expected_node_s']
        v['full_active_coverage']=v['full_active_s']*v['hosts_per_job']==v['expected_node_s']
    days=[]
    for name,d in daily.items():
        kj=d.pop('known_J');cj=d.pop('scenario_J')
        days.append(dict(date=name,**d,known_covered_kWh=kj/3600000 if d['known_node_s']else None,
                         scenario_covered_kWh=cj/3600000 if d['scenario_node_s']else None))
    complete=unknown==0
    def verdict(values):
        if False in values:return False
        return True if complete and values else None
    return dict(status='scenario' if complete else 'partial',grade='C' if conds else 'UNSET',
         scope='只含声明的在运作业。未分配库存、未映射、部分卡和驻留均不补零。覆盖不代表训练正常完工',
         midnight_date=D.isoformat(),utc_offset_min=z,start_s=start,end_s=end,grid_s=grid,
         inventory_node_s=len(inv)*(end-start),expected_node_s=expected,recorded_node_s=expected-missing,
         missing_node_s=missing,unsupported_node_s=unusable,outside_jobs_node_s=unused,
         unassigned_inventory_node_s=unused+missing,known_node_s=knowns,scenario_node_s=conds,
         unknown_known_node_s=expected-knowns,unknown_scenario_node_s=unknown,unknown_inventory_node_s=unknown+unused,
         partial_job_support_node_s=expected-knowns-missing-unusable,duplicate_rows_ignored=dup,
         known_covered_kWh=known_J/3600000 if knowns else None,
         known_avg_covered_over_horizon_kW=known_J/(end-start)/1000 if knowns else None,
         known_plan_kWh=known_J/3600000 if knowns==expected else None,
         scenario_covered_kWh=cond_J/3600000 if conds else None,scenario_plan_kWh=cond_J/3600000 if complete else None,
         scenario_inventory_kWh=cond_J/3600000 if complete and not unused else None,
         peak_complete_slices_W=max(peak) if peak else None,scenario_plan_peak_W=max(peak) if complete else None,
         within_batch=verdict(ok),within_per_host=verdict(ok_unit),budget_W=b,reserve_W=h,per_host_limit_W=unit,
         all_mapped_jobs=sum(r['all_mapped'] for r in summ.values()),full_active_jobs=sum(r['full_active_coverage']for r in summ.values()),
         complete_scenario_jobs=sum(not r['unresolved_scenario_node_s'] for r in summ.values()),
         jobs=list(summ.values()),moves=moves,days=days,slices=slices)
