"""Construct case requests from public examples and explicit planning assumptions. Real CLI replay."""
from lib import *
import subprocess,copy
from core import output
cwd=Path(sys.argv[1]).resolve()
assert cwd.is_dir() and not cwd.is_relative_to(ROOT)
px='RAPL_top0+2_proxy';platform='Kestrel_EPYC9554x2_H100x4';h='K768'
cases={}
def add(key,req,status,desc,old=None):
    assert key not in cases
    cases[key]=(req if type(req)is str else output(dict(op='plan',**req)),status,desc,old)
def profile(cfg='SD-01',jobs=10,**kw):return dict(configuration=cfg,jobs=jobs,budget_W=30000,**kw)
def curve(f='HPE',n=1,aux=0):return dict(family=f,count12=n,count54=2*n,other_ac_W=aux,equal_split=True,voltage_V=230)
def m2(x=40,hardware=h,disk='S38',state='idle',nic='typical',bridge=0,**sup):
    return dict(model='M2',basis='NIC及SSD条件组合，X和有符号桥接为压力假设，投入与均流未证',cpu_domain=px,
        bundle_id='.'.join((hardware,disk,state,nic)),X_W=x,bridge_W=bridge,**(sup or curve()))
def lump(u,**sup):return dict(model='M2',basis='显式总直流等效量及供电情景，未验证',cpu_domain=px,U_W=u,bridge_W=0,**sup)
def m0(r=240):return dict(model='M0',basis='旧版常值压力对照，无默认含义',cpu_domain=px,Rp_W=r)
def m3(b):return dict(model='M3',basis='非GPU常值对照，已包含CPU与损耗',B_W=b)
add('type_count',dict(gpu_type='H100',working_cards=4),'partial','只给卡型与四张工作卡，非指定台数')
add('type_16',dict(gpu_type='H100',working_cards=16),'partial','多个可行部署')
add('new_platform',dict(gpu_type='B200',working_cards=4),'partial','其他代际')
add('quantity_only',dict(workload_amount=25000,workload_unit='examples'),'partial','只有外给工作量')
add('work',profile(jobs=1,workload_amount=25000,workload_unit='examples'),'partial','无吞吐，无全程电量','work')
add('named_only',dict(configuration='SD-01'),'partial','只给适用档位，不假设台数')
add('sd10',profile(compare_history=True),'partial','无日程，无差额，冻结与历史分列','sd10')
add('partial_card',profile(jobs=1,active_per_host=1),'partial','三张闲卡不能填零')
add('shared',profile(jobs=1,exclusive=False),'partial','共享主机不套独占参数')
add('resident',profile(jobs=1,state='resident'),'partial','驻留非运行')
for r in rows('results/frozen.csv'):
    cfg=r['configuration'];m=int(r['job_nodes'])
    add('known_'+cfg,profile(cfg,1,duration_s=900,working_cards=4*m),'partial','限定在运900秒，仅冻结分项')
    add('active_'+cfg,profile(cfg,1,duration_s=900,hardware=h,scenario=m2(100)),'scenario','外给占用，不推正常完工')
for m,j in [(2,2),(4,1),(8,2),(16,1)]:
    cfg='LoRA-%02d'%m
    add(f'lora_{j}x{m}',profile(cfg,j,hardware=h,duration_s=900,scenario=m2(100)),
        'scenario','同台数不同作业规模，均仅外给900秒','two_LoRA_jobs' if m==2 else None)
for n,res in product((9,10,11),(0,40)):
    for label,sc,desc in [('anchor',m0(),'恒定Rp压力'),('idle',m2(),'双网卡典型与单盘空闲，X=40'),
                           ('write',m2(state='seq_write'),'只改盘写入，X=40'),('larger',m2(100),'只改X=100')]:
        add(f'{label}_{n}_{res}',profile(jobs=n,hardware=h,duration_s=900,scenario=sc,reserve_W=res,compare_history=True),
            'scenario',desc+'，同幅复制，预留'+str(res)+' W/台',f'case{n}'if res==0 and label=='idle'else None)
for r in rows('audit/psu_cases.csv'):
    sc=lump(D(r['other_dc_W']),**curve('Delta',int(r['count_12'])))
    add('legacy_'+r['case'],profile(scenario=sc,duration_s=900),'scenario'if r['input_W']else'partial',
        '按原分路坐标重演旧工况',r['case'])
for tag,sc in [('adj_lower',m2(D('40.03'))),('adj_upper',m2(D('40.04'))),
     ('bridge_same',m2(45,bridge=-5)),('bridge_plus',m2(40,bridge=5)),
     ('aux',m2(**curve(aux=5))),('nic_max',m2(nic='max')),('four_disk',m2(100,'K1536')),
     ('large_disk',m2(100,'K1536','S15a')),('small_branch',m2(100,'K384')),
     ('supplier_delta',m2(100,**curve('Delta'))),('outside',m2(**curve(n=2))),
     ('direct_u',lump(81,**curve())),('constant94',lump(81,eta=D('.94'))),
     ('constant96',lump(81,eta=D('.96'))),('same_M3',m3(D('481.561901349092'))),
     ('slope',dict(model='M1',basis='用户给定扰动，非拟合',cpu_domain=px,a_W=110,b=D('0.05')))]:
    branch=sc.get('bundle_id',h).split('.')[0]
    add(tag,profile(hardware=branch,scenario=sc,compare_history=True),'partial' if tag=='outside' else 'scenario','只作改值及改变决策检验，未给时长')
for f,hw in [('HPE',h),('Delta',h),('HPE','K384'),('HPE','K1536')]:
    add('bounds_'+hw+'_'+f,profile(kind='envelope',hardware=hw,compare_history=True,**curve(f)),'partial','未知X和桥接，列互斥设备选择与有符号合量门槛')
add('bounds_X',profile(kind='envelope',hardware=h,compare_history=True,bundle_id='K768.S38.idle.typical',bridge_W=0,**curve()),
    'partial','给定Δ为零，单独反求X所需上限')
for r in [D('288.8084549983685'),D('288.808454998368500001'),D('288.80'),D('288.81')]:
    add('precise_'+str(r).replace('.','_'),profile(scenario=m0(r)),'scenario','临界点使用完整精度对比')
old=read('audit/old_requests.json')
def sched(source):
    q=old[source];l=D(str(q.get('origin_s',0)));e=l+D(str(q['duration_s']))
    d=[];spec={};inv=[]
    for z in q['rows']:
        assert z['platform']==platform and z['slots']==list(range(4))
        a=D(str(z.get('start_s',l)));b=D(str(z.get('end_s',e)))
        body={k:z[k]for k in ('job','host','state','exclusive','active')}
        j=z['job'];d.append(dict(**body,start_s=a,end_s=b))
        if z['host']not in inv:inv.append(z['host'])
        cfg=z['business']+'-%02d'%z['job_nodes']
        if j in spec:
            prev=spec[j];assert cfg==prev['configuration']
            a=min(a,prev['start_s']);b=max(b,prev['end_s'])
        spec[j]=dict(job=j,configuration=cfg,start_s=a,end_s=b)
    if source=='LoRA_one_named':inv.append('K1_unmapped')
    return dict(kind='schedule',platform=platform,midnight_date='2026-01-01',utc_offset_min=480,
        start_s=l,end_s=e,grid_s=900,inventory=inv,jobs=list(spec.values()),deployments=d,
        budget_W=30000,reserve_W=0,per_host_limit_W=3000)
for name in old:
    a=sched(name)
    add('old_'+name,a,'partial','原始分配，按时段核对完整作业，不推缺机',name if name!='migration'else None)
    c=copy.deepcopy(a)
    for j in c['jobs']:j.update(hardware=h,scenario=m2(100))
    add('run_'+name,c,'scenario' if name in ('SD','LoRA','four_dense','transition','migration')else'partial',
        '同分配另给设备压力，非历史实测')
def mixed(delay=0):
    d=sched('mixed_real');d.update(inventory=d['inventory'][:3],jobs=d['jobs'][:2],deployments=d['deployments'][:3],
        budget_W=8650,reserve_W=10,per_host_limit_W=2950,end_s=900+delay)
    for j in d['jobs']:
        if j['job']=='same_job':j.update(start_s=delay,end_s=delay+900)
        j.update(hardware=h,scenario=m2(100))
    for z in d['deployments']:
        if z['job']=='same_job':z.update(start_s=delay,end_s=delay+900)
    return d
for delay in (0,450,900):
    add('mixed_'+str(delay),mixed(delay),'scenario','只移动第二项开始时间，整批与每台分别判定')
m=mixed();m['deployments'].append(dict(m['deployments'][0]))
add('dedup',m,'scenario','完全重复的同一机记录去重')
m=mixed();m['deployments'][2]['host']='SD0'
add('collision',m,'reject','两个作业重复占用同机')
m=mixed();m['deployments'][0]['active']=[0,0]
add('duplicate_slot',m,'reject','物理槽位重复')
m=mixed();m['deployments'][1]['end_s']=0
add('bad_time',m,'reject','空时段')
m=mixed();m['deployments']=[];add('empty',m,'partial','作业有声明，映射全缺')
m=mixed();m['deployments'][0]['exclusive']=False
add('mixed_shared',m,'partial','共享项无适用值')
for name,field,value in [('full','hours',8760),('partial','occupied_node_s',1000*31536000//4),('leap','hours',8784),('over','hours',8785)]:
    add('annual_'+name,dict(kind='bias',hosts=1000,signed_error_W=50,**{field:value}),'reject'if name=='over'else 'scenario','同向偏差单位换算')
add('bias_neg',dict(kind='bias',hosts=1000,signed_error_W=-50,hours=2190),'scenario','反向同量级偏差')
proof=dict(node_boundary='ac_inlet',quantity='active_power',all_inlets=True,all_cards=True,same_host=True,same_window=True)
def meter(req,**kw):return dict(kind='meter',record=dict(dict(proof=proof,N_W=2998,G_W=2450),**req),**kw)
for key,x,expect in [('B_only',meter({}),'partial'),('proxy',meter(dict(C_W=240,C_domain='proxy'),proxy_id=px),'ok'),
       ('package',meter(dict(C_W=251,C_domain='package')),'ok'),
       ('negative',meter(dict(N_W=2401)),'anomaly'),('mismatch',meter(dict(C_W=240,C_domain='proxy'),proxy_id='RAPL_top1'),'reject'),
       ('PDU',meter(dict(proof=dict(proof,node_boundary='branch_pdu'))),'reject'),
       ('window',meter(dict(proof=dict(proof,same_window=False))),'reject'),
       ('incomplete',meter(dict(proof=dict(proof,all_inlets=False))),'reject')]:
    add('decl_'+key,x,expect,'虚构口径自检，不入库')
for tag,sc in [('wrong_proxy',dict(m0(),cpu_domain='package')),('double_cpu',dict(m3(500),C_W=240)),
       ('double_eta',dict(m0(),eta=D('.94'))),('two_supplies',dict(m2(),eta=D('.96'))),
       ('negative_X',m2(-1)),('wrong_memory',m2(40,'K384')),('other_supply',m2(**curve('unlisted'))),
       ('nominal',dict(m2(),voltage_V=220)),('not_equal',dict(m2(),equal_split=False)),
       ('missing_X',{k:v for k,v in m2().items()if k!='X_W'}),('zero_eta',lump(100,eta=0))]:
    add(tag,profile(hardware=h,scenario=sc),'reject','不当叠加、计量、缺项或范围校验')
for name,x in [('duplicate_key','{"op":"plan","kind":"profile","jobs":1,"jobs":2}'),
    ('nan','{"op":"plan","workload_amount":NaN}'),('unmarked','{"op":"label"}'),
    ('reserved','{"op":"plan","configuration":"SD-01","approved":true}'),
    ('missing_plan','{"op":"plan","kind":"profile","configuration":"SD-01","jobs":true}'),
    ('bad_working','{"op":"plan","configuration":"SD-01","jobs":10,"working_cards":4}')]:
    add(name,x,'reject','异常输入拒答测试')

def put(p,content):
    path=ROOT/p;path.parent.mkdir(exist_ok=True,parents=True)
    with path.open('xb')as f:f.write(content)
def main():
    rec=[];summ=[];prev={r['plan_id']:r for r in rows('audit/old_plans.csv')};delta=[];ts=[];cache=[]
    for name,(body,expect,desc,oid)in cases.items():
        inp='examples/requests/'+name+('.txt'if name in ('duplicate_key','nan')else'.json')
        out='examples/responses/'+name+'.json';blob=(body+'\n').encode('utf8')
        p=subprocess.run([sys.executable,'-B',str(ROOT/'prototype/run.py'),'-'],input=blob,cwd=cwd,capture_output=True,timeout=60)
        if p.returncode or p.stderr:raise RuntimeError((name,p.returncode,p.stderr.decode('utf8')[:500]))
        v=json.loads(p.stdout,parse_float=D);cache.extend([(inp,blob),(out,p.stdout)])
        assert v['status']==expect and not(v['verified']or v['approved']or v['synthetic']),(name,expect,v['status'],v.get('reason'))
        x=json.loads(body,parse_float=D)if name not in ('duplicate_key','nan')else{}
        kind=x.get('kind','profile');s=v.get('scenario')or {};cap=v.get('capacity')or {}
        rec.append(dict(case_id=name,kind=kind,description=desc,request=inp,response=out,exit_code=p.returncode,
            stderr_bytes=len(p.stderr),expected_status=expect,status=v['status'],request_sha256=hashlib.sha256(blob).hexdigest(),
            response_sha256=hashlib.sha256(p.stdout).hexdigest(),source_plan_id=oid))
        warn=v.get('reason')or s.get('reason')or v.get('warning')or '|'.join(v.get('history_warnings',[]))or v.get('scope')or v.get('issue')or desc
        if kind=='schedule':
            warn+='|'+'|'.join(sorted({i for z in v.get('jobs',[])for i in z['warning']}))
        summ.append(dict(case_id=name,configuration=x.get('configuration')or kind,model=s.get('model')or ('M2'if kind=='envelope'else 'NONE'),
            grade=v.get('grade','UNSET'),scale=v.get('scale')or {'schedule':'外给逐段在运','meter':'声明窗','envelope':'预算反求'}.get(kind,'适用性'),
            hosts=v.get('hosts'),hosts_per_job=v.get('hosts_per_job'),known_W=v.get('known_W'),scenario_W=s.get('node_W'),
            max_jobs=cap.get('max_jobs'),energy_kWh=v.get('scenario_kWh',v.get('scenario_plan_kWh')),warning=warn,evidence=out,
            status=v['status'],known_batch_kW=v.get('known_batch_kW'),scenario_batch_kW=v.get('scenario_batch_kW'),
            known_kWh=v.get('known_kWh',v.get('known_plan_kWh')),reserve_W=x.get('reserve_W'),within=cap.get('within',v.get('within_batch')),
            bias_MWh=v.get('bias_MWh'),missing_node_s=v.get('missing_node_s'),unknown_scenario_node_s=v.get('unknown_scenario_node_s'),
            approved=False,verified=False))
        if oid:
            a=prev[oid];oo=a['known_kWh'];nn=v.get('known_kWh',v.get('known_covered_kWh'))
            prior=a['known_kW'];new=v.get('known_batch_kW',v.get('known_avg_covered_over_horizon_kW'))
            ps=next((r['input_W'] for r in rows('audit/psu_cases.csv')if r['case']==oid),None)
            delta.append(dict(case_id=name,legacy_id=oid,old_known_kW=prior,new_covered_kW=new,
                old_known_kWh=oo,new_covered_kWh=nn,delta_covered_kWh=nn-D(oo)if nn is not None and oo else None,
                prior_scenario_node_W=ps,new_scenario_node_W=s.get('node_W'),
                new_unmapped_node_s=v.get('missing_node_s'),new_excluded_node_s=v.get('unknown_known_node_s'),
                reason='同部署的支持汇总。功率分母为外给总时长，不据此补齐作业'if kind=='schedule'else
                ('相同等效量和供电路径，重新按十进制精度核算'if ps is not None else '同冻结层。若另给条件，保留分列'),
                evidence=out))
        for z in v.get('slices',[]):
            ts.append(dict(case_id=name,date=z['date'],start_s=z['start_s'],end_s=z['end_s'],expected=z['expected_hosts'],
                mapped=len(z['physical']),complete_active=len(z['full_active_jobs']),known_W=z['known_subtotal_W'],
                scenario_W=z['planned_scope_W'],margin_W=z['margin_W'],within=z['within_batch'],equal=z['within_per_host'],evidence=out))
    for k,v in cache:put(k,v)
    save('examples/index.csv',rec);save('results/plans.csv',summ);save('results/plans_comparison.csv',delta);save('results/dispatch.csv',ts)
    print('cases',len(rec),Counter(r['status']for r in rec),'compared',len(delta),'slices',len(ts))
if __name__=='__main__':main()
