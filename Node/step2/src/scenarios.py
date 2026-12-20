"""Scenario ledger. Hypotheses stay separate from any real fleet."""
from base import *
import accounting as ac
def run():
    rows=[]
    def add(case,desc,x,unit,qty,formula,cond,*,scope='假设情景',source='任务书与参考算例',n=1,t='',low='',high='',**extra):
        rows.append(dict(scenario_id=case,topic=desc,scope=scope,source=source,version='v1.1',statistic=qty,method=formula,equivalent_cards=n,hours=t,unit=unit,low=low,mid=x,high=high,assumptions=cond,prohibited='不作项目实际负荷、可交付容量、误差容限或年利用率',**extra))
    data=dict(nodes=100,cards_per_node=8,N0=1000,bare=100,active=500,ready=200,S0=72,S1=126,work=500,dc=15000,dr=10000)
    p=ac.homogeneous(**data)
    b=ac.homogeneous(nodes=100,cards_per_node=8,N0=1000,bare=800,active=0,ready=0,dng=0)
    add('01','全裸空闲',b['server_W']/1000,'kW','服务器','100×1000/1000','每台8卡，实装开机，无额外增量',n=800)
    add('02','混合作业',p['server_W']/1000,'kW','服务器','100+500×(500−72)/1000+200×(126−72)/1000+15+10','100台，每台8卡，三态张数100/200/500。运行卡为卡均折算，同一组只扣一次。',n=800,**p)
    absolute=500*500+200*126+100*72
    nongpu=100*1000-800*72
    add('02-abs','绝对法', (absolute+nongpu+25000)/1000,'kW','交叉验证','282.4+42.4+25','与02相同，非GPU含CPU和其余，不再补加基准',n=800,GPU_abs_W=absolute,nonGPU_reference_W=nongpu)
    pairs=csvindex(get('analysis_pairs.csv'),'pair_id')
    key='A1_multi_gpu_tp4_baseline';pair=pairs[key]
    a0=float(pair['S0_W']);a1=float(pair['S1_W']);a2=2400
    for suffix,x,expr in [('02',a2-a0,'2400−286.82650'),('01',a1-a0,'502.34025−286.82650'),('12',a2-a1,'2400−502.34025')]:
        add('03-'+suffix,'H100 四卡基准切换',x,'W/4卡','GPU增量',expr,'A1 实测裸空闲和在线待机，2400 W 为假定运行组总。基准混用误差215.51375 W。',scope='实测两端及假设运行',source=key,n=4)
    def transition(name,refN,refG,target,dc,dr,goal='S2'):
        ref=ac.Reference('n','meter',{'group':(name,refG)},refN,True,True)
        return ac.node(ref,[ac.Assignment('n',('group',),goal,target,goal)],dc=dc,dr=dr)
    ready=transition('S0',1000,300,500,30,20,'S1')
    active=transition('S0',1000,300,2400,150,80)
    switched=transition('S1',ready,500,2400,120,60)
    for tag,v,expr in [('04-ready',ready,'1000+200+30+20'),('04-work',active,'1000+2100+150+80'),('04-switch',switched,'1250+1900+120+60'),('04-delta',switched-ready,'3330−1250'),('04-missing',50,'(110−80)+(640−620)')]:
        add(tag,'整机参考切换',v,'W/台','漏计量' if 'missing' in tag else '增量' if 'delta' in tag else '整机绝对功率',expr,'三态 G/C/R 分别为300/80/620，500/110/640，2400/230/700 W。G为组总。',n='组总')
    add('05','合并非GPU',ac.choose_non_gpu(dng=230),'W/台','非GPU增量','(230−80)+(700−620)','合并后不能再加CPU增量150W',n='组总')
    # Counterfactual only. This is not an estimate for any certified installed node.
    add('06-host','误用未装卡基准',-63*100/1000,'kW','估值减参照','−63×100/1000','仅假设同一证书同配置每台一个 H100 选项，100台。卡数未知，差额可含转接件。',source='ESTexample.json / 3722090',n='100选项，卡数未知')
    add('06-dup','实装基准又加全部裸卡',800*72/1000,'kW','重复量','800×72/1000','混合例，全卡基准被重复加一遍',n=800)
    add('06-unknown','未测量非GPU增量',None,'kW','未知','不可闭合','缺 CPU 与剩余增量且没有合并增量，保留空',n=800)
    step=ac.time_average([(500,300),(126,600)],72)
    for k in ('avg_W','kWh','increment_kWh'):
        add('07-'+k,'时间加权',step[k],'W' if k=='avg_W' else 'kWh',k,'(500×300+126×600) 按对应单位换算','连续15分钟，不含切换能耗。增量以72 W为基准。',t=.25)
    for k,end in [('ready',126),('bare',72)]:
        add('08-'+k,'运行转入'+('待机' if k=='ready' else '卸载'),(500-end)*1000/1000,'kW','卡侧下调量',f'(500−{end})×1000/1000','1000卡同时动作，未计唤醒、迁移、主机状态。',n=1000,t=1)
    add('08-diff','调节量差',54,'kWh','1 h 电量','(126−72)×1000×1/1000','同时下调到两个不同终态。功率差54 kW。',n=1000,t=1)
    add('08-swap','同型异地对调',0,'kW','集群净变化','(500−126)+(126−500)','两地各一张同型同策略，其他部件不变。局部线路各变化374 W。',n=2)
    add('09','外部 IT',ac.independent_external(p['server_W'],[('switch',12000)])/1000,'kW','含网络 IT','349.8+12','网络独立且不在整机总表，其他外部设备明确为0。若未测只报服务器。',n=800)
    add('09-gap','外部未知',ac.independent_external(p['server_W'],None),'kW','IT 未知','仅服务器349.8 kW','网络与外部存储未知，不报IT合计',n=800)
    add('10','能量计单位',ac.event_power(0,300000,0,3),'W','均值','300000/1000/3','同一计量会话、同态窗口')
    add('11','连续全年假设',ac.scaled(20,2000,8760)[1]/1000,'MWh','年偏差','10000×20%×20×8760/1000000','先得40 kW，全年同向。非实际利用率。',n=2000,t=8760)
    # Analytically cancel G0 before computing the linked-N0 error.
    c0=ac.coefficients(800,100,200,500)
    c1=ac.coefficients(800,100,200,500,True)
    for j,c in enumerate([c0,c1]):
        for err in [{'S0':20},{'S1':20},{'S0':20,'S1':20},{'S0':20,'S1':-20}]:
            add('12-%d-%02d'%(j,len(rows)),'关联基准' if j else '独立基准',ac.error_kW(c,**err),'kW','估值减真值','有符号偏差×灵敏度/1000',f'沿用02。S0偏差 {err.get("S0",0)} W，S1偏差 {err.get("S1",0)} W，工作功率固定。'+('同一S0已进入N0，非GPU基准固定' if j else 'N0独立固定'),n=800,dP_dS0=c['S0'],dP_dS1=c['S1'])
    for key0,param in [('13-B200','A1_b200_dose_response_bare_idle'),('13-post','A4post_P06'),('13-ctx','A1_b200_dose_response_vram_0gb')]:
        m=csvindex(get('analysis_parameters.csv'),'parameter_id')
        v=float(m[param]['mid_W'])-float(m['E18']['mid_W'] if key0=='13-B200' else m['A1_b200_dose_response_bare_idle']['mid_W'])
        add(key0,'B200 条件差异',v,'kW','1000卡同向差异','两参考值相减×1000/1000','不同来源或不同阶段的反事实压力。不可当同卡 S1−S0。',source=param+(' vs E18' if key0=='13-B200' else ' vs A1_b200_dose_response_bare_idle'),scope='异源或异态对比',n=1000)
    for key0,delta in [('14-pair',a1-a0),('14-alt',float(pairs['A1_multi_gpu_tp4_flag_on']['delta_W']))]:
        add(key0,'H100 TP4 同态待机',delta*250/1000,'kW','250组 GPU 增量','每组实测增量×250/1000','假定1,000卡均复现相应4卡同组条件，CPU与其他增量未知。',source=key if key0=='14-pair' else 'A1_multi_gpu_tp4_flag_on',scope='实测差值等比场景',n=1000)
    dump('analysis_scenarios.csv',rows)
    sensitivity=[]
    for qty in [100,1000,2000,10000]:
        for error in (1,5,10,20,50):
            for sign in [-1,1]:
                w=error*sign;kw,kwh=ac.scaled(w,qty,8760)
                sensitivity.append(dict(affected_cards=qty,bias_W_card=w,power_kW=kw,one_hour_kWh=kw,annual_MWh=kwh/1000,hours=8760,card_hours=qty*8760,scope='同向，全年比例不变。对抵消应先取净灵敏度。'))
    dump('analysis_sensitivity.csv',sensitivity)
    opts=[]
    for label,extra_in_s1,extra_work,adv in [('相同数量同策略对调',0,0,10),('多500待机、裸卡减少500',500,0,10),('多500待机、工作少500',500,-500,10),('两方案不同策略且各500待机',1000,0,10),('混合例至350 kW容量线',200,500,.2)]:
        for term,n in [('S1',extra_in_s1),('S0独立口径',-(extra_in_s1+extra_work))]:
            if label.startswith('两方案') and term!='S1':continue
            opts.append(dict(scenario=label,uncertain=term,margin_kW=adv,net_card_sensitivity=n,critical_abs_W_per_card=ac.break_even(adv,n),at_positive_20_W_kW=n*20/1000,interpretation='此误差抵消' if n==0 else '达到临界且方向不利时优势消失',assumptions='人为设置的差额，非实际阈值。不同策略按两组相反偏差，其他假设同一误差。'))
    dump('analysis_decisions.csv',opts)
    sched=[]
    for idle in (0,100,200,300):
        sched.append(dict(active=500,ready=idle,bare=300-idle,server_kW=ac.homogeneous(**(data|dict(bare=300-idle,ready=idle)))['server_W']/1000,assumptions='其余项同02，CPU和其余增量不随驻留数改变，仅压力测试'))
    dump('audit/dispatch_cases.csv',sched)
    return rows
if __name__=='__main__':run()
