"""Exact integration against event boundaries. Calendar counts never require a second grid."""
import csv, json
from bisect import bisect_right
from datetime import timedelta
from functools import lru_cache
from core import Q, textnum
from gpu_limits import GPU_COLUMNS

COLS=('case_id scale scope local_start local_end width_s expected_node_s known_node_s '
      'scenario_node_s unassigned_node_s unknown_inventory_node_s G_kWh Cp_kWh '
      'known_covered_kWh scenario_plan_kWh scenario_inventory_kWh scenario_avg_W '
      'within_budget reason start_s end_s known_avg_W scenario_covered_kWh within_per_host '
      'reserve_avg_W margin_W missing_node_s unsupported_node_s partial_job_support_node_s '
      'outside_jobs_node_s unknown_scenario_node_s inventory_node_s G_avg_W Cp_avg_W '
      'host_max_budgeted_avg_W budgeted_avg_W batch_lower_W host_lower_W over_hosts '
      'covered_N_contribution_W applicable_reserve_W').split()

@lru_cache(maxsize=16384,typed=True)
def cell(v):
    if type(v) is Q:return textnum(v)
    if type(v) is bool:return str(v).lower()
    return v

def windows(s,scale):
    a,b=s.start,s.end
    if scale=='event':
        for left,right,_,_ in s.events:yield left,right
    elif scale in ('day','month','year'):
        i=a
        while i<b:
            d=s.date+timedelta(days=i//86400)
            if scale=='day':nxt=d+timedelta(days=1)
            elif scale=='month' and d.month!=12:nxt=d.replace(day=1,month=d.month+1)
            elif d.year<9999:nxt=d.replace(year=d.year+1,month=1,day=1)
            else:yield i,b;break
            j=min(b,Q((nxt-s.date).days*86400))
            yield i,j
            i=j
    else:
        step=3600 if scale.startswith('hour') else 900
        w=3600 if scale=='rolling' else step
        first=Q(-( (-a)//step)*step)
        if scale.endswith('_tail'):
            if first>a:yield a,min(first,b)
            last=Q((b//step)*step)
            if last>=first and last<b:yield last,b
        else:
            for i in range(int(first),int(b//1)-w+1,step):yield Q(i),Q(i+w)

class Ledger:
    def __init__(self,s):
        self.s=s
        self.t=[ev[0] for ev in s.events]
        self.cache={}
        z=abs(s.zone);self.suffix=('-' if s.zone<0 else '+')+f'{z//60:02}:{z%60:02}'

    def stamp(self,t):
        i,sub=divmod(t,1)
        a=(self.s.date+timedelta(days=i//86400)).isoformat()
        digits=('.'+format_decimal_fraction(sub)) if sub else ''
        return f'{a}T{i//3600%24:02}:{i//60%60:02}:{i%60:02}'+digits+self.suffix

    def integral(self,a,b):
        s=self.s;i=bisect_right(self.t,a)-1;w=b-a
        cache=(i,w) if b<=s.events[i][1] else None
        if cache and cache in self.cache:return self.cache[cache]
        z=[Q()]*8;machine={}
        while a<b:
            _,right,values,hosts=s.events[i]
            stop=min(right,b);span=stop-a
            for l,v in enumerate(values):z[l]+=span*v
            if s.unit:
                for host,p in hosts.items():
                    h=machine.get(host,0)+s.reserve*span
                    if p is not None:h+=p*span
                    machine[host]=h
            a=stop;i+=1
        e,k,n,m,u,g,c,p=z
        inv=w*len(s.inv)
        known=k==e;full=n==e
        assert 0<=n<=k<=e<=inv and e-k-m-u>=0
        h=s.reserve*e
        # p includes only supported N. Reserve has no energy; it is certain
        # for the k confirmed active node-seconds including those with unknown N.
        # Never use a residual gap, K, or uncovered inventory as measured N.
        lower=(p+s.reserve*k)/w
        host_lower=max(machine.values(),default=Q())/w if s.unit else None
        over_hosts=sorted(host for host,x in machine.items() if x>s.unit*w)
        peak=host_lower if full else None
        cost=lower if full else None
        def verdict(bound,limit):
            if limit is None:return None
            if bound>limit:return False
            return True if full else None
        reason=[]
        if m:reason.append('MISSING_HOST')
        if u:reason.append('UNSUPPORTED_STATE')
        if e>k+m+u:reason.append('PARTIAL_JOB_SUPPORT')
        if k>n:reason.append('N_UNKNOWN')
        if inv>e:reason.append('UNASSIGNED_INVENTORY')
        row=dict(width_s=w,expected_node_s=e,known_node_s=k,scenario_node_s=n,
            unassigned_node_s=inv-e+m,unknown_inventory_node_s=inv-n,
            G_kWh=g/3600000 if k else None,Cp_kWh=c/3600000 if k else None,
            known_covered_kWh=(g+c)/3600000 if k else None,
            scenario_plan_kWh=p/3600000 if full else None,
            scenario_inventory_kWh=p/3600000 if n==inv else None,
            scenario_avg_W=p/w if full else None,
            within_budget=verdict(lower,s.budget),
            reason='|'.join(reason),known_avg_W=(g+c)/w if known else None,
            scenario_covered_kWh=p/3600000 if n else None,
            within_per_host=verdict(host_lower,s.unit),
            reserve_avg_W=h/w if s.budget else None,
            margin_W=s.budget-cost if s.budget and full else None,
            missing_node_s=m,unsupported_node_s=u,partial_job_support_node_s=e-k-m-u,
            outside_jobs_node_s=inv-e,unknown_scenario_node_s=e-n,inventory_node_s=inv,
            G_avg_W=g/w if known else None,Cp_avg_W=c/w if known else None,
            host_max_budgeted_avg_W=peak,budgeted_avg_W=cost,
            batch_lower_W=lower,host_lower_W=host_lower,over_hosts=over_hosts,
            covered_N_contribution_W=p/w if n or not e else None,
            applicable_reserve_W=s.reserve*k/w if s.budget else None)
        if cache:self.cache[cache]=row
        return row

def format_decimal_fraction(x):
    d=[]
    while x:
        digit,x=divmod(x*10,1);d.append(str(digit))
        if len(d)>165:break
    return ''.join(d)

class Stats:
    def __init__(self):
        self.n=self.usable=self.k_ok=self.over=0
        self.k_peak=self.n_peak=None
        self.excess=Q()
        self.breach=0
        self.width=Q()
        self.batch_unknown=self.host_unknown=0
        self.first=dict(batch_first_excess=None,host_first_excess=None,first_unknown=None)

    def update(self,r,a,b,s):
        self.n+=1
        self.width+=r['width_s']
        k,p=r['known_avg_W'],r['scenario_avg_W']
        if k is not None:
            self.k_ok+=1
            self.k_peak=max(k,self.k_peak or 0)
        if p is not None:
            self.usable+=1
            self.n_peak=max(p,self.n_peak or 0)
        if r['within_budget'] is False:
            self.over+=1;self.excess+=r['width_s']
        if r['within_per_host'] is False:self.breach+=1
        self.batch_unknown+=int(s.budget is not None and r['within_budget'] is None)
        self.host_unknown+=int(s.unit is not None and r['within_per_host'] is None)
        for tag,test in [('batch_first_excess',r['within_budget'] is False),
                         ('host_first_excess',r['within_per_host'] is False),
                         ('first_unknown',r['unknown_scenario_node_s']>0)]:
            if test and self.first[tag] is None:
                self.first[tag]=dict(start_s=a,end_s=b,
                    **{k:r[k] for k in ('within_budget','within_per_host','over_hosts',
                        'batch_lower_W','host_lower_W','covered_N_contribution_W','applicable_reserve_W',
                        'reason','missing_node_s','unknown_scenario_node_s','unsupported_node_s',
                        'partial_job_support_node_s')})

    def audit(self,s):
        return dict(windows=self.n,complete_N_windows=self.usable,
                    batch_proven_over=self.over if s.budget else None,
                    host_proven_over=self.breach if s.unit else None,
                    batch_unknown=self.batch_unknown if s.budget else None,
                    host_unknown=self.host_unknown if s.unit else None,**self.first)

    def decision(self,limit,unit=False):
        if not limit or not self.n:return None
        if self.breach if unit else self.over:return False
        if self.usable!=self.n:return None
        return True

def series(s,out,case):
    book=Ledger(s)
    total=book.integral(s.start,s.end)
    full=total['unknown_scenario_node_s']==0
    known=total['expected_node_s']==total['known_node_s']
    result=dict(total,duplicate_deployments=s.duplicates,start_s=s.start,end_s=s.end,
                budget_W=s.budget,per_host_limit_W=s.unit,reserve_W=s.reserve)
    plan=Stats();plan.update(total,s.start,s.end,s)
    result['within_per_host_total']=total['within_per_host']
    result['budget_audit']={'total':plan.audit(s)}
    if out:
        out.mkdir(parents=True,exist_ok=False)
        with (out/'gpu_limits.csv').open('x',encoding='utf-8-sig',newline='') as f:
            w=csv.writer(f);w.writerow(['case_id',*GPU_COLUMNS])
            for row in s.gpu_rows:w.writerow([case,*(cell(row[k]) for k in GPU_COLUMNS)])
        with (out/'hosts.csv').open('x',encoding='utf-8-sig',newline='') as f:
            w=csv.writer(f)
            keys=('job host start_s end_s configuration age_s gpu_branch cpu_branch state '
                  'active_cards exclusive active_slots G_W Cp_W K_W N_W Rp_W B_W within_per_host reason').split()
            w.writerow(['case_id',*keys])
            for row in s.physical:w.writerow([case,*(cell(row[k]) for k in keys)])
    for scale in ['event','q15','hour','rolling','day','month','year','q15_tail','hour_tail']:
        stat=Stats()
        f=None
        try:
            if out:
                f=(out/(scale+'.csv')).open('x',encoding='utf-8-sig',newline='')
                w=csv.writer(f);w.writerow(COLS)
            previous=None
            for a,b in windows(s,scale):
                row=book.integral(a,b)
                stat.update(row,a,b,s)
                if out:
                    if row is not previous:
                        block=[cell(row[k]) for k in COLS[5:19]]
                        rest=[json.dumps(row[k],ensure_ascii=False) if k=='over_hosts' else cell(row[k]) for k in COLS[21:]]
                        previous=row
                    w.writerow([case,scale,'active_jobs',book.stamp(a),book.stamp(b),
                                *block,cell(a),cell(b),*rest])
        finally:
            if f:f.close()
        result['n_'+scale]=stat.n
        if scale.endswith('_tail'):
            result[scale+'_s']=stat.width
            continue
        result['n_usable_'+scale]=stat.usable
        result['n_known_'+scale]=stat.k_ok
        if scale in ('event','q15','hour','rolling'):
            prefix='' if scale=='event' else scale+'_'
            result['known_'+prefix+'peak_W']=stat.k_peak if known else None
            result['scenario_'+prefix+'peak_W']=stat.n_peak if full else None
            result['within_'+scale]=stat.decision(s.budget)
            result['within_per_host'+('' if scale=='event' else '_'+scale)]=stat.decision(s.unit,True)
            result['budget_audit'][scale]=stat.audit(s)
            countable=s.budget and (stat.usable or stat.over)
            result[scale+'_excess_windows']=stat.over if countable else None
            if scale!='rolling':
                result[scale+'_excess_s']=stat.excess if countable else None
    return dict(status='scenario' if full else 'partial',summary=result,warning_codes=sorted(s.flags),
                jobs=[j.detail() for j in s.jobs.values()],scope='实物部署内的在运作业。空档库存输入未定。',
                measured_W=None,validated_kWh=None,normal_completion=None)
