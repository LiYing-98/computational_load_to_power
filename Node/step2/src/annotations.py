"""Source-specific identity, scope and non-admission decisions."""
from base import *
GAPS={
'P01':'H100 SXM 已有受控多卡与多源基线，睡眠或其他服务需同版本事件',
'P02':'50 W 运维概述无事件，PCIe 350 W 与 SXM 供电不同',
'P03':'NVL 单板与成对套件须分，113 W 采自在启动服务之前且已有后台',
'P04':'云端 H200 仅按匹配平台，不向 NVL 或其他软件推算',
'P05':'NVL 的 GEMM 对照未给上下文，不能用 SXM 估',
'P06':'模型驻留、执行间隙和0GB分配均非在线服务待机，需零请求事件和时钟',
'P07':'B300 有温度和功率概述，进程与内存策略不详，不套 B200',
'P08':'SXM 80GB 有400及500W两种限额，需匹配状态及软硬件',
'P09':'40GB 与80GB卡及限额不同，不以未分版的 A100 描述替代',
'P10':'PCIe 80GB 实测有空闲和合成分配，不跨用 SXM 服务',
'P11':'40GB PCIe 仅核准未运行组均参考。锁频论文未标驻留阶段',
'P12':'系列内不同接口和容量，截图不赋状态，超出近邻的条件拒绝迁移',
'P13':'H800 实测命令输出缺事件，未满足 SXM5 80GB 同策略假设则无值',
'P14':'H20 八卡空显存截图缺时序，新显存与互联配置不从 H100 推',
'P15':'L40S 仅权重与上下文证据无法证明前端清醒或后任务驻留时长',
'P16':'同代 L40S 有状态差异，不能从合成占用推出服务空闲',
'P17':'Falcon 为预热后极短窗，无在线请求清空标志',
'P18':'A10 不能与 A10G 或切片混合，未覆盖的服务不赋值',
'P19':'A30 约27 W 原稿未定义加载边界，不能按其他 Ampere 迁移',
'P20':'A40 无进程与数据驻留分开，未核实真实服务事件',
'P21':'仅规格、选项差和无关型号。板限额不同，缺同态实测',
'P22':'T4 视觉模型加载与容器后驻留不等于服务清醒空闲',
'P23':'三卡混合主机只可用两张 V100 的报告点。SXM2、V100S 不混用',
'P24':'服务器版只接受有版本的具体试验，Max-Q 和工作站曲线不迁入',
'P25':'仅见故障分析中 benchmark 前空载，服务域未核',
'P26':'MI250X 整模块与双 GCD 不能混用。尚缺同状态 ROCm 服务计量',
'P27':'MI300X 仅有脚本前 SPX 物理卡遥测，近空闲任务仍在执行，MI325X 混部不迁移',
'P28':'MI325X 只取报告中未分配卡，受测功率上限与持模状态不详',
'P29':'MI350X 未锁定同态实测，勿与 MI355X 合用',
'P30':'MI355 简称与异常热状态不足以核定 MI355X 的具体工况',
'P31':'Max 1100 仅有厂家 Idle 项，未披露服务与时长',
'P32':'Max 1550 的 OAM 与 Max 1100 PCIe 不同，不能借其规格给值',
'P33':'910B3 已知未部署，npu-smi Power(W) 缺整板归属证明，另见芯片域观察',
'P34':'910C 版本、整板与逻辑编号未对齐，未见有效同态整板值',
'P35':'310P3 观察列不可读，310P 系列板/芯片数待确认',
'P36':'MLU370-X4 27W 无状态事件，未确认其他变型',
'P37':'MLU590 有产品信息，板型与监测域不明',
'P38':'Z100 给定开测前空载，Z100SM 非同一可核变体，缺服务事件',
'P39':'海光 HCU 表未标明确 SKU，无法映射 K100_AI',
'P40':'BI-V100 有显存占用，0% 利用率无对应事件',
'P41':'MR-V100 约26GB已占用，无法区分服务与其他进程',
'P42':'MTT S4000 有规格与使用记录，无匹配负载状态的空闲功率',
'P43':'BR100 仅产品发布及规格线索，实物版本与空闲测量均待核'}
ACCESS={
'Z100SM.html':'访问验证页，只有检索摘要',
'A100lenovo.html':'本地为导航页，核型用检索结果',
'A800PCIe.html':'本地为导航页，核型用检索结果',
'H800spec.html':'本地为导航页，核型用检索结果',
'A100PCIespec.html':'本地为导航页，核型用检索结果',
'Perlmutter.pdf':'网页PDF已核表，独立下载403，事实见server_extract.csv',
'KosDOI.pdf':'网页PDF已核表，独立下载受限，事实见server_extract.csv',
'SupermicroB.html':'仅检索结果，独立下载403'}
FAMILY={'SglSame.html':'Vadari','AMDPartition.html':'AMD','AMDAPI.html':'AMD','AMDaccept.html':'AMD','Dynamo.pdf':'DynamoLLM','Dynamo_pre.pdf':'DynamoLLM','AgentPower.pdf':'Blackwell','OLCF.pdf':'Frontier','MI250.md':'HPE','MI250ORNL.pdf':'Frontier辅助资料','DT.pdf':'Frontier模型','Qwen4.pdf':'QwenNVL','ModalGPU.html':'Modal','NERSC.html':'NERSC','NERSC-SXM.html':'NERSC','KosDOI.pdf':'Koszczal','Perlmutter.pdf':'Perlmutter','lean.csv':'LeanLM','lean.html':'LeanLM','RTXsg.md':'MaxQsg','vultrM.html':'VultrAMD','vultrMem.html':'VultrAMD','vultrReq.html':'VultrAMD','H800sxm.html':'NVIDIA','cuda_current.html':'NVIDIA','Z100SM.html':'Z100SM'}
def normal_source(name,default):
    if name.startswith('Falcon'):return 'Falcon'
    if name.startswith('Qwen-'):return 'QwenNVL'
    if name.startswith(('A4_','A4r','A4arc')):return 'MLSysim'
    return FAMILY.get(name,default)
def label(params,stage):
    for p in params:
        src=p['source_id'];pid=p['parameter_id'];d=p['device_id']
        p['target_measured']=p['grade']!='C' and p['evidence_type'] not in ('厂家规格近似','论文推算')
        p['measurement_status']='目标无实测，供体假设' if p['grade']=='C' else '厂家规格，缺底层实测' if not p['target_measured'] else '条件内实测' if p['grade']=='A' else '来源报告或实测派生，条件近似'
        p['grade_at_entry']=p['grade']
        p['independent_units']='来源未核'
        if pid.startswith('A1_'):p['independent_units']=str(p['equivalent_cards'])+'张同组卡'
        if pid.startswith('A4post_'):p['independent_units']='1张实体卡，三次重复'
        if pid.startswith('OFF_'):p['independent_units']=str(p['n'])+'张实体卡'
        if p['grade']=='C':p['independent_units']='目标0，仅供体'
        if pid=='A4post_P04' and stage>=2:
            p['grade']='A'
            p['applicability']='同一实体卡3次，任务后持模。以 ModalGPU.html 的全平台 H200 SXM 说明及原始清单核型，不转 NVL。'
            p['grade_change']='第2轮确认 Modal SXM，原值不变，未新增观测'
        if p['evidence_type']=='报告区间':
            p['range_definition']='原报区间，中点只作情景，不是观测均值'
            p['sample_meaning']='1个来源区间，底层读数与独立重复数未披露'
            if pid=='X07':
                p['scope']='双卡合计折算';p['raw_unit']='W/两卡合计'
        if p['evidence_type']=='整组折算':
            p['scope']='整组均分，不是逐卡读数';p['raw_unit']='W/'+str(p['equivalent_cards'])+'卡合计'
        if pid in ['E14','E15','F05','F06']:p['scope']='分卡读数先求和再按卡数折为平均'
        if src=='Execution.pdf':
            p['version']='驱动575.51.03 / CUDA 12.9 / DCGM 3.3.9，附表为集群清单'
            p['power_limit_W']={'P01':700,'P15':400,'P06':1000,'X14':300,'X15':300}.get(d,'')
            p['extra']='文内样本清单与附录装机清单数量不同。限额仅附表静态项，不能推回每笔采样或用装机数作样本量。'
        if pid=='F12':
            p['power_limit_W']=750
            p['independent_units']='1台8卡，同一开测前截图'
            p['scope']='八卡分别报告，按物理 socket 求和'
            p['ownership']='SPX，主机其他进程未完全核查'
            p['hypothesis']='AMDPartition.html 示 SPX 为每个完整物理GPU一项。按 AMDAPI.html 的 socket 设备级遥测作条件模块近似，不含 UBB 另计的节点级量，不承诺含全部板电路。'
            p['extra']='参照 AMD 官方物理 socket 与分区说明及 amdsmi_get_power_info 核查端口。仅代表报告中的 ROCm SMI 口径。'
        if pid=='X12':
            p['power_limit_W']=450;p['cooling']='风冷'
            p['hypothesis']='按作者空闲定义视作未分配卡，四张等值，中点为情景。'
            p['scope']='假设四卡同处报告的空闲区间'
        if pid in ('X13','X14','X15'):
            p['recorded']='2026年10月上旬'
            p['version']='驱动615.71.09 / CUDA 13.4 / llama.cpp 391fac1'
            p['independent_units']='同一实验配置，不按3台主机计'
        if pid=='F04':p['hypothesis']='实际测量与论文评估系统同属40GB SXM4，未证明同一实体。'
        if pid in ['E06','E07']:p['hypothesis']='假设文中 H200 对应 SXM，而非 NVL。'
        if pid=='F03':p['hypothesis']='厂家 Idle 项按默认无计算进程解释。无底层实测点。'
        if pid in ['F05','F06']:p['hypothesis']='论文静态基线按未分配卡近似，非严格无上下文证明。'
        if src.startswith('A4_') and pid.startswith('A4engine_'):
            p['applicability']+=' 仅保留复现原汇总，正式表见分限额 OFF 条目。'
        if p['grade']=='B':
            p['bias_note']='若存在热态、后台工作或未降频，参考可能偏高。对更重驻留或更高时钟可能偏低。条件差异见适用限制。'
        elif p['grade']=='C':p['bias_note']='迁移偏差方向未知，供体离散度不包含硬件变化'
        else:p['bias_note']='针对本条件直接参考，样本外误差未知'
        p['planning_W_rounded']=math.floor(p['mid_W']+0.5)
        p['usage']='条件直接值' if p['grade']=='A' else '近似初筛' if p['grade']=='B' else '仅方案敏感性'
        if pid in ('E06','E07','F04','F05','F06','E16','F03','F12'):p['eligibility_note']='假设成立才可近似，严格核型或零上下文要求下须排除'
def archival(seed=True):
    if not seed:return
    paired=[];used={}
    for i in (2193,2198):
        pre='A4seed%d_'%i
        a=json.loads((RAW/(pre+'summary.provenance.json')).read_bytes())
        check(a['summary_sha256']==sha(RAW/(pre+'summary.csv')))
        check(a['plan_sha256']==sha(RAW/(pre+'plan.json')))
        used[i]=set(k['gpu_uuid'] for k in a['runs_used'])
        for x in read(RAW/(pre+'summary.csv')):
            if x['phase']=='prefill':
                paired.append(dict(seed=i,study=pre+'summary.csv',config=x['config_id'],device=x['device'],W=x['idle_power_w']))
    check(used[2193]==used[2198] and len(used[2193])==12)
    dump('audit/paired_seeds.csv',[dict(device=a[0]['device'],config=c,seed_2193_W=a[0]['W'],seed_2198_W=a[1]['W'],delta_W=float(a[1]['W'])-float(a[0]['W']),note='同一批卡的两份摘要，组合内比较，未加入新独立设备或模型参数')for (c,),a in groups(paired,'config').items()])
