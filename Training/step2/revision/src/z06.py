"""Generate field-level candidate inputs from named, auditable evidence populations."""
from baseline import S,Z,rows,save
import argparse,statistics as st
from pathlib import Path
from collections import Counter
def load(name):return rows(S/(name+'.csv'))
def evidence():
 pts=load('boards/points')
 ev=[]
 def add(table,key,den,a,col,unit,scope,reuse,claim,weakness,example,stats=None):
  v=[float(r[col]) for r in a if r[col]!=''] if col else []
  label=(f'{col} 中位 {st.median(v):.5g}，范围 {min(v):.5g}–{max(v):.5g} {unit}' if v else '不可估，缺同机完整同步观测，分母没有合格交集')
  ev.append(dict(evidence_path=table+'.csv',group_ref=key,scope=scope,denominator=den,effective=len(a),reuse=reuse,
    coverage=f'{scope}，{key}，有效 {len(a)}/{den}，{reuse}',statistic=col,median=st.median(v) if v else '',minimum=min(v) if v else '',maximum=max(v) if v else '',stat_unit=unit,dispersion=stats or label,
    strength=claim,limit=weakness,counterexample=example))
 core=[r for r in pts if r['phase']=='core']
 add('boards/points','phase=core',len(core),core,'mean_W','W/板','S15a 七种单板的合成主窗','7 块板各 3 任务×3 调用','同板描述','每种卡仅一板，实际供数未覆盖','A10 的 W5 与 W3 接近，H100 上相差约 272 W')
 d=[r for r in load('nlr/dip_jobs') if r['task']=='LoRA' and r['rule_id']=='relative']
 add('nlr/dip_jobs','LoRA、relative、全窗',21,d,'cumulative_s','s','Kestrel 四卡均摊','作业等权，主机复用，起止为观测时间','位置强，原因弱','未取得同步阶段事件','扩散作业中段也有深谷，不能用统一启动时长解释')
 loops=[r for r in pts if r['study']=='boards' and r['work_units']=='1500']
 add('boards/points','study=boards，work_units=1500',12,loops,'seconds_per_unit','s/循环','S15b 合成 ResNet','三卡型各四板，限该批次','原生单位可算','真实词元或成功更新不明','日志循环和成功更新分母不同')
 chains=load('boards/chains')
 add('boards/chains','按 original_job_id 配对',len(chains),chains,'gap_s','s（链间隔）','S15a 检查点链','30 条链均跨板，间隔含不可分等待','仅链内局部','完整业务起止与成败不明','相同恢复设计也有长短悬殊的跨次空档')
 x=[r for r in pts if r['workload']=='W3' and r['gpu_sku'] in ['H100','H200'] and r['phase'] in ['core','steady','resume']]
 add('boards/points','W3，H100/H200，core/steady/resume',18,x,'J_per_unit','J/日志迭代','S15a 单板记录阶段',f'{len({r["hardware_id"] for r in x})} 板，三阶段不可拼成独立作业','同边界能量可核','缺少等质量及完整作业支持','主体功率低的 H200 每次日志迭代电量更高，保存前方向反转')
 for scale in [60,900]:
  a=[r for r in load('nlr/simplification') if r['representation']=='whole' and r['origin_s']=='0' and r['rule_id']=='matched' and int(r['scale_s'])==scale]
  n=sum(int(r['bins_kept']) for r in a)
  add('nlr/simplification',f'whole，matched，origin_s=0，scale_s={scale}',46,a,'weighted_mae_W','W（常值事后 MAE）','S01 每节点四卡均摊',f'{n} 箱嵌套于作业，机器复用','事后对照','没有独立事前定时证据','同箱加低谷仍有变差记录，单刻钟不能验证时序')
 cpu=[r for r in load('nlr/nodes') if r['position']=='full']
 add('nlr/nodes','position=full',299,cpu,'proxy_W','W/机次','Kestrel 顶层 0+2',f'{len({r["host_id"] for r in cpu})} 个主机代号，跨配置复用','仅代理','封装映射、独占与校时未证','N10742981 同时段主机代理极差 65.80 W')
 co=load('results/components')
 for c in ['B_W','R_W']:
  a=[r for r in co if r[c]]
  add('results/components',c+' 有同机完整分表',len(co),a,c,'W/物理机','跨来源分项登记','行含不同端口、设备与复用，非独立机器','不可估','无全机同步证据','有节点输入的记录缺全卡，有 GPU 和 CPU 的记录缺独立整机')
 ac=[r for r in load('node/attempts') if (r['port'],r['multiple'],r['threshold'])==('ac','3','0.95')]
 add('node/attempts','ac，multiple=3，threshold=0.95，mean_W 有值',len(ac),[r for r in ac if r['mean_W']],'mean_W','W/节点','S04 单节点均摊交流尝试','尝试共享会话，配置不同，非独立整机数','仅同端口参考','不同部署无法直接迁移','ML61 原报测点未明，不能归到 AC')
 assert len(ev)==11 and [x['effective'] for x in ev]==[63,21,12,30,18,46,46,299,0,0,121]
 return ev
# A field has its own availability, physical meaning, and consequence of omission.
# Optional final arguments override the default inference and timing.
F={}
def f(key,label,unit,condition,cost,fall,rule='',role='',when=None):
 assert key not in F
 F[key]=(label,unit,condition,cost,fall,rule,role,when)
C='类别'
f('model','模型版本',C,'权重规模与架构可定位','不能确认张量形状和参数范围','按已知模型族列情景')
f('task','训练任务类型',C,'任务目标及数据模态给定','训练与推理或不同任务混组','限同任务子集')
f('method','训练方法',C,'更新参数集合已约定','全参与适配器开销混合','按全参或适配器分别列示')
f('sku','加速器型号',C,'芯片及板型已确定','功率域与显存能力不确定','同系列分规格列示')
f('cards','参与卡数','卡/作业','计划拓扑已知','单板和组功率混淆','只报告单板条件值')
f('mb','每副本微批','样本/副本/微步','各副本等批且按样本计量','单步形状与名义全局批量未知','按微批档列条件')
f('seq','序列长度','词元/序列','序列类负载且策略固定','上下文计算量不定','仅报长度分档','定长取计划值，变长应另报分布','条件必需')
f('prec','训练精度',C,'明确计算精度而非仅存储格式','吞吐与数据移动条件缺失','按精度分别比较')
f('acc','梯度累积次数','微步/更新','等量累积且无非完整尾步','不能确定每更新的微步数','限同累积设置')
f('dp','数据并行度','副本','副本组划分已知','总卡数不能确定副本数','只给每副本工作量')
f('tp','张量并行度','卡/张量组','使用张量切分','通信和单卡形状未定','限单一已知布局','','条件必需')
f('pp','流水线并行度','阶段/流水线','模型按阶段切分','空泡与阶段负载未知','按布局分别列示','','条件必需')
f('bw','额定显存带宽','GB/s','规格与实际板型一致','搬运能力参照缺失','只按板型分组')
f('board','板型',C,'同芯片存在多种封装','PCIe 与 SXM 约束混淆','仅保留芯片级范围')
f('dense','稠密峰值算力','TFLOP/s','精度与稠密口径均明确','缺少同精度容量参照','不换算利用率')
f('cap','默认功率上限','W/卡','具备该型号默认设置资料','无法对照默认限值','额定值只作一般参照，不补实际限值')
f('gb','名义全局批量','样本/更新','所有副本等批、全步、常数累积','无法将微步换为更新','保留每副本微步','每副本微批 × 梯度累积次数 × 数据并行度；张量与流水并行不另乘')
f('clock','实际设备频率','MHz','有同窗设备遥测','无法核对频率偏移','不作频率归因')
f('heat','热限标志','布尔','可读限频原因','不能判断降频来源','列为未控制因素')
f('p','实际主体均功率','W','计量域与阶段边界可核','不能实证比较水平','只给条件参考','同窗能量 J ÷ 有效秒')
f('exclusive','独占状态','布尔','有完整资源占用证据','共享任务功率难归属','只讨论设备总体')
f('stack','软件栈版本',C,'框架与驱动版本可核','算子实现差异难控制','限制在现有版本')
f('supply','有效数据供给速率','样本/s','数据源与预取记录齐全','供数等待难分离','不归因于通信或算子')
f('eval','计划评估间隔','更新/次','按更新数安排评估','不知评估密度','分别设有无评估情景')
f('save','计划保存间隔','更新/次','确认以优化器步为单位','保存配置与批量可能联动','不设独立修正量')
f('recover','恢复计划',C,'存在中断或续训约定','链边界未定','分连续与恢复两情景')
f('path','存储路径类型',C,'已确定本地或共享存储','等待类型无法区分','只给分存储方式情景')
f('sem','框架事件定义',C,'对应版本的事件文档可查','回调与实际执行可能混淆','保留未分类时段')
f('sync','同步点规则',C,'执行策略有同步语义','重叠次序未知','不做互斥分摊')
f('cnt','计划保存次数','次','按更新计，整倍数触发且不含额外末次保存','无法从频率估计次数','只记间隔','⌊终止更新号/间隔⌋ − ⌊恢复更新号/间隔⌋，间隔为正')
f('event','事件相对时刻','s','有可对齐的应用记录','无法把低功率段归到事件','只描述时间位置')
f('duration','实测持续时间','s','可确认计时端点与有效掩码','能量与阶段份额不可重算','报可见时段','结束时刻减开始时刻，另扣无效段')
f('depth','实测低谷深度','W','给定同窗阈值和连续段','不能复核深度','仅报候选发生次数','阈值减段均值')
f('stop','达标停止时刻','s','有明确质量轨迹','结束时间未知','按计划上限分情景')
f('overlap','异步重叠时长','s','有并发事件时间线','可能重复累计阶段','仅核总量')
f('unit','工作单位',C,'循环、更新、图像或词元定义明确','分母不一致','只描述阶段时间')
f('version','框架版本',C,'可查运行环境清单','不知计数器含义','标注实现未核')
f('positions','名义处理位置','词元位置/更新','序列定长，每批相同，未做拼接或填充','不能换算名义词元负荷','按样本计','微批 × 梯度累积次数 × 数据并行度 × 序列长度，等批且每步完整，不折算有效损失词元')
f('overflow','溢出次数','次','日志包含梯度缩放记录','不能核对跳步','按日志迭代报告')
f('retry','重试次数','次','有重试链标记','额外工作量难核','不称净进展')
f('upd','实际成功更新数','更新','有成功标志和恢复去重记录','成功更新分母未证','仅报原生日志单位')
f('tok','实际有效词元数','词元','有逐步去填充计数','无法换算每有效词元','保留名义位置')
f('mask','损失掩码',C,'有样本级监督范围','有效损失分母未知','不评价损失词元效率')
f('steps','计划终止更新号','更新序号','以零为起点，计划终止更新号不小于恢复基数','时长不能由速率推得','另给目标阈值或计划时长','','条件必需')
f('goal','质量阈值','指标原生单位','按质量终止且指标已定义','停止规则不明确','仅给固定步数情景','','条件必需')
f('init','初始权重版本',C,'新训或续训起点可识别','达标路径不同','分冷启动与续训')
f('offset','恢复基数','更新','有检查点续跑','重复计算已完成部分','按新增工作量列示','','条件必需')
f('stage','阶段顺序',C,'对应框架版本','准备与收尾容易遗漏','只给可识别主体')
f('timer','基准计时定义',C,'可核起止事件含义','墙钟与计时窗混用','按单一计时域报告')
f('micro','计划微步数','微步/副本','终止更新号不小于恢复基数，从零开始，无重试或跳步','无法换算循环次数','保留计划更新数','(计划终止更新号 − 恢复基数) × 梯度累积次数')
f('failure','故障次数','次','有运行告警日志','中断来源难核','不扣除故障开销')
f('repeat','重做更新数','更新','恢复前后步号可核','不能判别重复工作','总耗时与净进展分开')
f('release','实际资源释放时刻','时间戳','有调度结束记录','不能识别尾部占用','限应用结束时刻')
f('queue','排队时长','s','有提交与调度记录','端到端服务时间不明','只报占机时间')
f('contention','争用状态',C,'共享资源活动可核','干扰与任务自身混淆','不跨占用条件比较')
f('plan','计划占用时长','s','用时长而非工作量限定','电量缺时间边界','仅在给定工作量情景下核算','','条件必需')
f('meter','目标测点',C,'指定板卡、组或单一设备端口','总量或分项含义丢失','分测点报告，禁止混加')
f('schedule','计划阶段类型',C,'有预先编排的互斥阶段','无阶段类别约束','只给整窗假设')
f('phase_start','计划阶段相对起点','s','有可用的阶段时间表','不能分配阶段到分箱','只给整窗情景','','条件必需')
f('phase_span','计划阶段长度','s','有外部给定的时长假设','不能确定分箱交叠时长','退至全窗平均情景','','条件必需')
f('assumed_w','情景阶段功率','W','由使用者提供假设，禁止代入当次实测','无法从时间独立求电量','不输出数值，仅保留公式','外部情景值，不由观测曲线反推','可选')
f('attain','首次达标步号','更新序号','有指标轨迹且满足终止条件','无法判断质量等价','未达标时留空，记录删失','首个满足指标门槛且经验证的更新号')
f('firstbin','首箱计划交叠时长','s','起点、终点与分钟边界已知','首个分钟可能不足整箱','列不完整箱','min(首箱右界,计划结束) − 计划开始；首尾同箱仅计一次')
f('measure','计量单位',C,'来源文档可查','倍数和功率电量易混','保留原始单位，停止合计')
f('energy','情景电量','kWh','外部情景明示互斥阶段平均功率及秒数','无可积分的条件','报告公式，不报点值','Σ(阶段假设 W × 计划 s) / 3600000，实测代入只作事后核算')
f('observed_E','有效电量','kWh','有同窗有效读数','无法核对能量守恒','不以缺口补零','Σ 有效段 J / 3600000')
f('gap','无效时长','s','具备时间戳和间隔规则','覆盖率不明','标未核覆盖')
f('wait','额外等待时长','s','明确等待边界','端到端电量可能低估','只算观测窗')
f('idle','边界外空闲功率','W','空闲态与部署一致','无法核待机开销','不外推到释放后')
f('outside','边界外用电','kWh','有边界外测量','遗漏辅助设备','仅核声明端口')
f('start','计划启动时刻','带时区时间戳','映射实际日历时段','无法对齐自然分箱','按相对起点分析','','条件必需')
f('parallel','并行布局',C,'给出各并行组分配','节点负荷与卡组不能对齐','限已知布局的单组')
f('zone','结算时区',C,'有明确地点和结算制度','自然箱可能错位','改相对时间')
f('anchor','结算锚点','时间戳','可核站点分时边界','首尾窗口定义不明','保留相对窗口')
f('calendar','分钟边界','时间戳','起点和时区已核','分钟无法落在日历','按相对分钟','由锚点按 60 s 递增并与计划区间求交')
f('tail','末箱计划有效长度','s','有计划结束时刻和箱边界','尾段可能被当完整箱','另列截断','min(末箱右界,计划结束) − max(末箱左界,计划开始)')
f('thr','实测吞吐','原生单位/s','完成量和有效时间同窗','不能核实际进度','计划速率只作情景')
f('bin_e','实测箱电量','kWh/箱','有边界与功率读数','不能重建真实峰位','只给情景均值')
f('delay','排程偏移','s','可比计划与实际启动','重叠时段不确切','按偏移场景分列')
f('drift','跨节点时钟偏差','s','有外部校时依据','跨机相加或定位不可靠','分设备报告')
f('peak','实际峰位偏移','s','有同源分箱和参考峰位','不能估峰出现时刻','保留时段范围')
f('concurrent','并发作业边界',C,'计划在物理设备上叠加任务','共享项可能重复','仅报单作业条件')
f('quarter','计划完整刻钟数','箱','已知起止时刻与结算对齐','有效分析箱数不明','短窗另列','max(0,⌊(终点−锚点)/900⌋−⌈(起点−锚点)/900⌉)，时间单位秒')
f('kept','合格分钟数','箱','分钟掩码已核实','不知刻钟是否同支持','分尺度分别比较','每刻钟核 15 个分钟和刻钟本身')
f('platform','平台型号',C,'明确服务器配置','CPU 基线无从分层','按平台分情景')
f('threads','计划线程数','线程/节点','有 CPU 线程预算','并行度未知','列线程区间')
f('loader','供数方式',C,'可核预处理及预取配置','主机侧供数负担不明','按合成或真实供数分列')
f('poff','参数卸载策略',C,'明确参数驻留位置','CPU 与设备搬运路径不明','不分摊卸载效应')
f('ooff','优化器卸载策略',C,'已约定状态存储位置','主机端更新负荷未知','仅同策略比较')
f('socket','CPU 封装拓扑',C,'平台实装清单已核','不能判断封装是否齐全','降级为通道代理')
f('numa','NUMA 关系',C,'存在可核内存亲和配置','数据通路差异未控','按机器分层')
f('domains','计量域映射',C,'能确认物理范围与子域包含','重复加总风险','不合并未证互斥的域')
f('domains_ok','可加通道集合',C,'通道到封装或子域的映射可验证','代理边界未定','保留逐路值','取互斥顶层通道，删除已包含子域')
f('proxy','实测 CPU 代理','W/机','有累计能量通道','不能核对代理变化','不代替 CPU 实测','同窗互斥顶层能量增量和 ÷ 有效秒')
f('bg','后台活动',C,'有同机后台记录','主任务无法独占归因','报整域范围')
f('host','实际物理主机身份',C,'调度落点经资产台账确认','复用相关性未知','按主机代号描述')
f('installed','实装卡数','卡/物理机','知道实装清单而非申请数','遗漏空闲卡','不给非 GPU 差值')
f('standby','待机情景',C,'定义空闲、驻留或服务态','基线不匹配','列不同待机情景')
f('inventory','设备清册',C,'有版本化资产台账','无法判断未分配设备','不声称完整装机')
f('boundary','供电边界',C,'端口位置和转换关系明确','可能包含机外共享负荷','原报测点单列')
f('n','同步整机输入','W/物理机','实际端口完整且时钟可核','无整机被减数','分别列出已测分项')
f('g','全部实装卡同步功率','W/物理机','每张卡均被同窗计量','未测卡落入残差','只报可见卡合计')
f('c','全 CPU 封装同步功率','W/物理机','完整封装与 GPU 不重叠','剩余项混入 CPU','满足 NG 时仅报 B')
f('b','实测非 GPU 合计','W/物理机','相同主机、端口、窗口，覆盖所有实装 GPU','无法解释非 GPU 总量','不跨机补算','N − ΣG，须使用实测值，归到事后核算','仅事后核算',3)
f('r','实测机内剩余','W/物理机','NGC 同步、全装且分项不重叠','不能剥离 CPU','满足 NG 时退至 B','N − ΣG − ΣC，不分摊存储或通信','仅事后核算',3)
f('syncok','完整同步证据',C,'存在仪表和应用校时回执','相减误差不受控','不算残差')
f('base','站点空闲基线','W/物理机','同机型同服务态可核','静态项不可剥离','不借邻机，非事前必填')
f('periph','外设范围',C,'指定本机存储与通信边界','剩余项内容不清','只给混合剩余项定义')
f('cpu_set','CPU 实装范围',C,'有封装盘点','无法证明封装齐备','只报 CPU 代理')
f('over','域重叠关系',C,'域树与供电链完整','可能重复扣除','不作分项相减')
f('deploy','部署方式',C,'可定位裸机、共享和副本','复用与空闲基线不明','限相同部署模式')
f('top','端口拓扑',C,'有完整表计图','多路及上下游可能重复','按可见端口单列')
f('instances','共享项计数','台','已知物理机落点和共享范围','主机功率重复累计','只列逐机条件','对同时活动的物理机标识去重计数，同机共享项计一次')
f('conversion','端口转换效率','比例','有同次双端口独立测量','不能跨端口换算','保留原报端口')
f('short','计划与实装差额','卡/物理机','分配与盘点均可核','可能忽略未分配卡','不以参与卡推断实装')
# Each tuple follows the five original locators. Fields can be reclassified.
schema=[
('task model method sku cards mb seq prec acc dp tp pp meter','board bw dense cap','gb','clock heat p','exclusive stack supply'),
('model method sku cards meter eval save recover path steps offset','sem sync','cnt','event duration depth','stop overlap'),
('model task mb seq parallel unit sku prec method acc dp','version board','positions','duration overflow retry upd','tok mask'),
('steps goal init offset save model method sku parallel unit mb acc dp','stage timer','micro','upd attain failure repeat release','queue supply contention'),
('steps plan sku cards meter schedule phase_span assumed_w task model method','measure','energy','observed_E gap','wait idle outside'),
('start cards save eval plan meter schedule phase_start phase_span assumed_w sku model method','anchor zone','calendar firstbin tail','event thr bin_e','delay drift peak'),
('start plan concurrent meter cards schedule phase_start phase_span assumed_w eval save sku model method','zone anchor','quarter','kept duration','drift gap'),
('platform threads loader poff ooff','socket numa domains','domains_ok','proxy bg','exclusive host'),
('meter installed standby','inventory boundary','b','n g','syncok base'),
('meter installed cpu_set periph','domains over','r','c n g','socket syncok'),
('platform meter deploy parallel task boundary cards model method','inventory top','instances','n conversion idle','short contention base')]

levels=['用户事前给出','库中查得','有条件推导','运行后才知','仍未知']
roles=['候选必需','可选','可选','仅事后核算','待证']
def validate(out,links,old):
 ids={r['input_id'] for r in out}
 assert len(ids)==len(out) and ids=={x['input_id'] for x in links}
 assert len({(l['source_row'],l['input_id']) for l in links})==len(links)
 assert {(x['source_row'],x['old_target'],x['old_availability']) for x in links}=={(j,r['target'],r['availability']) for j,r in enumerate(old,2)}
 for r in out:
  spec=F[r['feature_key']]
  assert r['unit']==spec[1] and r['feature']==spec[0] and r['availability'] in levels
  assert r['role'] not in ('候选必需','条件必需') or r['availability']==levels[0]
  assert r['required_condition']!=r['omission_cost'] and r['coverage']!=r['dispersion']
  assert all(str(r[k]).strip() for k in 'scope coverage dispersion group_ref feature unit role omission_cost required_condition fallback derivation counterexample evidence_path'.split())
  assert (S/r['evidence_path']).is_file()
def main(out):
 old=load('results/inputs')
 assert len(old)==55 and all(x['omission_cost']==x['required_condition'] and x['dispersion']==x['coverage'] for x in old)
 e=evidence()
 new=[];links=[];extra=[];targeted=[]
 for i,(ev,groups) in enumerate(zip(e,schema)):
  target=old[5*i]['target'];ev.update(target=target)
  t=[]
  for j,g in enumerate(groups):
   row=5*i+j;o=old[row];assert o['availability']==levels[j] and o['target']==target
   for k in g.split():
    label,unit,condition,cost,fall,derive,role,when=F[k]
    # Explicitly separate post-only accounting and conditions.
    time=j if when is None else when
    if k=='gap' or (k=='idle' and i==10):time=3
    if k=='boundary' and i==10:time=0
    if k=='socket' and i==9:time=1
    if i==3 and k=='steps':condition='按更新数停止，终止更新号≥恢复基数，起始基数为零或读自检查点'
    if k in ('eval','save','recover','path','offset','goal','steps','start','concurrent') and time==0:role='条件必需'
    role=role or roles[time]
    if i in [8,9] and time==0:role='口径必需'
    loc=f'T{i+1:02d}_{k}'
    rule=derive or ['读取冻结的作业计划','据设备或软件版本查文档，不当作实测','按条件推导','读取同次执行记录','现有证据不能确认'][time]
    if i in (5,6) and k=='plan':role='候选必需'
    r=dict(input_id=loc,target=target,scale=o['scale'],scope=ev['scope'],feature=label,unit=unit,availability=levels[time],role=role,derivation=rule,required_condition=condition,omission_cost=cost,fallback=fall,group_ref=ev['group_ref'],coverage=ev['coverage'],dispersion=ev['dispersion'],counterexample=ev['counterexample'],evidence_path=ev['evidence_path'],notes=ev['limit']+'。覆盖与离散均指目标参照样本，未估该字段的独立效应。',feature_key=k,
       source_kind=['作业或场站计划','机型及软件资料','依赖上列公式','同次仪表或日志','待补采或待核验'][time],strength=ev['strength'])
    new.append(r);t.append(r)
    reason='按单字段明确时点、量纲和缺项影响'
    if time!=j:reason={'b':'必须实测同窗 N 和全装 G，降为事后核算','r':'必须实测同窗 N、全装 G 和完整 C，降为事后核算','gap':'实际缺测须在运行后判定','socket':'可查封装拓扑，实际封装身份仍须核验'}[k]
    links.append(dict(source_row=row+2,old_target=target,old_availability=levels[j],input_id=loc,reason=reason,old_feature=o['feature']))
  targeted.append(dict(target=target,scale=o['scale'],candidate='、'.join(x['feature'] for x in t if x['role'] in ['候选必需','口径必需']) or '按场景确认条件字段',
   conditional='、'.join(x['feature'] for x in t if x['role']=='条件必需') or '见字段适用条件',strength=ev['strength'],limitation=ev['limit'],minimality='证据不足，未证明充分性或最小性',evidence_path=ev['evidence_path']))
 validate(new,links,old)
 path=out/'results';path.mkdir(parents=True,exist_ok=True)
 for n,a in [('inputs',new),('input_map',links),('targets',targeted),('input_evidence',e)]:save(path/(n+'.csv'),a)
 print('Z06',len(old),'old rows',len(new),'atomic rows',Counter(x['availability'] for x in new))
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('--out',type=Path,default=Z);main(a.parse_args().out)
