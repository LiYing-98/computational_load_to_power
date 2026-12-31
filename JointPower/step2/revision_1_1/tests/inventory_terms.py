"""Approved scenario controls and their owners. No file writes, no imported predictor."""
from pathlib import Path
import re
HOST_LABELS=dict(version='硬件接口版本',source='合成数据来源',formal='正式标记',scenario='硬件档案标签',business_version='硬件对应的业务版本',
    hardware_id='目标服务器设计编号',cards='每台装卡数',gpu_model='目标卡型号',gpu_tdp_W='物理单卡额定电功率',
    cpu_model='目标处理器型号',cpu_tdps_W='目标每插槽额定电功率',cooling='服务器冷却形式',platform='目标平台',
    power_profile_id='整机功率档案编号',limit_W='实际逐卡电功率上限',limit_basis='限值依据说明',sockets_placeholder='业务路数占位标记',
    hardware_source='目标硬件依据',idle='整机闲置功率',standby='整机备用功率',off='关机功率',bare='活动主机空闲卡功率',inactive='活动主机未分配卡功率',
    states_source='状态功率依据',C_W='推理处理器功率',R_W='推理其他用电及训练借用值',donor='训练剩余功率供体',
    difference='剩余功率口径差异',template='训练任务类别',gpu_policy='训练单卡额定值迁移方法',cpu_policy='训练处理器额定值迁移方法',
    source_gpu_tdp_W='训练源平台单卡额定功率',source_cpu_tdps_W='训练源平台每插槽额定功率',basis='训练配置依据')
TOP=dict(scenario_id='业务场景标识',business_version='业务版本',layout_version='排布版本',site='站点配置文件',hardware='硬件配置文件',
    source='推理档案原表',sha256='推理档案原表摘要',basis='推理配置依据',version='接口版本',profile='分组引用的推理档案',L='推理满载预测层级',
    B='推理变负荷系数层级',model_id='模型全名',config_revision='精确模型修订号',adopt_benchmark='采用基准资料授权',gpu_profile_id='参考硬件型谱',
    features_key='特征来源追溯键',ref_id='参考工况追溯键',deployment_id='推理部署号',service_id='服务号',pool_mode='资源池模式',notes='用户情景说明',
    cards='单实例实际卡数',source_row='原始特征行号',hardware_mode='物理额定和推理代理核对方式',
    low='超档借档下调倍率',high='超档借档上调倍率',method='试验规则',only_above='训练最高卡档',aliases='精度等价别名',vocabulary='专业模型精度词表')
SITES=dict(
  site_id='站点标识',facility_id='设施标识',layout_version='排布版本',n_hosts='安装主机数',n_cards='安装卡数',thermal_id='热区标识',
  legacy='旧版路径开关',case_id='制冷工况标识',evidence='证据说明',formal='正式标记',template_note='模板说明',
  length_m='室内净长',width_m='室内净宽',height_m='室内净高',wall_exposed_m2='外墙面积',roof_exposed_m2='屋顶面积',
  wall_U_W_m2K='外墙传热系数',roof_U_W_m2K='屋顶传热系数',solar_area_m2='受光面积',solar_effective_fraction='有效太阳得热比例',
  ach_per_h='换气次数',light_W_m2='照明功率密度',other_sensible_kW='其他显热功率',it_heat_fraction='机房内转热比例',air_volume_m3='空气体积',
  rho_kg_m3='空气密度',cp_kJ_kgK='定压比热',mode='模式',k_C='热容倍率',components='热容构件表',mass_kg='构件质量',alpha='等效参与系数',
  kind='等效设备类型',n_enabled='投运设备数',q_rated_per_unit_kW='单机额定制冷量',p_rated_per_unit_kW='单机额定电功率',
  t_in_rated_C='额定室内温度',t_out_rated_C='额定室外温度',evap_gap_K='蒸发端温差',cond_gap_K='冷凝端温差',
  room_domain_C='室内温度适用区间',outside_domain_C='室外温度适用区间',available_cooling_kW='可用机械制冷量',auxiliary_included='辅机已含标记',
  part_load_factor='部分负荷系数',cop_min_outdoor_C='性能系数计算最低室外温度',enabled='启用自然冷却',Q_limit_kWth='自然冷却上限',
  parameter_source='参数来源',unit_m3_s='单台体积流量',unit_m3_h='单台体积流量',epsilon_net='净换热效率',cp_J_kgK='定压比热',
  dp_eq_Pa='等效压差',eta_eq='等效效率',Vmax_m3_s='总风量上限',Vmax_m3_h='总风量上限',profile='已登记自然冷却档案',
  shared_capacity_kWth='两类冷源共用容量',initial_C='历史初温',normal_target_C='正常目标温度',scenario_band_C='适宜温度区间',
  restore_tau_s='恢复时间常数',ramp_kWth_s='制冷量变化率上限',q_initial='历史初始冷量',dt_s='控制步长',refine_dt_s='稳定性校验步长',
  recovery_tol_K='停用的温差容限',recovery_tol_kWe='停用的电功率容限',hold_s='停用的保持时长',control_mode='动作模式',
  initial_preference='冷源初始偏好',center_C='切换中心温度',half_band_K='回差半带',entry_margin_K='进入裕度',cap_reentry_fraction='回切裕度比例',
  weather_source='气象数据来源',timezone='时区',start='起始时刻',it_boundary='计量边界',parameter_role='参数用途',strategy='冷源优选策略',
  T_C='室内起始温度',Q_prev_kW='上一步制冷量',started='初态已启动标记',id='对象编号',count='投运数量',device='设备型谱',
  unit_W='单台电功率',network='网络设备组',storage='存储设备组',rack_it='机柜共享设备组',optics_excluded='未含光模块标记',
  extra_optics_W='光模块附加功率',total_kW='共享设备总电功率',eta_IT='IT 供配电效率',eta_nonIT='非 IT 供配电效率',aux_kW='辅助电功率',conditioned_zones='受控热区数')
SITE_DEFAULTS={'spec.room.wall_exposed_m2':'2×(长+宽)×高','spec.room.roof_exposed_m2':'长×宽','spec.room.air_volume_m3':'长×宽×高',
 'spec.dx.cop_min_outdoor_C':'15 ℃，compatibility.json','spec.initial_preference':'DX，专业配置','spec.fc.Q_limit_kWth':'省略时不附加此上限',
 'spec.control.initial_C':'由 initial.T_C 派生，旧值仅迁移工具核对','spec.control.q_initial':'由 initial.Q_prev_kW 派生，旧值仅迁移工具核对'}
PREFIX={'spec.room':'机房','spec.dx':'机械制冷','spec.fc':'自然冷却','spec.mass':'热容','spec.control':'控制',
    'spec.strategies.capacity':'容量策略','spec.strategies.fixed':'固定温度策略','initial':'初态',
    'plan.groups.network':'网络','plan.groups.storage':'存储','plan.groups.rack_it':'机柜共享'}
API={
 'source':('业务目录','Path','自动按场景号寻址，inspect 必填；不能改原始安排','business.load'),
 'config':('场景档案','Path','除 inspect 外必须给有效模板名或 JSON','bridge.opt'),
 'out':('轨迹独立目录','Path','模拟必须为新目录，查询与恢复校验完整性','engine.simulate_annual / guard.sealed'),
 'checkpoint':('恢复凭据','Path','仅认该目录最近已提交的断点，resume 必填','guard.pending'),
 'start':('查询起点','ISO+08 / s','必填，业务起点相对整秒或北京时间 ISO 时间串','trace.query_window'),
 'hours':('报告小时数','h','省略取业务全期；正整数且不超过业务期','engine.simulate_annual'),
 'cuts':('断点时刻','s','省略为空序列；互异正整数且小于运行时长','engine.simulate_annual'),
 'stop':('暂停点','s','省略持续至结束；须在断点集合中且早于期末','engine.simulate_annual'),
 'run':('轨迹名称','1','初算缺省 base；非空，最长128字符，试验名需与档位相符。查询省略时读原身份','guard.options / trace.query_window'),
 'cache':('输入索引目录','Path','省略关闭；有缓存也核原表和索引摘要，禁止保存功率预测','business.load'),
 'emit_host_power':('逐机明细','1','缺省 false；布尔，影响导出和身份','engine.simulate_annual'),
 'stress':('试验档位','1','省略不试验，可选 low 或 high。查询和恢复需一致','guard.options / profiles.train_profile'),
 'design':('试验档案','Path','仅在显式试验时允许，缺省使用 configs/stress.json','guard.options / hosts.stress'),
 'seconds':('查询时长','s','省略 900；正整数且查询不得超出计算期','trace.query_window'),
 'host':('主机过滤','1','省略不筛选；必须在登记表中','business.host_trace'),
 'slot':('槽位过滤','1','省略不筛选；绑定主机，零起，不能越界','trace.query_window'),
 'instance':('实例过滤','1','省略不筛选；按业务实例过滤','trace.query_window'),
 'job':('作业过滤','1','省略不筛选；按实际交叠过滤','business.job_trace'),
 'version':('业务版本过滤','1','省略由轨迹核定；指定则须与业务版本一致','trace.query_window'),
 'diagnostic':('诊断模式','1','缺省 false；布尔，已封存但缺项的轨迹需显式开启','guard.sealed')}
CONTEXT={
'model_type':('具体架构标识','用于架构、混合与专家适用性，不能由证明文件名反推'),
'moe_intermediate_size':('单专家中间层宽度','正整数，按架构条件读取，缺时可查模型档案'),
'active_expert_count':('激活专家数','正整数，按架构条件读取，缺时可查模型档案'),
'shared_absence_basis':('无共享专家的依据','仅承认对应模型的冻结实现；无依据不得计算相关派生量'),
'deployment_dtype.dtype':('部署数据类型','先校验全部显式类型，支持 auto 或登记类型，仅在 KV 字节推导时低于显式 KV 类型的优先级'),
'deployment_dtype.kv-cache-dtype':('KV 缓存类型','显式部署信息，auto 则查部署 dtype。不得倒推权重精度'),
'static_deployment':('静态部署指针','须与 GPU 和版本匹配；缺省不取静态部署'),
'planned_lengths':('事前请求长度序列','正整数数组，采用同总体统计并核对显式摘要，单位 token'),
'repeat_count':('统一重复数','正整数，须有长度数组，省略按一次'),
'length_unit':('请求长度单位','只支持 token'),
'length_summary_basis':('长度统计口径','缺省 exact；approximate 或 different_population 不传原摘要及其派生量'),
'std_ddof':('标准差自由度修正','只接受总体标准差，缺省 0'),
'units':('输入单位约束表','只接受规范单位；省略由冻结契约提供'),
'as_of':('信息截止时刻','与预测时刻成对提供，带时区，不得晚于预测时刻'),
'prediction_time':('预测时刻','与信息截止时刻成对提供，带时区'),
'scope':('单实例口径','只接受 instance')}
def field_name(k,names):
    raw=k.split('.'); leaf=raw[-1]
    if leaf.isdigit():
        label=names[raw[-2]]
        return label+('下限' if leaf=='0' else '上限') if raw[-2].endswith('_C') else label+'（序号 '+leaf+'）'
    return names[leaf]
