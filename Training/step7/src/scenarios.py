"""Black-box boundary and duration-to-series checks. No import from prototype."""
from study import *
import subprocess,copy,tempfile
f,o=args();root=Path(__file__).resolve().parents[1]
platform='Kestrel_EPYC9554x2_H100x4'
domain='RAPL_top0+2_proxy'
receipt=[];cases=[];condition={'model':'M0','basis':'边界测试，非实测，含损耗','cpu_domain':domain,'Rp_W':100}
def check(name,x,status,criterion,verify,example=False):
    raw=(x if type(x)==str else json.dumps(x,ensure_ascii=False,separators=(',',':'))).encode()
    with tempfile.TemporaryDirectory() as blank:
        r=subprocess.run([sys.executable,'-B',root/'prototype/run.py','-'],input=raw,cwd=blank,capture_output=True,timeout=60,check=True)
    y=json.loads(r.stdout);s=y.get('summary',{});warnings=y.get('warning_codes',[])
    try:
        ok=bool(y['status']==status and not y['approved'] and not y['verified'] and verify(y,s,warnings))
    except (KeyError,TypeError,ValueError,AssertionError):ok=False
    if not ok:print(name,'unexpected:',str(y)[:600])
    if example:dump(o/'examples'/(name+'.json'),x)
    receipt.append(dict(case_id=name,expected=status,actual=y['status'],criterion=criterion,passed=ok,
                   input_sha256=hashlib.sha256(raw).hexdigest(),output_sha256=hashlib.sha256(r.stdout).hexdigest(),
                   request_utf8=raw.decode(),response_utf8=r.stdout.decode()))
    return s
def job(k,c,a,b,scenario=None):
    return dict(job=k,configuration=c,start_s=a,end_s=b,gpu_mode='F',cpu_mode='C1',**({'scenario':scenario}if scenario else {}))
def series(jobs,hosts,start,end,**limits):
    dep=[dict(job=j['job'],host=h,start_s=j['start_s'],end_s=j['end_s'],state='active',active=[0,1,2,3],exclusive=True)
         for j,ls in zip(jobs,hosts) for h in ls]
    return dict(op='series',platform=platform,inventory=sorted({d['host']for d in dep}),jobs=jobs,deployments=dep,
                midnight_date='2027-12-31',utc_offset_min=480,start_s=start,end_s=end,**limits)
def approx(x,y,t=1e-8):return abs(float(x)-float(y))<=t
params={z['configuration']:z for z in rows(f/'step6/exp_2/revision/results/frozen.csv')}
def verify_time(t,body):return lambda y,s,w:s['duration_s']==t and s['body_duration_s']==body
def route(name,c,rate,mode,t,body,manual=None,**rest):
    q=6001
    x=dict(op='duration',configuration=c,work=q,unit='samples')
    if rate:x.update(group_rate=rate,rate_unit='samples/s',basis='独立人为设定的全组速率，非实测',rate_scope=mode,**rest)
    a=check(name,x,'scenario'if t else 'partial','明确范围，只加一次不重叠开销',verify_time(t,body),True)
    T=a['duration_s']or manual
    p=params[c];n=int(p['job_nodes']);g=D(p['card_W'])*4;cp=D(p['Cp_W']);k=g+cp
    energy=None
    if T:
        jobname=name+'_series'
        x2=series([job('A',c,0,T)],[[f'h{i+1}'for i in range(n)]],0,T)
        energy=k*n*D(str(T))/3600000
        v=check(jobname,x2,'partial','串接精确非整秒终点，逐机 G+Cp 验算，无 N',
          lambda y,s,w:s['known_node_s']==T*n and approx(s['known_covered_kWh'],energy) and approx(s['known_peak_W'],k*n)
          and s['scenario_plan_kWh'] is None and s['within_event'] is None,True)
    cases.append(dict(case_id=name,scope='合成条件，独立外给速率' if rate else '缺速率，切换占用',configuration=c,work=q,unit='samples',
       work_basis='假设有效样本，质量未核',throughput=rate,rate_unit=x.get('rate_unit'),rate_basis=x.get('basis'),includes_overhead=mode=='end_to_end' if rate else None,
       conditional_duration_s=a['duration_s'],observed_span_s=None,valid_s=None,completion_verified=False,status=receipt[-(2 if T else 1)]['actual'],
       reason='仅主体' if not T else ('仅外给占用' if manual else '时长和功率均为条件量，未验证质量'),body_s=body,occupied_s=T,manual_s=manual,nodes=n,
       gpu_card_W=g/4,G_node_W=g,Cp_node_W=cp,K_node_W=k,K_group_W=k*n,K_group_peak_W=k*n if T else None,
       K_group_kWh=energy,Wh_per_assumed_sample=energy*1000/q if t else None,card_h=n*4*D(str(T))/3600 if T else None))
route('given4','SD-01',4,'end_to_end',1500.25,None)
route('given8_alt','SD-02',6.25,'end_to_end',960.16,None)
route('given8','SD-02',8,'end_to_end',750.125,None)
route('core_only','SD-02',8,'body',None,750.125)
route('plus_wait','SD-02',8,'body',902.625,750.125,startup_s=120,pause_s=32.5,nonoverlap=True,overhead_basis='另给互斥的开始和暂停秒数，仅验算')
route('no_rate','SD-02',None,None,None,None,manual=895.5)
save(o/'results/workload_cases.csv',cases)
rej=lambda y,s,w:bool(y['reason'])and s=={}
check('double_count',dict(op='duration',configuration='SD-01',work=1,unit='tokens',group_rate=1,rate_unit='tokens/s',basis='合成',startup_s=1),'reject','端到端不能重扣',rej)
check('duplicate','{"op":"duration","configuration":"SD-01","work":1,"work":2,"unit":"steps"}','reject','原字节重复键',rej)
check('nonfinite','{"op":"duration","configuration":"SD-01","work":NaN,"unit":"steps"}','reject','非法数',rej)
check('candidate',dict(op='plan',gpu_type='H100',working_cards=32,workload='Llama-2 70B LoRA'),'partial','不选档，两档全部取消',
      lambda y,s,w:y['hosts'] is None and {z['configuration']for z in y['candidate_profiles'] if 'NO_COMPLETED_RUN'in z['history_warnings']}=={'LoRA-02','LoRA-08'},True)
check('inclusive245',dict(op='plan',configuration='SD-01',jobs=10,budget_W=30000,compare_history=True,
        scenario=dict(model='M3',basis='常数含 CPU 和电源，仅测试',B_W=245)),'scenario','冻结为正，分时段另算负差',
        lambda y,s,w:approx(y['scenario']['Rp_cond_W'],3.438098650908) and
        {r['scale']:r['negative_Rp_windows']for r in y['history']}==dict(full=1,hour=6,rolling=21,q15=24,all_q=27),True)
def disk(k,start,which):
    return dict(job(k,'SD-01',start,start+900,dict(model='M2',basis='盘组试算',cpu_domain=domain,bundle_id='K1536.'+which,X_W=35,bridge_W=0,eta=0.96)),hardware='K1536')
for ok in [True,False]:
    x=series([disk('B',86400,('S38' if ok else 'S76')+'.seq_read.typical'),disk('A',85500,'S38.idle.typical')],[['h'],['h']],85500,87300)
    check('switch'if ok else 'conflict',x,'scenario'if ok else 'reject','乱序跨年，固定盘组与活动',
          lambda y,s,w:s['known_node_s']==1800 and s['scenario_inventory_kWh']>0 and s['n_q15']==2 if ok else 'HARDWARE_CONFLICT'in w,True)
def basic(m):return series([job('A','SD-01',899.5,1800.75,m)],[['h']],899.5,1800.75,budget_W=3000,per_host_limit_W=2800)
check('no_curve',basic(dict(model='M2',basis='刻意低于曲线下界',cpu_domain=domain,U_W=0,bridge_W=0,family='Delta',count12=2,count54=4,voltage_V=230,equal_split=True,other_ac_W=0)),
      'partial','越界 N 和预算未知',lambda y,s,w:'OUT_OF_CURVE'in w and s['within_event']is None and s['scenario_plan_kWh']is None and s['known_node_s']==901.25,True)
check('tails',basic(condition),'scenario','短尾计能，单机不过而整批过',lambda y,s,w:s['within_event']is True and s['within_per_host']is False
      and s['n_q15']==1 and s['q15_tail_s']==1.25 and s['hour_tail_s']==901.25,True)
x=basic(condition);x['deployments']=[]
check('no_mapping',x,'partial','缺测没有通过结论',lambda y,s,w:s['within_event']is None and s['within_q15']is None and s['known_covered_kWh']is None)
p=2811.1915450016315
for t in (0,900):
    x=series([job('A','SD-01',0,900,condition),job('B','SD-01',t,t+900,condition)],[['A'],['B']],0,1800,budget_W=4500,per_host_limit_W=3000)
    check('together'if not t else 'apart',x,'scenario','同期峰只汇总同时在运的机，卡时不变',
          lambda y,s,w:approx(s['scenario_peak_W'],p*(1 if t else 2))and s['within_event']==bool(t)and s['within_per_host']is True
          and approx(s['scenario_plan_kWh'],p/2000) and s['scenario_inventory_kWh']is None,True)
dump(o/'tests/extra.json',receipt)
print('boundary',len(receipt),sum(r['passed']for r in receipt))
assert all(r['passed']for r in receipt)
