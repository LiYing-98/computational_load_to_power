"""Investigator judgments, not automated hypothesis tests."""
from common import *
o=outdir()
targets=[
('GPU主体功率','W/板或四卡组','任务与模型版本、训练方式、卡型数、微批、序长、精度','板型、带宽、稠密算力和默认上限','等副本时全局批量=微批×累积×DP','实际频率、热限与主体均值','新平台独占、软件栈和真实供数','同配置重复可观察，异板只给实测范围','同板21对中15对超过极差','A10约150 W三组近同，H100差272 W','boards/contrasts.csv'),
('显著低谷','s、W、相对时间','评估、保存、恢复频率和存储路径','框架默认事件语义及同步点','已知计划与基数时计算预排事件个数','实际时刻、持续时间、实测低谷深度','达标停止和异步重叠','无事件只给位置和范围','21个LoRA作业累计217.30至309.28秒','扩散低谷随规模缩短','nlr/dip_jobs.csv'),
('单位工作量时长','s/原生单位','模型任务、微批、序长、并行及工作单位','版本与硬件规格','定长且不填充时名义处理位置','耗时、溢出、重试、更新成功数','有效词元与损失掩码','仅同边界同单位可比','合成1500循环三型各4板','日志迭代与成功步非等价','boards/points.csv'),
('作业时长','s/链','固定工作量或质量目标、初始权重、恢复步和检查点计划','框架阶段及可用基准定义','固定量可推计划微批数，质量目标不能直接推步数','真实达标步、故障、重做和释放时刻','队列、供数和争用','未给工作量和时长则不可积算','30条恢复链均换板','同保存计划耗时跨2至26秒','boards/chains.csv'),
('电量','kWh/明确测点','工作量或时长、硬件、测点和阶段计划','同边界计量单位','已知各段均值与时长才可按W秒除360万','有效电量与缺口','额外等待、空闲与边界外耗能','缺时长不能由功率推出电量','Qwen主窗18次三阶段对照','H200功率低但每循环能量高，保存前反向','boards/groups.csv'),
('分钟曲线','W/60s','开始时间、卡组、存取及评估安排','调度时间基准','日历边界和首尾截断','真实事件、吞吐与箱电量','延迟、同步和峰值偏移','需独立阶段定时支持','46次共同支持5010箱，整窗中位280.82 W','S04八节点事件法可劣于整窗','nlr/compression.csv'),
('刻钟曲线','W/900s','开始时间、计划长度、并发边界','时区与结算边界','已知时间后才定完整刻钟','完整分钟集合、实际持续时间','跨节点校时与缺口','单箱不能验证峰值','46次334箱，3次单箱','N10743001保留低谷更差','nlr/simplification.csv'),
('CPU代理','W/节点','平台、线程、数据管道、参数及优化器卸载策略','封装拓扑、NUMA和域关系','只加已证明互斥的顶层域','实际代理读数与后台活动','独占及主机差异','可列平台条件范围，不能用GPU实测预测','299个作业节点，62个主机代号','N10742981跨机65.80 W','nlr/cpu_spread.csv'),
('非GPU合计B','W/物理节点','整机端口、装机全卡和待机情景','设备清册与电源边界','同窗N减全卡G，属事后核算','同步N/G','完整同步域和基线','不可从异机差额估算','0个合格NG','论文两机差共变','results/components.csv'),
('机内剩余R','W/物理节点','同机全卡、CPU和外设范围','CPU域清单与重叠','NGC同窗重算N−G−C','实际封装与端口','真实封装身份和同窗支持','不填零，不单独分摊存储或通信','0个合格NGC','CPU代理不能直接相减','results/components.csv'),
('整机输入','W/物理节点','机型、端口、部署、并行、任务和计量边界','装机清单及端口拓扑','同物理机共享项只计一次','整机读取、功率转换与空闲','实装缺卡、共享和站点基线','仅同端口同配置参考范围','S04 AC/DC各121尝试，端口不叠加','不同提交的原报端口未证','node/summary.csv')]
rows=[]
for target,unit,*v in targets:
 for feature,availability in zip(v[:5],['用户事前给出','库中查得','有条件推导','运行后才知','仍未知']):
  rows.append(dict(target=target,scale=unit,scope='限所引平台与证据分支',feature=feature,unit='各字段按主表，目标为'+unit,availability=availability,derivation=v[2],required_condition=v[5],omission_cost=v[5],group_ref=v[-1],coverage=v[6],dispersion=v[6],counterexample=v[7],evidence_path=v[8]))
write('results/inputs',rows,o,True)
jud=[
('H100同板 W5 减 W3 为272.07 W，P05–P95分离；A10仅约0.10 W','有可重复平台，须限定板卡、负载及测法','任务形状和限制可压缩或放大差异','W5与W4只差约2.08 W，且X04同模型存在反向差值','boards/contrasts.csv','合成输入、同型号一板、软件与任务共变','同批异板，真实供数，匹配精度与微批'),
('共同334个刻钟，保留长谷后60/900秒误差中位52.64/12.85 W','优先保留显著变化；平稳主体可试段均值','边界阶段影响短时负荷','N10743001刻钟保留谷52.86 W，高于整窗49.55 W','nlr/simplification.csv','均为事后重构，非预测','外部确定阶段时间，预先规定工程容差'),
('LoRA 2→16节点每节点四卡均值降221.56 W，两档相对线占时−170.10 W、水平−51.46 W','时间结构对全窗差异重要，细分结果依赖阈值','近固定的首段开销在短作业中占比增大','扩散低谷时长下降，固定三档水平项反向','results/closure.csv','并行、批量与收敛共变；无逐作业事件','同条件规模矩阵加加载、评估、通信和收尾标记'),
('合成1500次循环A100到H100为148.75→79.85 s，15.81→13.18 Wh','同单位同边界可分别量化，不支持完整业务时长','较短处理时间可抵消更高功率','W3功率与单位电量反向且保存前排序再变','boards/groups.csv','缺真实成功更新、质量等效和端到端计量','长度扫描和带掩码、恢复基数、成功更新的独立运行'),
('N10742981同窗CPU代理极差65.80 W，合格NG与NGC均0','可描述CPU条件范围及整机端口，不可拆分B或R','后台与卸载可能影响CPU差异','X09部分同机GPU与package仍缺节点输入','results/components.csv','封装计量边界、独占与校时未证','同机同次同步采集交流全卡及全部封装'),
('X04 122条MAIN中，精确卡型模型方法下无重复，增加微批与累积仅105条粗组共同支持','按目标分层询问，资料不足仅列条件范围','控制部署参数可能解释部分差异','有微批分组改善但与累积、模型共变','extension/input_support.csv','没有独立硬件和组合复验','按链、主机板卡和版本隔离复验，待用户审查')]
q=read('results/verdicts',K/'templates')
q[['verified_fact','judgment','hypothesis','counterexample','evidence_path','limitation','next_action']]=jud
write('results/verdicts',q,o)

facts=read('extension/input_support',S)
facts['usable_strategy_rows']=facts.common_rows
facts['interpretation']='同支持粗组内描述；精确模型分层无独立重复'
facts.loc[facts.extra=='parallelism','usable_strategy_rows']=0
facts.loc[facts.extra=='parallelism','interpretation']='仅两种来源措辞，同为4卡TP，不存在可证的第二种策略。原始分组不能用于比较。'
facts.loc[facts.extra.isin(['microbatch_size','grad_accum_steps']),'interpretation']='微批与累积联动，单因素可归因数为0，仅可按组合描述'
facts.loc[facts.extra=='save','interpretation']='保存字段分层，源未给逐次保存时刻与实际执行，模型共变'
write('results/input_checks',facts,o)
notes=[
('Q1','S15a','同板三任务','63 次调用，7板各9次','boards/points.csv','异板及真实供数不足'),
('Q1','X04','方法对照','122 MAIN，90 对含复用','extension/method_pairs.csv','精确组合无重复'),
('Q1','X09','可见GPU','68 可积分，32 八卡、36 单卡','survey/x09_runs.csv','4 项时钟异常'),
('Q2','S01','分钟、刻钟','46 作业，同支持5010/334箱','nlr/retention.csv','无逐次事件'),
('Q2','S15a','保存侧','30调用、120分钟箱','boards/mae_groups.csv','恢复侧仅单箱'),
('Q2','S04','整机阶段','GPT3 AC 3次102曲线','node/phase_summary.csv','64节点LoRA评估不可辨'),
('Q2','X04','压缩导出','122 MAIN共同12720/848箱','extension/scale_summary.csv','原采样峰值不可辨'),
('Q3','S01','节点四卡均摊','LoRA 21、扩散25','nlr/groups.csv','实际独立主机数未证'),
('Q3','S04','LoRA AC','1/8/64节点分别7/10/10次；事件层1与8节点6/10','node/state_groups.csv','会话复用'),
('Q4','S15b','等合成循环','boards计划12次、12块板、每次1500循环','boards/points.csv','无成功步与完整墙钟'),
('Q4','X06','周期事件','51个片段，48个可核完整周期','survey/x06_snapshots.csv','无可积分功率'),
('Q5','S01','CPU顶层代理','299次主机观测、62代号','nlr/cpu_spread.csv','无独立封装验证'),
('Q5','X09','原报package','36个单机观察窗','survey/x09_runs.csv','无整机'),
('Q5','ALL','NG及NGC','均为0','results/components.csv','缺同步全域'),
('Q6','X04','输入增量','MAIN粗组微批×累积105、保存89，精确模型同组合0','results/input_checks.csv','非独立因果证据')]
write('results/question_support',pd.DataFrame(notes,columns='question_id source target observed evidence_path limitation'.split()),o)

d=read('extension/method_pairs',S)
a=d[d.both_main].copy()
a['reported_save']=a.save.ne('Not reported')
z=a.groupby(['method0','method1','reported_save'],as_index=False).agg(pairs=('delta_W','size'),negative=('delta_W',lambda s:sum(s<0)),median_W=('delta_W','median'),min_W=('delta_W','min'),max_W=('delta_W','max'),left_keys=('left','|'.join),right_keys=('right','|'.join))
write('results/save_check',z,o)
print(z.iloc[:,:8].to_string(index=False))
