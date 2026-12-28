"""Series construction: model time always follows the job, not a host or a period."""
from collections import defaultdict
from datetime import date, timedelta
from core import Q, PLATFORM, num, integer, need, exact_keys, table
from plan import fixed, valid_memo, condition, terms
from schedule import slots, sequence, check_assets
from gpu_limits import Limits

def span(row,lower,upper):
    left,right=num(row['start_s']),num(row['end_s'])
    need(lower<=left<right<=upper,'区间须为正且在父时域内')
    return left,right

def cancel(meta,flags):
    if meta['restriction']=='NO_COMPLETED_RUN':flags.add('NO_COMPLETED_RUN')

def duration(data):
    exact_keys(data,'op work unit configuration',
               'group_rate rate_unit basis rate_scope startup_s pause_s overhead_basis nonoverlap')
    v,_,_=fixed(data['configuration']);flags=set()
    cancel(v,flags)
    work=num(data['work'],'pos');unit=data['unit']
    need(unit in ('samples','steps','tokens'),'工作量单位无法识别')
    scope=data.get('rate_scope','end_to_end')
    need(scope in ('end_to_end','body'),'速率范围不明')
    if 'basis' in data:valid_memo(data['basis'])
    if 'rate_unit'in data:need(data['rate_unit']==unit+'/s','整组速率与工作量单位不一致')
    extras={'startup_s','pause_s','overhead_basis','nonoverlap'}
    supplied=set(data)&extras
    need(not supplied or scope=='body','端到端吞吐不能再加启动或停顿')
    for k in ('startup_s','pause_s'):
        if k in data:num(data[k])
    if 'overhead_basis' in data:valid_memo(data['overhead_basis'])
    if 'nonoverlap' in data:need(type(data['nonoverlap']) is bool,'互斥声明须为布尔值')
    total=body=rate=None
    if 'group_rate' not in data:flags.add('RATE_UNKNOWN')
    else:
        need('rate_unit'in data and 'basis'in data,'全组速率需要单位和依据')
        rate=num(data['group_rate'],'pos')
        if scope=='end_to_end':total=work/rate
        else:
            body=work/rate
            if supplied==extras and data['nonoverlap']:
                total=body+num(data['startup_s'])+num(data['pause_s'])
            else:flags.add('OVERHEAD_UNKNOWN')
    return dict(status='scenario' if total is not None else 'partial',warning_codes=sorted(flags),
                summary=dict(duration_s=total,body_duration_s=body,normal_completion=None),
                inputs=data,scope='显式给定的全组有效速率。未验证工作量、速率、质量或正常完成。')

class Job:
    def __init__(self,row,start,end,marks):
        exact_keys(row,'job configuration start_s end_s',
                   'scenario hardware gpu_mode cpu_mode age_s representative gpu_limit')
        self.name=valid_memo(row['job'])
        self.cfg=row['configuration']
        v,g,c=fixed(self.cfg)
        self.n=int(v['job_nodes']);self.start,self.end=span(row,start,end)
        marks.update([self.start,self.end])
        self.flags=set()
        self.limit=Limits(self,row)
        cancel(v,self.flags)
        self.f=4*Q(v['card_W']);self.c=c
        need(g-self.f==Q(v['wire_delta_W']),'单卡与四卡核对失败')
        self.age=num(row['age_s']) if 'age_s' in row else None
        self.gmode=row.get('gpu_mode','F');self.cmode=row.get('cpu_mode','C1')
        lora=self.cfg.startswith('LoRA')
        need(self.gmode in (('F','H','S') if lora else ('F','matched','blocks')),'GPU 模式与业务不符')
        need(self.cmode=='C1' or (lora and self.cmode=='C3B300'),'CPU 模式与业务不符')
        self.hw=row.get('hardware')
        if 'hardware'in row:need(self.hw in ('K384','K768','K1536'),'未知内存型号')
        self.assume=row.get('scenario')
        if 'scenario'in row:need(type(self.assume)is dict,'情景必须为对象')
        self.rep=row.get('representative')
        if 'representative'in row:
            need(self.gmode in ('matched','blocks'),'仅 SD 分段情景可指定代表')
            valid_memo(self.rep)
            profiles=[r for r in table('profiles.csv') if r['representative']==self.rep and r['configuration']==self.cfg]
            need(len(profiles)==1,'代表不存在或训练规模不匹配')
            p=profiles[0]
            self.levels=[Q(b['level_W4'])for b in table('templates.csv') if b['representative']==self.rep]
            self.complete=Q(p['complete_s']);self.fallback=Q(p['fallback_W4']);self.plateau=Q(p['plateau_W4'])
            need(self.levels and self.complete==300*len(self.levels),'模板时长不匹配')
        if lora:
            l,=[z for z in table('lora.csv') if z['configuration']==self.cfg]
            self.h,self.d,loss,self.early,self.body=[Q(l[k]) for k in ('H_W_card','d_s','e_Wh_card','first300_W','body_W')]
            need(self.d>=0 and loss>=0 and (self.d or not loss),'首段亏电参数异常')
            self.head=self.h-loss*3600/self.d if self.d else self.h
            need(self.head>=0,f'GPU_DATA_INVALID {self.name} 首段功率不能为负')
            need(self.gmode!='H'or self.age is None or self.age>=self.d,'H 仅用于外部确认已越过启动的作业')
        if self.age is None and (self.gmode in ('S','matched','blocks') or self.cmode=='C3B300'):
            self.flags.add('START_UNKNOWN')
            if self.gmode!='H':self.gmode='F'
            self.cmode='C1'
        if row.get('gpu_mode') in ('matched','blocks') and not self.rep:
            self.flags.add('TEMPLATE_UNSPECIFIED');self.gmode='F'
        def boundary(t):
            point=self.start+t-self.age
            if self.start<point<self.end:marks.add(point)
        if self.gmode=='S':boundary(self.d)
        if self.cmode=='C3B300':boundary(300)
        self.fallback_s=Q()
        if self.gmode in ('matched','blocks'):
            boundary(300);boundary(self.complete)
            if self.gmode=='blocks':
                for t in range(600,int(self.complete),300):boundary(t)
            self.fallback_s=max(Q(),self.end-self.start-max(Q(),self.complete-self.age))
            if self.fallback_s:self.flags.add('TEMPLATE_EXHAUSTED')
        self.covered=Q();self.scenario_s=Q()
        self.cache={}
        self.inputs=row
        self.sources=[v['g_id'],v['cp_id']]
        if self.gmode in ('H','S'):self.sources[0]=l['gpu_id']
        if self.cmode=='C3B300':self.sources[1]=l['cpu_id']
        if self.gmode in ('matched','blocks'):self.sources[0]=self.rep

    def phase(self,t):
        a=None if self.age is None else self.age+t-self.start
        g,c=self.f,self.c;gb,cb=self.gmode,self.cmode
        if gb in ('H','S'):
            head=gb=='S' and a<self.d
            g=4*(self.head if head else self.h)
            gb='S_start' if head else 'H'
        elif gb in ('matched','blocks'):
            if a>=self.complete:g=self.fallback;gb='fallback'
            elif gb=='matched' and a>=300:g=self.plateau;gb='plateau'
            else:
                i=a//300;g=self.levels[i];gb=gb+'_'+str(i)
        if cb=='C3B300':
            c,cb=(self.early,'C3B300_start') if a<300 else (self.body,'C3B300_body')
        need(g>=0,f'GPU_DATA_INVALID {self.name} {gb} {t} s，模型四卡功率不能为负')
        return g,c,gb,cb,a,self.supply(g,c)

    def supply(self,g,c):
        if (g,c) not in self.cache:
            self.cache[g,c]=condition(self.cfg,self.hw,self.assume,g,c)
        return self.cache[g,c]

    def detail(self):
        return dict(input=self.inputs,hosts_per_job=self.n,model_ids=self.sources,effective_gpu=self.gmode,
                    effective_cpu=self.cmode,template_fallback_s=self.fallback_s,known_job_s=self.covered,
                    scenario_job_s=self.scenario_s,warning_codes=sorted(self.flags),gpu_limit=self.limit.detail())

class Series:
    def __init__(self,x):
        exact_keys(x,'op platform inventory midnight_date utc_offset_min start_s end_s jobs deployments',
                   'budget_W reserve_W per_host_limit_W grid_s')
        need(x['platform']==PLATFORM,'只限 Kestrel 双路 EPYC 9554 与四卡 H100')
        self.date=date.fromisoformat(x['midnight_date'])
        need(self.date.isoformat()==x['midnight_date'],'日期需 YYYY-MM-DD')
        self.zone=x['utc_offset_min']
        need(type(self.zone)is int and -720<=self.zone<=840,'固定时差须为有效整数分钟')
        self.start=num(x['start_s']);self.end=num(x['end_s'])
        need(self.start<86400 and self.start<self.end<=self.start+366*86400,'日程必须从基准日开始，最长 366 天')
        self.date+timedelta(days=self.end//86400)
        if 'grid_s'in x:need(integer(x['grid_s'])==900,'日历汇总固定以自然刻钟推进')
        self.budget,r=terms(x);self.reserve=r or Q()
        self.unit=num(x['per_host_limit_W'],'pos') if 'per_host_limit_W'in x else None
        self.inv=[valid_memo(s) for s in sequence(x['inventory'])]
        need(self.inv and len(set(self.inv))==len(self.inv),'库存为空或有重复')
        marks={self.start,self.end};self.jobs={};summ={};switch=defaultdict(list)
        for spec in sequence(x['jobs']):
            job=Job(spec,self.start,self.end,marks)
            need(job.name not in self.jobs,'作业标识重复')
            self.jobs[job.name]=job
            switch[job.start].append((1,job.name));switch[job.end].append((-1,job.name))
            summ[job.name]={'hardware':job.hw,'condition':job.phase(job.start)[-1]}
        need(self.jobs,'未声明任何作业')
        assigned=defaultdict(set);mapping=defaultdict(list);seen=set();self.duplicates=0
        for row in sequence(x['deployments']):
            exact_keys(row,'job host start_s end_s state exclusive active')
            host,name=row['host'],row['job']
            need(host in self.inv and name in self.jobs,'主机或作业不在清单')
            job=self.jobs[name];a,b=span(row,job.start,job.end)
            state,ex,active=row['state'],row['exclusive'],slots(row['active'])
            need(type(ex)is bool and state in ('active','wait','resident','idle','unknown'),'独占或状态无效')
            need(state=='unknown' or bool(active)==(state=='active'),'工作卡与状态不符')
            key=(host,name,a,b,state,ex,active)
            if key in seen:self.duplicates+=1;continue
            seen.add(key);marks.update((a,b))
            assigned[host].add(name)
            mapping[a].append((1,host,name,state,ex,active))
            mapping[b].append((-1,host,name,state,ex,active))
        check_assets(assigned,summ)
        self.events=[];self.physical=[];self.flags=set();self.gpu_rows=[]
        running=set();live={};times=sorted(marks)
        for a,b in zip(times,times[1:]):
            for inc,name in sorted(switch[a]):
                if inc==1:running.add(name)
                else:running.remove(name)
            for inc,host,name,state,ex,active in sorted(mapping[a]):
                if inc<0:del live[host]
                else:
                    need(host not in live,'同机部署时段重叠')
                    live[host]=(name,state,ex,active)
            self.record(a,b,running,live)
        for task in self.jobs.values():self.flags.update(task.flags)
        if self.duplicates:self.flags.add('DUPLICATE_IGNORED')

    def record(self,a,b,running,live):
        by=defaultdict(list);occupied={}
        for h,(j,state,ex,cards) in sorted(live.items()):by[j].append((h,state,ex,cards))
        expected=known=scenario=unsupported=0
        gsum=csum=nsum=Q()
        for jid in sorted(running):
            task=self.jobs[jid];m=task.n;expected+=m
            group=by[jid];need(len(group)<=m,'作业映射超出所选节点数')
            bad=sum(state!='active' or not ex or len(cards)!=4 for _,state,ex,cards in group)
            unsupported+=bad
            raw,c,gb,cb,age,model=task.phase(a)
            reason='MISSING_PEERS' if len(group)<m else 'UNSUPPORTED_GROUP' if bad else ''
            ok=not reason
            g,n=task.limit.segment(a,b,raw,c,gb,cb,age,model,reason)
            detail=task.limit.rows[-1];self.gpu_rows.append(detail)
            if ok:
                known+=m;gsum+=m*g;csum+=m*c;task.covered+=b-a
                if n is not None:scenario+=m;nsum+=m*n;task.scenario_s+=b-a
            if not ok:task.flags.add('INCOMPLETE_DEPLOYMENT')
            for h,state,ex,cards in group:
                why=detail['used_N_reason']
                full=ok and n is not None
                if ok:occupied[h]=n
                decision=None
                if ok and self.unit:
                    if full:decision=n+self.reserve<=self.unit
                    elif self.reserve>self.unit:decision=False
                self.physical.append(dict(job=jid,host=h,start_s=a,end_s=b,configuration=task.cfg,age_s=age,
                    gpu_branch=gb,cpu_branch=cb,state=state,active_cards=len(cards),exclusive=ex,
                    active_slots='|'.join(map(str,cards)),G_W=g if ok else None,Cp_W=c if ok else None,
                    K_W=g+c if ok else None,N_W=n if ok else None,Rp_W=n-g-c if full else None,
                    B_W=n-g if full else None,within_per_host=decision,
                    reason=why))
        need(expected<=len(self.inv),'应占物理机数超过库存')
        missing=expected-len(live)
        if missing:self.flags.add('MISSING_HOST')
        if unsupported:self.flags.add('UNSUPPORTED_STATE')
        if expected<len(self.inv):self.flags.add('UNASSIGNED_INVENTORY')
        self.events.append((a,b,(expected,known,scenario,missing,unsupported,gsum,csum,nsum),occupied))
