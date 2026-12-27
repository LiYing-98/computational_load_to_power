"""Generate a human-facing table register, enforcing uniqueness and rectangular UTF-8 data."""
from common import *
import gzip
table={}
def section(folder,program,lines):
    for ln in lines.strip().split('\n'):
        name,fields,base=ln.strip().split(':')
        for n in name.split():
            path=f'{folder}/{n}.csv' if not n.endswith('.gz') else f'{folder}/{n}'
            table[path]=(fields,base,program)
section('audit','src/inputs.py',"""
versions:path:固定公开入口，逐项比对
differences:path field:一项版本差异或一次说明替换
""")
section('audit','src/groups.py',"""
groups requests clock_check:run_id:每个原始作业，时钟精度 µs
folds:fold:一个目标与一种历史口径，比例按目标主机数
splits:scheme target_run history_run:允许与未允许的全部目标和历史组合
""")
section('audit','src/history.py',"""host_sets:run_id:原始作业的机器代号集合""")
section('audit','tests/isolation.py',"""
isolation:fold:每折 13 个方法，摘要应完全相等
boundaries:run_id:每次实际请求的边界和正负对照
""")
section('audit','src/raw.py',"""raw_match:run_id host_id channel:每个输入文件和对应原始列""")
section('audit','src/catalog.py',"""inherited_catalog:catalog local_id:原目录独立命名空间，按重合族去重""")
section('audit','src/decisions.py',"""decision_check:comparison scope:两种历史条件下独立重算的候选与群体""")
section('audit/external','src/external.py',"""
x09:key:单一 CSV 或重复引用，eligible 时同 GPU 时间，报告封装 W
hardware:hardware_config_id:推理 CPU 编目配置级，型号仅作参考
vinnana:id:10 次汇总为一行，时间和功率是论文均值
readback:path:本地原件，字节与摘要
""")
section('audit/external','src/catalog.py',"""other_protected:path_from_workspace:工作区相对路径与原件摘要""")
section('audit','人工审查，见 README.md / reports',"""
search:search_id:一次定向检索或同一问题的一组检索
sources:source_id:每一版本入口或待核线索，不做跨源汇池
fields:source_id field:一组同口径字段
issues:issue_id:一次问题或恢复记录
unresolved:id:一项尚缺的外部验证
acceptance:task:科研任务书每一任务
""")
section('audit','tests/delivery.py',"""rechecks:check_id:复核组，逐项最大绝对差、断言或计数""")
section('audit/independent','tests/independent.py',"""
checks:test tolerance:独立复算比较次数，最差值为绝对差最大的一项
example_histories:run_id model donor:一折中一项历史值，作业等权
example_steps:run_id model quarter:一折内第几个刻钟，从零开始
macro:scheme method view:有支持且有完整刻钟的作业
paired:scheme comparison group:直接可比刻钟作业
physical:run_id:完整作业及各级实际合格箱
recomputed:scheme run_id method:每折有历史的方法
verdicts:comparison group:四种切分收益方向诊断，非验收线
""")
section('figures','src/plots.py',"""
atlas_index:figure_id:作业全图和首轮专题
panels:run_id:每次作业全程与局部
host_key:host_id:每个匿名源代号一行，仅同源可比
""")
section('figures','src/shapes.py',"""observations:run_id:每个面板初判与事后核实""")
section('figures','src/figures.py',"""
examples:figure_id extreme:每对候选在共同支持上最有利及最不利作业
index:figure_id:图题、范围、原始表和条件
""")
section('registry','src/history.py',"""history:run_id:全程或相应历史段按有效秒加权的节点均摊 W""")
section('registry','src/estimate.py',"""
folds candidates parameters:params_id parameter:一组可用历史与一个阶段，跨作业等权。used 表示贡献组
mixture:label:情景权重按在运行节点比例，archive 单列作业占比
""")
section('plans','src/plans.py',"""
balance:plan_id node_or_pool start:互斥原子时段，一个物理节点或独立同质池计一次
windows:plan_id grid_index:窗口实际时长，末窗不补齐，未排期只报功率
summary:plan_id:单个合成计划，不跨计划加总
packing:total_cards label:固定四卡容量下的两种条件分配
cancellation:positive_10W:1000 台人为指定的正负方向构成
""")
section('results','src/meter.py',"""
jobs:run_id:一作业内共同有效秒及所有物理节点
hosts:run_id host_id position:逐机整段或早中晚段，不跨位置相加
windows:run_id scale_s start_s:作业均摊 CPU 与四卡 GPU 的相同有效时间
""")
section('results/meter','src/meter.py',"""
channels:run_id host_id channel:每机每类采集流，原始单位见 unit
cpu_support:run_id mode:全机 CPU 有效交集对照 joint
cpu_windows:run_id scale_s start_s:按同跨度改变掩码，不改变归档筛选
host_windows:run_id host_id scale_s start_s:真实逐机值，分母为共同有效秒
masks:run_id mask block:每种掩码的一段有效区间，端点微秒
seconds.csv.gz:run_id start_s:每秒内共同有效时长，尾秒按实际长度
stages:run_id split_s position:起点至分界或分界至结束，每机权重相同
""")
section('results/shape','src/shapes.py',"""
directions:run_id start_s:连续完整刻钟，abs_product 为两差绝对积 W²
events:run_id sign event_no:主体秒均值上下 10 W 的相邻完整秒事件
excursions:run_id threshold_W sign:按阈值和方向，主体合格秒为分母
job:run_id:作业或首后段，均为事后描述
rhythm:run_id scale_s:主体有效成对秒或分钟，半段另核
selection:test:按规则入选的单个作业或相邻对，分母见 denominator
simplification:run_id method:同一作业事后替代，分钟与刻钟同各自有效时间
steps:run_id width_min rank:在两侧均清晰分离的相邻分钟中排序
""")
section('results/shape','src/shortcycle.py',"""
cycles_second:run_id offset_s:候选秒块，连续结构用无缺口块、替代能量用全部成块有效秒
cycles_phase:run_id offset_s phase_s:无缺口秒块内相同相位
cycles_quarter:run_id offset_s start_s:替代后的每个完整刻钟相对实际变化
""")
section('audit/independent','tests/cycles.py',"""cycles:run_id offset_s:只计跨刻钟截断块，与逐秒替代结果对账""")
section('results/shape','src/details.py',"""
cycle_extremes:run_id cycle:固定候选周期的各完整轮，阶段序号按分钟
hot_minutes:run_id host_id start_s:至少一台超过 360 W 的分钟，同窗列出所有机器
peak_deltas:run_id host_id row0:本作业最强一秒内使用的原始计数间隔，行号从 0 计
peak_host:run_id host_id:同作业最强一秒，每台两列顶层贡献
phase_episodes:run_id from_s:连续高或低相位段，边缘删失单列
phase_jobs:run_id:相位至少三轮的主体分钟，舍弃代价按相同有效秒
phase_profile:run_id phase_min:不短于三轮的相位均值
phase_quarters:run_id start_s:将折叠形态均值化后每个完整刻钟变化
thresholds:threshold_W:逐机完整分钟总数
""")
section('results','src/factors.py',"""factors:factor comparison:各项对照按 sample_unit 解释""")
section('results/factors','src/factors.py',"""
association:business phase scale_s:分业务及阶段，有效秒加权和作业等权两套
between_jobs grids:business nodes:作业均值等权，all 是边际组，勿重复相加
comparisons:comparison:同卡业务或同业务跨机档，全部交叉配对
correlations:run_id scale_s phase:至少三个有效值且两序列有变化
exposure:run_id alias:主机对同次作业中位偏差
host_history:host_id:实际出现过的作业，每台代号统计
host_ranges:run_id:同作业主机极差
leave_host:business nodes excluded:逐台删一敏感性，去掉后无机的作业不保留
leave_host_contrasts:comparison excluded:逐台剔除仍有支持的对照
overlap:left right:每对不同作业一次，重合按源代号
paired_hosts:comparison alias:共用代号两侧先各自平均
pairs:comparison left right:作业交叉对，不等于独立实验数
quarter_pairs:left right start_s:相同业务及规模、同相对刻钟
""")
section('results','src/estimate.py',"""locked:scheme run_id method:一折一法在统一外部时域的分段预测，不含目标""")
section('results','src/score.py',"""
predictions predictions_min.csv.gz:scheme run_id method scale_s start_s:已锁定的入折预测连接原生时间窗，分钟含尾段
job_scores:scheme run_id method period:一作业内按有效秒加权，full 的 MAE 为全程一值
support:scheme run_id method:各作业观测跨度，缺口与有效段缺参分列
host_errors.csv.gz:scheme run_id method period host_id start_s:同次作业内每机实际值及偏差
host_balance:scheme run_id method period start_s:同次作业同步计量，抵消分母为各机绝差和
""")
section('results','src/comparisons.py',"""
coverage:scheme method period:全部请求、可评分机会、直接与服务覆盖分列
scores:scheme comparison support_set method period:共同支持或单法作业等权，电量为算术合计
gains:scheme comparison support_set period axis level:相同作业、尺度、掩码，改善为前者减后者
pairs:scheme comparison support_set period run_id:共同比较中每次作业一行，主对照全尺度及敏感性刻钟
strata:scheme period method support_set axis level:相应分组内有合格窗且有支持的作业
tolerance:scheme method period view tol_W:支持内作业数，分别比较作业 MAE 和最大窗
""")
section('results/sensitivity','src/sensitivity.py',"""
anchors:business scheme period model:各启动设定与 C1 的共同直接支持
cancellation:scheme method support:逐机、逐窗、逐作业、总净值的抵消顺序
composition:run_id:按目标开始时刻排布，严格先结束作业
membership:scheme run_id method:有历史时实际用于参数的代号交集
restrictions:business A B method:同一候选改变历史限制，取可估同一目标
subgroups:business scheme baseline model axis level:按实际入参主机重合或高位代号分层
""")
section('results','src/decisions.py',"""
decisions:scope model:研究判断，改善为共同作业的 MAE 降幅
summary:scheme model view:单候选直接或服务口径的全部合格刻钟
""")
section('tests','tests/contracts.py',"""boundary_cases:case:真实原型与 CLI 每个合成测试""")
section('reproducibility','src/inputs.py',"""protected:project_path:工作区相对路径，字节与 SHA-256""")
section('reproducibility','tests/replay.py',"""
replay_files replay_numbers:path:正式成果和空目录重算的单个文件
""")
def main():
    d=[]
    for file,(key,denom,src) in table.items():
        path=O/file
        if not path.is_file():continue
        opening=gzip.open if file.endswith('.gz') else open
        with opening(path,'rt',encoding='utf-8-sig',newline='') as f:
            rs=csv.reader(f);head=next(rs);idx=[head.index(k) for k in key.split()]
            seen=set()
            for i,z in enumerate(rs):
                assert len(z)==len(head),(file,i)
                t=tuple(z[a] for a in idx)
                if t in seen:raise ValueError((file,t))
                seen.add(t)
            assert seen,file
            units=[unit for k,unit in [('kWh','kWh'),('node_h','节点小时'),('_kW','kW'),('_W','W'),('_us','µs'),('_s','秒'),('_min','分钟'),
                ('_uJ','µJ'),('_pct','%'),('fraction','比例'),('share','比例'),('coverage','比例'),('bytes','字节')] if any(h.endswith(k) for h in head)]
            d.append(dict(path=file,primary_key=key,rows=len(seen),fields=len(head),units='、'.join(dict.fromkeys(units)) or '标识、记录数或见列内单位',
                          denominator=denom,reproduce=src,scope='单位和适用细节见 reports/metric_guide.md'))
    missing=[p.relative_to(O).as_posix() for p in O.rglob('*.csv*') if p.is_file() and '.runtime' not in p.relative_to(O).parts and p.relative_to(O).as_posix() not in table and p.name not in ('tables.csv','files.csv')]
    assert not missing,missing
    put('audit/tables.csv',d)
    print('tables',len(d),'unique records',sum(z['rows'] for z in d))
if __name__=='__main__':main()
