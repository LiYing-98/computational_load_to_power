"""Case checks only. No full-server idle parameter library and no configuration model."""
from base import *
from scope import SERVERS
def history():
    old=read('../step1/analysis_windows.csv')
    prev=[x for x in old if x['source_id']=='N02']
    check(len(prev)==7 and {x['state'] for x in prev}=={'Server','Offline'})
    paper=read('../step1/analysis_literature.csv')
    check(len(paper)==10 and all(float(x['req_s'])>0 for x in paper))
    prior=[]
    for x in prev:
        prior.append(dict(case_id='N07' if '680a' in x['scope_id'] else 'N08',source='Node/step1/analysis_windows.csv',row_id=x['run_id'],host=x['scope_id'],reported_state=x['state'],N_W=x['N_W'],window_s=x['duration_s'],accept_idle=False,reason='MLPerf 计时运行，Server 模式不等于服务空闲'))
    for x in paper:
        prior.append(dict(case_id='N09',source='Node/step1/analysis_literature.csv',row_id=x['summary_id'],host='双路 Xeon 8558 双 RTX PRO 6000',reported_state=x['model']+' '+x['req_s']+' req/s',N_W=x['system_reported_W'],window_s=x['window_s'],accept_idle=False,reason='有请求的窗口，低利用卡不构成整机空闲'))
    dump('audit/previous_server_windows.csv',prior)
    return groups(prior,'case_id')
def sert():
    data=source('server_config');opts=source('apa_accessory')
    cert=json.loads((RAW/'ESTexample.json').read_bytes())[0]
    sub={i['configuration']:float(i['sert_idle_W']) for i in data if i['pd_id']=='3722090'}
    for c,f in [('low','low_end_performance_configuration'),('high','high_end_performance_configuration'),('typical_or_single','typical_or_single_configuration')]:
        check(near(sub[c],cert['sert_idle_measurement_watts_'+f]))
    check(cert['sert_version_other_']=='2.0.8')
    estimated=[]
    for x in opts:
        if x['pd_id']!='3722090':continue
        key='apa_'+x['option'];w=float(x['reported_idle_W'])
        check(cert[key+'_model_name']==x['apa_model'] and near(w,cert[key+'_reported_idle_power_watts_']))
        host=sub['typical_or_single']
        estimated.append(dict(case='N10' if x['option']=='1' else 'N10-alt',source_id='ESTexample.json',certification='3722090',version='SERT 2.0.8，非认证规范版本',base='typical_or_single / EPYC 9374F / 4 DIMM / 128GB / 2 SSD / 2 PSU',host_W=host,option=x['apa_model'],option_index=x['option'],increment_reported_W=w,equivalent_cards='未知',installed_scenario_W=round(host+w,2),grade='B 仅单选件假设',equal_base_assumed=True,raw_measurement=False,admitted_N0=False,condition='假设差额来自同一典型配置，仅对应这一个选项，含必要连接设备，测试版本与状态匹配。未证实际数量或同一主机，不作装卡实测。',ban='两选项不能相加，不按卡数放大，不与板级 S0 叠加'))
    check([x['installed_scenario_W'] for x in estimated]==[179.6,141.1])
    dump('audit/apa_counterfactual.csv',estimated)
    full=groups(data,'pd_id')
    ordered=[]
    for (pd,),items in full.items():
        c={x['configuration']:float(x['sert_idle_W'])for x in items}
        complete=len(c)==3 and min(c.values())>0
        ordered.append(dict(pd_id=pd,configs=len(c),low=c.get('low'),typical=c.get('typical_or_single'),high=c.get('high'),usable_triple=complete,nonmonotone=not(c['low']<=c['typical_or_single']<=c['high']) if complete else None,reason='功率档为性能配置标识，处理器等会变，不作为功率排序'))
    dump('audit/sert_config_order.csv',ordered)
    return dict(certifications=len(full),host_rows=len(data),positive=sum(v>0 for v in vec(data,'sert_idle_W')),zero=sum(v==0 for v in vec(data,'sert_idle_W')),rack=sum(q['product_form_factor']=='Rack-mount' for q in data),options=len(opts),option_certifications=len(set(r['pd_id'] for r in opts)),complete_positive_triples=sum(x['usable_triple'] for x in ordered),nonmonotone=sum(x['nonmonotone']==True for x in ordered),reported_install_range=[min(vec(opts,'reported_idle_W')),max(vec(opts,'reported_idle_W'))],no_card_estimates=0)
def agent_idle():
    check(sha(RAW/'AgentPower.pdf')==sha(ROOT/'../../CPU/step3/01_sources/raw/S02/v2.pdf'))
    rows=[]
    for q in read('evidence/agent_idle.csv'):
        e=float(q['avg_kJ_per_task']);t=float(q['avg_min_per_task'])
        percent=float(q['reported_idle_pct'])/100
        avg=e*1000/(t*60);w=float(q['avg_N_W']) if q['avg_N_W'] else avg
        lower=(w-.5) if q['avg_N_W'] else (e-.5)*1000/((t+.05)*60)
        upper=(w+.5) if q['avg_N_W'] else (e+.5)*1000/((t-.05)*60)
        rows.append(dict(**q,computed_avg_W=avg,input_avg_W=w,mode='原报N乘占比' if q['avg_N_W'] else '平均任务能量除以平均任务时长再乘占比',estimate_loaded_W=w*percent,alt_from_table_W=avg*percent,rounding_only_low_W=lower*(percent-.005),rounding_only_high_W=upper*(percent+.005),scope='模型加载后整机待机，300s 前后窗。仅假设原数四舍五入，不含测量和部署不确定性。',do_not_use='非单张GPU，禁作全卡裸基准，不能从工作段扣出待机分项'))
    dump('audit/agent_server_idle.csv',rows)
    return rows[0]['estimate_loaded_W']
def build():
    historic=history();stats=sert()
    old=source('perlmutter_table_II')
    b={};raw=csvindex(read('evidence/server_extract.csv'),'case')
    raw['N09']=dict(source_id='AgentPower.pdf',reported=agent_idle(),units='W',locator='p2–3 §III-A，audit/agent_server_idle.csv N09a',comment='Qwen3.8-27B SWE，前后各300s。由原报比例反算，仅代表这组。其他三组单列。')
    for j,r in enumerate(old,1):
        a=raw['N0'+str(j)]
        check(near(a['reported'],r['node_W']) and near(a['cpu_W'],r['cpu_W']) and near(a['dram_W'],r['dram_W']))
        cards=list(map(float,a['auxiliary'].split('+')))
        check(cards==[float(r[f'gpu{c}_W'])for c in range(4)] and near(sum(cards),a['gpu_total_W']))
    def add(k,cfg,n,port,grade,stat,limit,cooling='未说明',loc='',src='',family='',count=1):
        a=raw.get(k,{})
        u=a.get('units','W');v=float(a['reported'])*(1000 if u=='kW' else 1) if a else None
        valid=grade in ('A','B','C')
        g=float(a['gpu_total_W']) if a.get('gpu_total_W') else None
        c=float(a['cpu_W']) if a.get('cpu_W') else None
        m=float(a['dram_W']) if a.get('dram_W') else None
        rg=round(v-g,6) if g is not None else None
        rgc=round(rg-c,6) if c is not None else None
        rem=round(rgc-m,6) if m is not None else None
        source_key=src or a['source_id']
        row=dict(case_id=k,denominator='扩展案例' if k.startswith('X') else '10个代表配置',configuration=cfg,equivalent_cards=n,scope='一台整机',port=port,cooling=cooling,reference='原文空闲 b' if valid else '无可核原状态点值',grade=grade,grade_N0='D',installed_S0_confirmed=False,N0_W='',n=count,meaning='表内空闲汇总项数，底层点数未知' if valid else '未取中心值',statistic=stat,raw_value=a.get('reported',''),raw_unit=u,raw_qualifier='略高于' if k=='N06' else '=' if a else '',unit='W/节点',low_W='',mid_W=v if valid else '',high_W='',strict_lower_W=v if k=='N06' else '',GPU_all_W=g,CPU_reported_W=c,DRAM_separate_W=m,non_GPU_W=rg,R_GC_W=rgc,after_DRAM_W=rem,alternative_gpu_W=a.get('gpu_alt_W'),alternative_non_gpu_W=round(v-float(a['gpu_alt_W']),6) if a.get('gpu_alt_W') else None,source_id=source_key,source_family=family or source_key.split('.')[0],locator=loc or a['locator'],access_date=DAY,constraint=limit,prohibited='未核定同态全卡S0和同一输入端口，不能自动记为严格N0。禁止将N−G−CPU解释为单一设备。',note=a.get('comment',''),source_note=a.get('auxiliary',''),version='见 source_register.csv 版本或在线核表日期')
        b[k]=row
    for j in (1,2):
        add('N0'+str(j),'Perlmutter 节点%d，EPYC 7763，256GB，4×A100 40GB，4×Cassini'%j,4,'Cray PM 节点总量，经 LDMS 1s','B','表 II 原始静态行，非动态行','含 NIC 的节点侧遥测，非墙端。分卡可辨，进程、交换机和交流转换未对齐。',family='Perlmutter')
    add('N03','vinnana，双 Xeon，4×Quadro RTX 5000',4,'Yokogawa 整机输入','A','表3 原报空闲合计','测试空闲基线可用。未证明每卡 S0。CPU 保留原报 RAPL，未另扣内存。',family='Koszczal')
    add('N04','KIT TOpAS，双 EPYC 7662，8×A100 PCIe 40GB',8,'IPMI 系统总功率','A','测试前4分钟，原文85%分位后跨运行汇总','后台就绪保留，IPMI 大约分钟级更新，原报 ±20 W 不作上下界。替代 GPU 计量不能再加。',family='KIT')
    add('N05','Brookhaven，EPYC 9354，1.5TB，8×H100 80GB',8,'PDU/DCIM 报告为节点','B','1 min 采样的表列中位数','制冷后门另路，未复核出口逐路合表和无上下文。不可平分为GPU。',cooling='机柜后门换热器单列')
    add('N06','ASRock Rack 8U8X-GNR2 SYN，8×B200，10×ConnectX-7',8,'评测整机，端口未详','D','单侧描述','略高于2.9 kW，仅保留下界。未说明零请求和计量时窗。',cooling='风冷',count=0)
    for k,m,cool in [('N07','SR680a V3 / 2×Xeon 8568Y+ / 8×B200','风冷'),('N08','SR780a V3 / 2×Xeon 8568Y+ / 8×B200','液冷'),]:
        runs=historic[(k,)]
        add(k,m,8,'AC WT500 三通道','D','仅负载窗口',f'有{len(runs)}个运行汇总，缺装卡空闲事件，不能用最小点替代。',cooling=cool,loc='audit/previous_server_windows.csv '+k,src='Node1',family='历史研究',count=0)
    add('N09','2×Xeon 8558，2×RTX PRO 6000 Blackwell Server，Qwen3.8-27B TP2','2','BMC/IPMI 含两卡','B','原文平均1245 W乘报告61%，按759W量级','模型持有且不处理请求，CPU深睡禁用。由取整占比推算，非原报绝对值。不得给单卡或改作裸基准。',family='Blackwell')
    b['N09'].update(raw_value='61% × 1245 W',raw_unit='占比和W',raw_qualifier='约',reference='持模整机 b，非裸空闲')
    add('N10','ESC4000A-E12 典型配置加报表 H100 选项','未知','SERT 主机与选件差额','D','条件估算另见 audit/apa_counterfactual.csv','典型配置116.6 W，装卡数与同基准未证，单选件假设179.6 W不计实测或N0。',loc='证书3722090，APA1与典型配置',src='ESTexample.json',family='EPA',count=0)
    add('X10','Charg 8×A100 SXM4 40GB',8,'BMC 节点','B','无 GPU 工作报告值','无 GPU 任务，未证是否留有模型与前端，BMC 未核交流端口。',family='Charg')
    check(b['N03']['R_GC_W']==217.471 and b['N01']['after_DRAM_W']==44.6 and b['N04']['non_GPU_W']==361)
    dump('analysis_server_bases.csv',b.values());save('audit/sert_stats.json',stats)
    return b
if __name__=='__main__':build()
