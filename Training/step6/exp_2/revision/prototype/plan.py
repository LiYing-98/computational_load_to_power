"""Local research planner. No code, data or inference from a project checkout is required."""
from core import (Q,PLATFORM,PROXY,table,integer,need,num,exact_keys,capacity,energy,label,
                  down,up,power,split_supply,interval)
from collections import defaultdict
from functools import lru_cache


@lru_cache(None)
def inventory():
    f={x['configuration']:x for x in table('frozen.csv')}
    need(len(f)==9 and all(x['platform']==PLATFORM and x['cpu_domain']==PROXY for x in f.values()),'冻结档案不完整')
    return f
@lru_cache(None)
def registry():
    rows=table('registry.csv');items={x['parameter_id']:x for x in rows}
    need(len(items)==len(rows)and all(r['approved']=='false'and r['default']=='false'for r in rows),'候选表审批或键异常')
    return items
def fixed(cfg):
    f=inventory();need(cfg in f,'档位未收录')
    v=f[cfg];g=Q(v['G_W']);c=Q(v['Cp_W'])
    need(g+c==Q(v['K_W']) and all(registry()[cfg+'_'+t]['grade']=='UNSET' for t in ('B','Rp','R')),'分项或审批状态变更，须重审')
    return v,g,c
def terms(kw):
    if 'budget_W'not in kw:
        need('reserve_W'not in kw,'有预留须给预算')
        return None,None
    return num(kw['budget_W'],'pos'),num(kw.get('reserve_W',0))
def valid_memo(x):
    need(type(x)is str and bool(x.strip()),'必须注明情景依据或作业标识')
    return x
def condition(cfg,branch,assume,g,c):
    if assume is None:return None
    need(type(assume)is dict,'情景必须为对象')
    m=assume.get('model');why=valid_memo(assume.get('basis'))
    rec=dict(model=m,basis=why,grade='C',approved=False,scenario_only=True,scope='给定假设，未验证',psu_loss_included=True)
    if m=='M3':
        exact_keys(assume,'model basis B_W')
        p=power(m,g,b=num(assume['B_W']))
        rec.update(cpu_added=False,source='user_B',missing='B的实测来源和独立验证')
    elif m in ('M0','M1'):
        exact_keys(assume,'model basis cpu_domain '+('Rp_W' if m=='M0'else 'a_W b'))
        need(assume['cpu_domain']==PROXY,'只能匹配顶层0+2代理的含损耗差额')
        if m=='M0':p=power(m,g,c,r=num(assume['Rp_W']))
        else:
            p=power(m,g,c,r=num(assume['a_W'],'signed'),slope=num(assume['b'],'signed'))
            need(p>=g+c,'外给关联项为负，拒作规划值')
        rec.update(cpu_added=True,source='user_Rp' if m=='M0' else 'user_M1_not_fitted',missing='同域测量和独立验证')
    elif m=='M2':
        need(assume.get('cpu_domain')==PROXY,'直流桥接必须声明同一代理域')
        common='model basis cpu_domain bridge_W'
        bridge=num(assume['bridge_W'],'signed')
        if 'bundle_id' in assume:
            common+=' bundle_id X_W'
            bundle=valid_memo(assume['bundle_id']);r=registry().get(cfg+'_'+bundle)
            need(r and r['grade']=='C'and r['target']=='U0'and r['model']==m and r['cpu_domain']==PROXY,'候选设备或代理域不相符')
            need(branch==bundle.split('.')[0],'必须给出与设备组合一致的内存分支')
            x=num(assume['X_W']);u0=Q(r['value']);u=x+u0
            rec.update(parameter_id=r['parameter_id'],source=r['source_id'],U0_W=u0,X_W=x,
                  specification_stress=bundle.endswith('.max'),equipment=bundle,missing='实装、等效桥接、X、均流和支路均未证')
        else:
            common+=' U_W';u=num(assume['U_W'])
            rec.update(source='user_U',missing='U组成、桥接与实际效率均未证')
        rec.update(bridge_W=bridge,U_before_bridge_W=u,U_effective_W=u+bridge,cpu_added=True)
        need(c+u+bridge>=0,'有符号修正导致负的12 V输出')
        if 'eta' in assume:
            exact_keys(assume,common+' eta')
            p=power(m,g,c,u=u+bridge,eta=num(assume['eta'],'pos'))
            rec.update(loss_W=p-g-c-u-bridge,eta=assume['eta'],supply='fixed_eta')
        else:
            exact_keys(assume,common+' family count12 count54 voltage_V equal_split other_ac_W')
            f=assume['family'];k=integer(assume['count12'])
            need(k in (1,2) and integer(assume['count54'])==2*k and num(assume['voltage_V'])==230 and assume['equal_split']is True,'只比较230 V、1+2或2+4均分')
            extra=num(assume['other_ac_W'])
            path=split_supply(f,g,c,u,bridge,k)
            rec.update(path);rec.update(family=f,count12=k,count54=2*k,supply='rails',other_ac_W=extra,
                routing='G等效到54 V，Cp+U+Δ等效到12 V，额外备用交流另加一次',
                curve_source='H665' if f=='HPE' else 'D12|D54')
            if path['node_W']is None:
                rec.update(status='out_of_curve',node_W=None,psu_loss_included=None,
                    reason='至少一条支路在额定或曲线范围外。仅保留可查支路，不允许外推')
                return rec
            p=path['node_W']+extra
    else:raise ValueError('情景模型未知')
    rec.update(node_W=p,B_cond_W=p-g,Rp_cond_W=p-g-c,status='scenario')
    return rec

def limit_view(g,c,L):
    return dict(equal_limit_net_W=L,B_theory_W=L-g,B_fill_W=down(L-g),
        Rp_theory_W=L-g-c,Rp_fill_W=down(L-g-c),meaning='本尺度的预算约束，非消耗、默认值或安全裕度')
def replay(cfg,n,budget,h,branch,assume):
    need(cfg=='SD-01' and budget is not None,'仅SD-01有此历史尺度对照，须给预算')
    data=defaultdict(list);L=budget/n-h
    for z in table('scale_windows.csv'):
        if z['scale']!='frozen':data[z['scale']].append((Q(z['G_W']),Q(z['Cp_W']),Q(z['valid_s'])))
    out=[]
    for scale,w in data.items():
        g,cp=max(w,key=lambda x:x[0]+x[1])[:2]
        high=max(a for a,b,c in w);total=max(a+b for a,b,c in w)
        r=dict(scale=scale,samples=len(w),origin='已暴露分项的历史回放，同幅复制压力，非预测',grade='C'if assume else 'UNSET',
               limit_W=L,G_peak_W=high,K_peak_W=total,B_bound_W=down(L-high),Rp_bound_W=down(L-total),
               energy_scope='单份合格支持合计，非同一作业全程。重叠窗无电量合计')
        if assume:
            p=[condition(cfg,branch,assume,a,b)['node_W']for a,b,d in w]
            valid=[x for x in p if x is not None];ok=len(valid)==len(p)
            r.update(supported=len(valid),unknown_windows=len(p)-len(valid),over_supported=sum(x>L for x in valid) if valid else None,
               fit_all=max(valid)<=L if ok else None,peak_W=max(valid)if ok else None,
               capacity_jobs=budget//(max(valid)+h) if ok else None,
               historical_energy_kWh=sum(energy(x,v[2])for x,v in zip(p,w)) if ok and scale!='rolling' else None)
        out.append(r)
    return out

def warning(v,scenario=None):
    flags=[v['restriction'],'取消记录不得推正常完工' if v['restriction']=='NO_COMPLETED_RUN'else '冻结均值不保证任何刻钟']
    if scenario and scenario['model']=='M3' and scenario['Rp_cond_W']<0:
        flags.extend(['B_BELOW_CPU_PROXY','非GPU合计低于CPU代理，复核代理域与输入口径'])
    return flags

def fits(v,request):
    """Intersect supplied constraints. Divisibility allows a candidate, never a plan."""
    if 'workload' in request and request['workload']!=v['workload']:
        return False
    if 'working_cards' not in request:
        return True
    cards=request['working_cards']
    per_job=int(v['total_cards'])
    return cards==request['jobs']*per_job if 'jobs' in request else cards%per_job==0
def partial(reason,missing,**kw):
    return dict(status='partial',reason=reason,missing=missing,grade='UNSET',**kw)
def profile(x):
    exact_keys(x,'op','kind configuration platform gpu_type jobs budget_W reserve_W duration_s workload workload_amount workload_unit active_per_host working_cards installed_per_host state exclusive scenario compare_history hardware')
    budget,h=terms(x);cfg=x.get('configuration');hardware=x.get('hardware')
    active=integer(x.get('active_per_host',4));mounted=integer(x.get('installed_per_host',4))
    need(active<=mounted,'工作卡数超过实装数')
    if 'working_cards'in x:integer(x['working_cards'])
    if 'jobs'in x:integer(x['jobs'])
    if 'duration_s'in x:num(x['duration_s'],'pos')
    for k in ['exclusive','compare_history']:
        if k in x:need(type(x[k])is bool,k+'必须是布尔值')
    if 'workload_amount'in x:num(x['workload_amount'],'pos')
    if 'workload_unit'in x:
        need('workload_amount'in x,'任务单位缺任务量');valid_memo(x['workload_unit'])
    if cfg is not None:
        v,g,c=fixed(cfg)
        if 'workload'in x:need(x['workload']==v['workload'],'业务与冻结档位冲突')
    if x.get('gpu_type','H100')not in ('H100','H100 SXM 80GB') or x.get('platform',PLATFORM)!=PLATFORM:
        flags={'history_warnings':warning(v)} if cfg is not None else {}
        return partial('硬件不在冻结域',['匹配的GPU、CPU与实装资料'],**flags)
    if hardware is not None:need(hardware in ('K384','K768','K1536'),'未识别内存分支')
    supported=(mounted==active==4 and x.get('state','active')=='active' and x.get('exclusive',True)is True)
    if cfg is None:
        need('gpu_type'in x or 'platform'in x or 'workload_amount'in x,'至少提供硬件、任务量或档位')
        need('scenario'not in x,'未选配置不能应用功率情景')
        cards=x.get('working_cards')
        candidates=[dict(configuration=k,hosts_per_job=int(v['job_nodes']),requires='指定平台、同一作业逐台四卡在运独占',
                         card_level_if_matched_W=Q(v['card_W']),power_is_plan=False,
                         whole_jobs_if_fully_packed=cards//int(v['total_cards']) if cards is not None else None)
                    for k,v in inventory().items() if supported and fits(v,x)]
        if not candidates:
            why=('业务、总工作卡数或作业数与同档满配要求不相容' if supported
                 else '要求每机实装四卡且四卡全部由同一作业独占在运')
            return partial(why,['相容的业务与逐机部署'],candidate_profiles=[],hosts=None,card_W=None,
                           working_cards=cards,workload_amount=x.get('workload_amount'),workload_unit=x.get('workload_unit'))
        reason='工作卡数不能唯一确定部署、任务或每卡功率'
        if 'workload' in x or 'jobs' in x:
            reason='候选仍需确认档位与逐机部署，不能据此确定计划功率'
        missing=['configuration']+([] if 'jobs' in x else ['job count'])+['实装与逐机占用','外给日程或吞吐与完工证据']
        return partial(reason,missing,
             candidate_profiles=candidates,card_W=None,hosts=None,working_cards=cards,
             workload_amount=x.get('workload_amount'),workload_unit=x.get('workload_unit'),
             layout_examples=['单台四卡，若满足SD-01全条件可查表','四台各一卡，缺闲卡、共享和部分卡模型']if cards==4 else [])
    m=int(v['job_nodes'])
    if not supported:
        return partial('冻结分项仅支持四卡同作业独占运行',['部分卡或共享态的同域参数','闲卡与待机功率'],
                       idle_cards_unmodelled=mounted-active,history_warnings=warning(v))
    jobs=x.get('jobs')
    if 'working_cards'in x:
        need(fits(v,x),'工作卡和作业规模不符' if jobs is not None else '工作卡数须能整除为同档完整作业')
    d=num(x['duration_s'],'pos')if 'duration_s'in x else None
    if 'scenario'in x:need(isinstance(x['scenario'],dict),'情景不能为空')
    s=condition(cfg,hardware,x.get('scenario'),g,c)
    p=s['node_W']if s else None;n=m*jobs if jobs is not None else None
    result=dict(status='scenario'if p is not None else 'partial',configuration=cfg,workload=v['workload'],
        platform=PLATFORM,hardware=hardware,scale='冻结F/B1与C1在运均值，时长只取外给占用',
        hardware_candidates=['K384','K768','K1536'] if not hardware else [hardware],
        grade='C'if p is not None else 'UNSET',known_grade='既有模型的限定分项',
        hosts_per_job=m,hosts=n,jobs=jobs,history_warnings=warning(v,s),jobs_finished_history=int(v['finished']),
        jobs_cancelled_history=int(v['cancelled']),active_cards_per_host=4,installed_cards_per_host=4,
        card_share_W=Q(v['card_W']),G_W=g,Cp_W=c,cpu_domain=PROXY,known_W=g+c,
        known_batch_kW=n*(g+c)/1000 if n else None,
        known_kWh=energy(n*(g+c),d)if n else None,external_duration_s=d,
        parameter_ids=[v['g_id'],v['cp_id']],known_source=v['source_id'],assumption=x.get('scenario'),
        scenario=s,scenario_batch_kW=p*n/1000 if p and n else None,scenario_kWh=energy(p*n,d)if p and n else None,
        missing=['同步交流输入、部署独占、实际资产、同域留出']+(['jobs']if not n else [])+
           (['调用者未给占用时长']if d is None else [])+(['机内其余负荷和损耗']if p is None else []),
        planning_assumption='档位即声明完整占用，四卡同一作业在运独占。电量只覆盖所给占用')
    if 'workload_amount'in x:result.update(workload_amount=x['workload_amount'],workload_unit=x.get('workload_unit'),throughput=None,
                                           completion_reason='无匹配吞吐，不按任务量推完工或能耗')
    if jobs is None:
        result['status']='partial'
        if x.get('compare_history') or s or 'working_cards' in x:
            result.update(reason='未确认作业数，仅保留单台信息，不能给出整批计划或历史压力对照')
        return result
    if budget is not None and n:
        L=budget/n-h
        result['frozen_limits']=dict(scale='冻结均值，等额分配',grade='C',**limit_view(g,c,L))
        if s and s.get('supply')=='rails':
            lo,hi,why=interval(s['family'],g,c,L-s['other_ac_W'],s['count12'])
            shift=s['bridge_W']+s.get('U0_W',0)
            low=up(max(0,lo-shift)) if lo is not None else None
            high=down(hi-shift) if hi is not None else None
            ok=high is not None and low is not None and high>=low
            result['dc_range']=dict(grade='C',variable='X_W'if 'U0_W'in s else 'U_W',low_W=low if ok else None,
                high_W=high if ok else None,available=ok,reason=why if ok or hi is None else 'NO_GRID_POINT',scope='冻结均值同投入，仅限所填桥接和辅助交流条件')
        if p is not None:result['capacity']=dict(**capacity(n,m,p,budget,h,d),budget_W=budget,reserve_W=h,
            grade='C',scale='冻结均值同质同步，不保证短窗',same_host_quota_ok=p<=L)
    if x.get('compare_history'):
        need(n is not None,'历史压力对照需要明确作业数量')
        result['history']=replay(cfg,n,budget,h,hardware,x.get('scenario'))
    return result

def bias(x):
    exact_keys(x,'op kind hosts signed_error_W','hours occupied_node_s')
    n=integer(x['hosts']);dw=num(x['signed_error_W'],'signed')
    need(('hours'in x)!=('occupied_node_s'in x),'提供一种明确的占用量')
    if 'hours'in x:
        h=num(x['hours']);need(h<=8784,'年度小时越界');s=h*n*3600
    else:s=num(x['occupied_node_s']);need(s<=8784*3600*n,'年度占用超过设备可用秒')
    return dict(status='scenario',grade='C',scale='同向偏差，能量按实占节点秒，功率为全部在运时',
                hosts=n,signed_error_W=dw,occupied_node_s=s,simultaneous_bias_kW=n*dw/1000,
                bias_MWh=energy(dw,s)/1000,issue='不能由历史MAE推出同向系统偏差')
def meter(x):
    exact_keys(x,'op kind record','proxy_id')
    rec=x['record'];need(isinstance(rec,dict),'计量声明须为对象')
    if rec.get('C_domain')=='proxy':need(x.get('proxy_id')==PROXY,'需匹配代理域')
    else:need('proxy_id'not in x,'不应给代理域')
    r=label(rec);return dict(status=r['status'],grade='UNSET',declaration=r,
        warning='仅按声明核算，待核资产、表计原流与共同有效区间，不产生合格标签')

def envelope(x):
    """Ask for ranges without supplying the unknown physical remainder or its sign."""
    exact_keys(x,'op kind configuration hardware jobs budget_W family count12 count54 voltage_V equal_split other_ac_W',
               'reserve_W bundle_id bridge_W compare_history')
    cfg=x['configuration'];f=x['family'];k=integer(x['count12'])
    need(f in ('HPE','Delta') and k in (1,2) and integer(x['count54'])==k*2
         and num(x['voltage_V'])==230 and x['equal_split']is True,'未收录的电源条件')
    v,g,c=fixed(cfg);budget,h=terms(x);m=int(v['job_nodes']);n=integer(x['jobs'])*m;L=budget/n-h
    extra=num(x['other_ac_W']);branch=x['hardware'];need(branch in ('K384','K768','K1536'),'指定内存分支')
    hist=x.get('compare_history',False);need(type(hist)is bool and (not hist or cfg=='SD-01'),'只支持SD-01的历史压力对照')
    bridge=num(x['bridge_W'],'signed')if 'bridge_W'in x else None
    parts=[r for r in registry().values() if r['configuration']==cfg and r['target']=='U0'
           and r['grade']=='C' and r['cpu_domain']==PROXY and r['parameter_id'].startswith(cfg+'_'+branch+'.')]
    if 'bundle_id'in x:parts=[r for r in parts if r['parameter_id']==cfg+'_'+valid_memo(x['bundle_id'])]
    need(parts,'查无相符设备组合')
    support=defaultdict(list);support['frozen']=[(g,c)]
    if hist:
        for row in table('scale_windows.csv'):
            if row['scale']!='frozen':support[row['scale']].append((Q(row['G_W']),Q(row['Cp_W'])))
    bounds=[]
    for scale,data in support.items():
        cuts=[interval(f,a,b,L-extra,k)for a,b in data]
        no=sum(z[1]is None for z in cuts)
        left=max((z[0]for z in cuts if z[0]is not None),default=None)
        right=None if no else min(z[1]for z in cuts)
        opts=[]
        for r in parts:
            u0=Q(r['value']);shift=u0+(bridge if bridge is not None else 0)
            lo=hi=None
            if right is not None:
                low=up(max(Q(0),left-shift)if bridge is not None else left-shift)
                high=(right-shift)*100//1*Q(1,100)
                if high>=low:lo,hi=low,high
            opts.append(dict(parameter_id=r['parameter_id'],U0_W=u0,source=r['source_id'],low_W=lo,
                high_W=hi,nonempty=lo is not None,spec_stress=r['parameter_id'].endswith('.max')))
        bounds.append(dict(scale=scale,windows=len(data),no_point_windows=no,grade='C',
            origin='同幅复制的历史分项，非预测' if scale!='frozen' else '冻结均值',
            net_additional_dc_lower_W=left,net_additional_dc_upper_W=right,
            continuous_common=right is not None and right>=left,options=opts))
    return dict(status='partial',grade='UNSET',threshold_grade='C',configuration=cfg,jobs=x['jobs'],hosts=n,
        hosts_per_job=m,cpu_domain=PROXY,history_warnings=warning(v),G_W=g,Cp_W=c,known_W=g+c,
        equal_limit_net_W=L,family=f,count12=k,count54=k*2,other_ac_W=extra,hardware=branch,bridge_W=bridge,
        variable='X+Δ' if bridge is None else 'X',bounds=bounds,scenario_W=None,measured_W=None,
        reason='仅反求共同额度和曲线交集，未给未知负载。缺省桥接时仅给有符号合量，非负X需另知桥接',
        scope='230 V均分，54V等效G、12V等效Cp及其他项，每个刻度的共同固定投入。无交集不等于物理不可行')
