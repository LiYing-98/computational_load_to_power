"""Audited catalogue of scientific tables and protocol records, excluding raw assets."""
from pathlib import Path
import json
import pandas as pd
import pyarrow.parquet as pq

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'00_protocol'
FILES={}
def add(stems,key,source,formula,unit,missing):
    for stem in stems.split():
        assert stem not in FILES
        FILES[stem]=(key,source,formula,unit,missing)

TXT='文本、枚举、布尔、版本号'
W='W、J、s、无量纲比值、计数'
RATE='在线 req/s、离线 items/batch、token、token/s、ms、s、计数'
META='缺信息为 unknown、unresolved 或空值。参考硬件不能替代运行时取证。'
GATE='V 为全边界可信，P 为条件代理，B 为阻断。空集合表示没有对应身份。'
DUR='缺测秒不插值。无有效时长不计算均值。代理测量不外推整机。'
MISS='未观测、门未通过、分母非正或不适用时为空，零为实测或计数。'
SHORT='无合规箱不报均值，1 箱仅均值，2–4 箱可报端点，至少 5 箱才描述分布。'
FIT='未支持的拟合保留原因并留空，绝不回退。稀疏、未见及外推独立标注。'
SCOPE='family label_status window_type is_primary stream scale weighting'
ID='evaluation family candidate'
CONFIG='00_protocol/*.json'
DATA='01_data/window_power.parquet'
RUN='01_data/run_master.parquet'
SENSOR='01_data/timeseries/S_{family}_{cpu,gpu}.parquet'
RAW='NLR 312 v2 原始成员与任务日志'
DESIGN='01_data/design.csv'
D='04_temporal_analysis/'
E='05_simplification/'
PRED=E+'predictions.parquet'
VERDICT='measurement_status mean_power_structure shape_structure_by_timescale demand_response_evidence gpu_mapping_increment hardware_scaling_status state_anchor_status evaluation_scope engineering_approval next_stage_recommendation'.split()

add('analysis_protocol measurement_contract feature_contract temporal_protocol model_protocol','@',
    '00_protocol/任务书 + 冻结设计','研究与计量规则、事件窗、用途限制、网格阈值及评价划分。seed 是随机种子，不是试验次数。',TXT+'、s、W、比例','规则中的数值为预先约定，不能作为结果。')
add('source_versions','@','目录、论文、归档和历史脚本','资源标识、URL、版本与哈希。',TXT+'、bytes',META)
add('external_sources script_lookup','@','外部原始文献及版本库','计量边界、代码定位与适用范围。',TXT+'、bytes','历史采集版本未锁定时不由近邻版本反推。')
add('archive_receipt acquisition_receipt','@','scripts/acquire.py；scripts/source.py','归档校验、文件量及下载预算。CRC 与 SHA-256 用于完整性。',TXT+'、bytes、UTC','不含本地生成量。')
add('archive_inventory','member','ZIP 目录','原始路径、压缩前后字节、ZIP 本地时间及处理状态。','bytes、CRC32、时间','目录项可为零字节。')
add('source_manifest','path','归档、选用成员、参考文件','内容路径、版本、校验与授权依据。','bytes、SHA-256、CRC32、UTC','无适用许可或 ZIP 属性时为空。')
add('design','run_id',RAW+'；scripts/design.py','按调用顺序与原始 ID 关联，先冻结身份、计划需求和主窗。',RATE,'无 vLLM 结果时保留设计键，主窗端点为空。')
add('run_master','run_id',DESIGN+' + server_observations + '+DATA,'逐次运行合并队列快照、主窗资格和排除原因。',RATE+'、覆盖比',MISS)
add('server_log_receipt','@',RAW,'各在线作业的服务日志解析凭据。',TXT+'、计数','离线无服务端快照。')
add('server_observations','session_id line',RAW,'日志行对应运行中、等待中请求快照、累计 HTTP 记录和服务端 token 速率。','s、请求、行、token/s','快照不能重建单次发送或接纳边界。')
add('channel_dictionary','session_id channel_id',RAW,'原始字段和计量域至存储字段的映射、单位与用途。',TXT+'、uJ、mW、W',META)
add('channel_quality','session_id channel_id',SENSOR,'间隔分位数、负差分、缺口时长、有效覆盖和正反向差分相对日志 W 的绝对偏差。','s、ns、W、比例、计数','末行无前向间隔。非对应传感器的诊断留空。')
add('domain_evidence_matrix','session_id domain','日志头、采集代码、reports/external_evidence.md','按会话记录域定义、后端可信边界、纳入或排除依据。',TXT,META)
add('hardware_field_sources','field','硬件资料、日志和配置','逐字段依据与证据等级。',TXT,META)
add('hardware_inventory','session_id','hardware_field_sources.csv + '+RAW,'参考 CPU 配置、进程可见卡数与并行参数。TDP 每颗标称值。',TXT+'、W、颗、核、卡',META)
add('S_rate_cpu S_finite_cpu S_offline_cpu','sample_index',RAW+'；scripts/sensors.py',
    '第 i 个区间功率为相邻累计读数后减前乘 1e−6 再除 dt_s。cpu_W=cpu0_W+cpu1_W，core* 不叠加。','uJ、W、ns、s','末行、无效间隔无合法功率。质量标记保留。')
add('S_rate_gpu S_finite_gpu S_offline_gpu','sample_index',RAW+'；scripts/sensors.py',
    '每卡 mW/1000，四卡求和并按原时标向前保持。','mW、W、°C、ns、s','日志轮询不保证等速更新。缺口不填充。')
add('run_window_manifest','window_id',DESIGN+'；scripts/windows.py','半开事件窗映射、有效资格和嵌套关系。',TXT+'、s','启动记录独立，候选主窗未识别时仅保留可辨识窗。')
add('window_quality','window_id',DATA,'coverage=valid_s/duration_s，主门为共同有效时长至少 95%。','s、比例、布尔',DUR)
add('coverage_sensitivity','family window_type','01_data/window_quality.csv','各覆盖门（90%、95%、100%）的通过窗数。','窗数',MISS)
add('exclusions','window_id',DATA+' + '+RUN,'无法识别主窗或覆盖不合格的逐窗原因。',TXT,'无排除时可无记录。')
add('window_power','window_id',DESIGN+' + '+SENSOR+'；scripts/windows.py','按覆盖秒数积分。共同观测均值=共同 J/valid_s，own 仅各自有效域。分布按时间加权。',W+'、'+RATE,DUR)
add('measurement_gate cohort_manifest','@',DATA+' + channel_quality + 物理证据','测量分支与运行清单、合格主窗、独立启动及排除。',TXT+'、计数、ID',GATE)
add('alignment_receipt','@',SENSOR+' + window_quality','同源会话时钟与正向差分检查、关联授权。','s、W、比例、计数','不对齐不同会话，不按相关峰调时。')
add('upstream_reproduction','run_id','官方聚合、归档原始日志；scripts/upstream.py','复算官方流程与绝对误差，顶层、core 与 GPU 分列。','W、s、计数','仅作历史方法诊断，不能当研究标签。')

add('state_coverage','family state',DATA,'各状态去重运行、会话、主机、配置及有效时长。','计数、s','not_observed 无证据，unresolved 身份不明。嵌套时长不累加。')
add('state_anchor_registry','anchor','测量门、协议与外部文献','独立参照值、可用性与依据。','W、文本','不可用时不使用任务极值替代基准。')
add('state_contrasts','family contrast',DATA+' + state_anchor_registry','difference_W=主窗平均值−参考，relative=差/参考。','W、比例、运行数','无合法参考时不作差。单会话未估计独立置信区间。')
add('hardware_session_summary','session_id',DATA,'合格主窗逐会话 CPU、GPU、两域与重叠量摘要。',W,MISS)
add('contribution_summary','family state metric weighting',DATA,'按 metric 跨窗计量。run、session、duration 分别按运行、会话和有效时间加权。','统计量沿用 metric，CV 无量纲',MISS)
add('historical_comparison','family','CPU/step1 仅历史读取 + '+DATA,'不同来源各自的均值、中位数、样本 SD 与 run_cv。','W、比例、计数','历史会话无法重建，不计算跨来源差值或校准。')
add('window_statistics','window_id',DATA,'relative_imbalance=|cpu0_W−cpu1_W|/cpu_W。逐窗和跨运行统计分开。',W,DUR)
add('window_sensitivity','family alternative',DATA,'同一运行替代口径减主口径，跨运行汇总。linear_gpu 为 GPU，其余为 CPU。','W、比例、计数','无匹配主窗不计算差。均值近零时差值 CV 不稳定。')
add('training_boundary','member',RAW+'，scripts/upstream.py','训练作业边界抽查，整条单节点可观察时段。','W、s、比例、计数','无同口径分阶段对照，不进入推理拟合。')
add('offline_000076_diagnostic','window_id scale bin_id','04_temporal_analysis/multiscale_profiles/paired.parquet，scripts/verdict.py','D21 有效 1 s 箱。relative_s 从主窗起点计算。comparison 只标注图后选取的两个区间。','W、s、J、比例','不补尾箱，不用作状态或训练特征。')

add('field_dictionary','table','scripts/association.py','逐表 C 字段与公式，详见对应项。',TXT,MISS)
for t in pd.read_csv(ROOT/'03_mean_power_association/field_dictionary.csv').itertuples():
    add(Path(t.table).stem,t.primary_key.replace(' + ',' '),t.source,t.formula,t.units,t.missing_or_status)

add('window_index','window_id',DATA,'D 的窗口选择。嵌套窗均有独立键。',TXT,'未纳入的敏感性窗不重复计算。')
add('representative_case_registry','window_id rule',D+'window_index.csv + temporal_metrics','事前分位选例与事后极端值按规则分列。','规则值为无量纲、W 或 W/s','同一窗口可命中多个规则。')
add('cpu gpu paired','window_id scale bin_id',SENSOR+' + '+DATA,
    '按窗首对齐。J 为有效部分积分，W=J/covered_s，coverage=covered_s/(t1_s−t0_s)。',W,'足宽且覆盖至少 95% 合格。尾箱不入分布，paired 不报 native。')
add('scale_coverage','window_id stream scale',D+'multiscale_profiles','足宽、覆盖及实际使用箱数和时长，used_fraction=used_s/duration_s。','计数、s、比例',SHORT)
add('energy_consistency','window_id stream scale channel',D+'multiscale_profiles + '+SENSOR,'比较 all 实测及 used 合格支持域上原生积分与分箱积分。','s、J','无原生亚秒配对，paired 仅 1–60 s。')
add('temporal_metrics shape_failures_over_5W','window_id stream scale',D+'multiscale_profiles','时长加权统计与窗内均值/中位数常量近似误差。失败表以 5 W 为诊断界。',W+'、W/s',SHORT)
add('ramp_metrics','window_id stream scale',D+'multiscale_profiles','相邻完整观测的差值及差/箱中心时差。','W、W/s、计数','跨缺测、状态边界的相邻对不使用。')
add('matched_windows','window_id stream scale',D+'multiscale_profiles + '+SENSOR,'将目标合格箱时间支持投回原生，change=target−native。',W,SHORT)
add('temporal_cpu_gpu_association','window_id scale',D+'multiscale_profiles/paired.parquet','同窗时间加权 Pearson、秩相关和 CPU 对 GPU 斜率。delta 为均值常量绝对误差/两项和。',W+'、W/W',SHORT+' near_constant 任一侧跨度不足。')
add('lag_diagnostics','window_id scale lag_s',D+'multiscale_profiles/paired.parquet','corr(C(t), G(t+lag_s))，正值表示 CPU 在前。仅探索，未移动时间轴。',W+'、W/W','仅 1 s、5 s 授权窗，需至少 30 对且保留至少 80%。')
add('association_summary lag_summary scale_summary_all scale_summary_matched',SCOPE,
    D+'逐窗指标；scripts/temporal.py','逐运行先统计，再按 weighting 汇总。各指标 _n 给有效数，_pXX 为跨窗分位。',W+'、W/s、W/W',SHORT+' 不合格量不参与汇总。')
add('shape_thresholds',SCOPE+' metric threshold',D+'temporal_metrics + temporal_cpu_gpu_association',
    '各门限通过量与比例。','阈值沿用 metric、比例、计数','不代表工程验收。')
add('demand_endpoints_exploratory','family scan_group_id planned_band scale',D+'temporal_metrics + '+DESIGN,'按计划需求两端分层，比较波动及常量近似。','req/s 或 items/batch、W、比例、计数','探索性，不能从端点推断高段机制。')

add('candidate_registry candidate_lock','@',CONFIG+' + '+DESIGN,'候选、用途与划分的冻结凭据。',TXT+'、UTC、SHA-256','未注册方法不能回填预测。')
add('assignment','evaluation run_id',DESIGN+' + 00_protocol/model_protocol.json','condition 按升序 3、8、13…级留出。forward 和 scan 从 condition 开发集再切分。',RATE+'、ID、序位','missing_event_window 无可用主窗。')
add('design_counts','evaluation family role',E+'splits/assignment.csv','按角色计数，区分运行、扫描组及条件。','计数',MISS)
add('qualification','evaluation run_id',E+'splits/assignment.csv + '+DATA,'将预先角色与计量准入逐条核对。',RATE+'、布尔','scope_reason 记录不满足的条件。')
add('training_membership','fit_id run_id',E+'splits/qualification.csv','每个拟合实际训练成员。',TXT,'无训练支持无成员，见参数状态。')
add('development_only','family scan_group_id',E+'splits/qualification.csv + '+DATA,'仅使用主开发角色的描述量。','W、计数',FIT)
add('training_parameters','@',E+'splits/training_membership.csv + '+DATA,'models[] 按 fit_id 定位。常数取左中位数，线性候选以绝对误差最小拟合。','截距 W，斜率 W/W 或 W/(req/s)',FIT)
add('prediction_receipt scoring_receipt','@','scripts/simplify.py','预测及评价冻结时间、对象数量和内容摘要。',TXT+'、计数、UTC、SHA-256',FIT)
add('holdout_predictions_frozen','evaluation candidate run_id',E+'parameters + splits','不含目标的预测，prediction_W=截距+各斜率乘输入之和。','W、req/s、s、布尔',FIT)
add('predictions','evaluation candidate run_id',E+'holdout_predictions_frozen.parquet + '+DATA,'error_W=预测−实测。ape=绝对误差/CPU。delta=绝对误差/(CPU+GPU)。','W、req/s、s、比例',FIT)
add('evaluation_metrics',ID+' support weighting',PRED,'组内同口径误差汇总。coverage=n_scored/n_eval。','W、比例、计数',FIT)
add('per_scan_metrics',ID+' scan_group_id',PRED,'按扫描组列出实际评价与支持范围。','W、比例、计数',FIT)
add('failure_cases',ID+' criterion',PRED,'对各候选及评价切分，按绝对误差、APE、delta 最大值定位运行。','W、比例、req/s、s',FIT)
add('paired_run_errors','evaluation candidate baseline run_id',PRED,'paired_change_W=候选绝对误差−基线绝对误差。','W、布尔',FIT)
add('paired_contrasts',ID+' baseline support weighting',E+'paired_run_errors.parquet','同运行配对，delta_mae_W=候选 MAE−基线 MAE，负值为改善。','W、计数、比例','same_training_scope 为假时仅作跨条件对照。')
add('heldout_scale_errors','evaluation candidate run_id scale',PRED+' + '+D+'multiscale_profiles/paired.parquet',
    '主留出预测对同窗各箱，按有效时长加权。oracle 使用同窗箱均值，仅描述形状。',W,SHORT)
add('scale_evaluation',ID+' scale weighting',E+'heldout_scale_errors.parquet','先算运行误差再按运行或会话等权汇总。','W、计数、比例',SHORT)
add('support_and_thresholds',ID+' scale metric threshold',PRED+' + heldout_scale_errors','阈值内运行数及其权重占比。','阈值按 metric 为 W 或比例、计数','有效支持不足则无比例，不作工程判定。')
add('metric_dictionary','field','scripts/simplify.py','候选、评价与归一化字段说明。',TXT,MISS)
add('reference_power_registry','reference_id','测量门、硬件证据及状态锚点','记录参照值来源、等级与缩放授权。','W、布尔','无独立同域证据不使用标称值代替实测。')
add('normalized_power','window_id metric',DATA+' + reference_power_registry','若授权则 ratio=numerator_W/denominator_W，公式见 formula。','W、比例','无参考或无域证据保留缺失原因。')
add('normalization_summary','family metric',E+'normalized_power.parquet','各方法的可计算数和分布。','无量纲、计数','n_computed=0 时无分布。')
add('scientific_verdict','@','A–E 证据及任务书 §E5','RQ1 至 RQ6 分别登记结论、证据等级、关键数字及路径、范围、不确定性、替代解释和触发条件。',TXT+'、指标沿用原表',
    'supported / partially_supported / unsupported / inconclusive / not_applicable。engineering_approval 默认为 false。')


def inspect(path,key):
    names=key.split()
    if path.suffix=='.json':
        obj=json.loads(path.read_bytes())
        if path.stem=='scientific_verdict':
            assert not set(VERDICT)-set(obj)
        return 1,list(obj),'单文档'
    if path.suffix=='.csv':
        cols=list(pd.read_csv(path,nrows=0).columns)
        frame=pd.read_csv(path,usecols=names,dtype=str,keep_default_na=False)
        n=len(frame)
    else:
        pf=pq.ParquetFile(path)
        cols=pf.schema_arrow.names
        n=pf.metadata.num_rows
        if path.parent.name=='multiscale_profiles':
            # Bin IDs increase within every (window, scale), including across row groups.
            last={}
            for batch in pf.iter_batches(columns=names,batch_size=262144):
                df=batch.to_pandas()
                z=df.groupby(['window_id','scale'],sort=False).bin_id.agg(['min','max','size'])
                assert not df.duplicated(names).any() and len(df)==z['size'].sum()
                for k,lo,hi,_ in z.itertuples():
                    assert k not in last or lo>last[k],(path.name,k)
                    last[k]=hi
            return n,cols,'分块唯一'
        frame=pf.read(columns=names).to_pandas()
    assert not frame.duplicated(names).any(),(path.name,key,frame[frame.duplicated(names)].head())
    return n,cols,'组合唯一'


def main():
    dirs=['00_protocol','01_sources','01_data','02_state_power','03_mean_power_association','04_temporal_analysis','05_simplification']
    out=[]
    for folder in dirs:
        for p in sorted((ROOT/folder).rglob('*')):
            if p.suffix not in ['.json','.csv','.parquet'] or p.name=='data_dictionary.csv':continue
            if any(part.startswith('.') or part=='raw' for part in p.relative_to(ROOT).parts):continue
            if p.stem not in FILES:raise KeyError(p.name)
            key,source,formula,units,na=FILES[p.stem]
            n,fields,status=inspect(p,key)
            out.append(dict(path=p.relative_to(ROOT).as_posix(),primary_key=key,rows=n,key_check=status,
                            fields=';'.join(fields),source=source,definition=formula,units=units,missing_or_status=na))
    pd.DataFrame(out).to_csv(OUT/'data_dictionary.csv',encoding='utf-8-sig',index=False,lineterminator='\n')
    text=HEADER.splitlines()
    for folder in dirs:
        text.extend(['','## '+folder,'','| 文件 | 行数 | 定位键 | 说明 |','|---|---:|---|---|'])
        for r in out:
            if not r['path'].startswith(folder+'/'): continue
            rel=r['path'].split('/',1)[1]
            link=f'[{rel}](../{r["path"]})'
            text.append(f'| {link} | {r["rows"]:,} | {r["primary_key"]} | {r["definition"].replace("|","∣")} |')
    (OUT/'data_dictionary.md').write_text('\n'.join(text)+'\n',encoding='utf8')
    print(len(out),'catalogued documents and tables')


HEADER="""# CPU_step2 科学数据字典

[机器表](data_dictionary.csv)逐文件列出主键、行数、字段清单、来源、关键公式、单位、缺失与状态。复核脚本为 [dictionary.py](../scripts/dictionary.py)。fields 以分号分隔，JSON 仅展开顶层键，@ 表示一个文档。CSV/Parquet 按所列组合键核验唯一，非适用的维度允许为空，如未留组时的 omitted_group。字段中数值 ID 只作标识。原始归档内部、临时文件、报告、图件及复现日志不计为科学表。

## 跨表查询

- 由 run_id 关联设计、运行主表与试验分组。window_id 定位具体事件窗。主窗 is_primary 每个有效运行仅一个。startup 为会话启动记录。entire_observed、interior_80pct、finite_plus_1s 分别是外层、内侧 80% 及平移敏感性窗，不能与主窗相加。session_id、host_id、job_id 分别为会话、主机代号与作业。直接比较以同族同状态为限。
- 由 session_id 定位 timeseries 对应分区。sample_index 是单流行号，不能按行配对两种传感器。样本 t0_s、t1_s 相对会话 origin，事件 [start_s,end_s) 与它同轴。D 分箱 t0_s、t1_s 相对各自事件窗，需加 start_s 才能回到原时标。时间戳是日志本地时钟，_ns 为纳秒，reading_ns 是读取开销。
- rate 为固定时长在线，finite 为固定请求数在线，offline 为离线推理。demand 在前两者对应计划 lambda_config，单位 req/s，在后者对应 batch_size，单位 items/batch。num_prompts 为配置请求数，max_output_tokens 为输出设置，seed 与 repeat 区分输入随机性和重复。scan_group_id 为冻结组，config_id 为不含重复及种子的需求配置。匹配等级 partially_matched 只说明可见条件有限一致。
- 主窗 steady_candidate 是调用起点后 60–240 s。finite 的 inference_active 由 vLLM 结果时间减 duration_benchmark_s 定位，offline 使用执行日志起止。Q_completed 为全程完成数/执行秒数，Q_tok_in/out 为实际输入/输出 token 总数除同一时长。lambda_sent 与 lambda_admitted 需事件证据。running_mean、waiting_mean、waiting_max 和 waiting_positive_fraction 描述窗内快照，分别为运行均数、等待均数、等待峰值和正等待快照占比。缺快照不能记为零。

## 计量和统计

- label_status=proxy_only。_W 为瓦，_J 为焦，_uJ 为微焦，_mW 为毫瓦，_C 在 gpu 通道表示摄氏度。布尔 eligible_C 指任务 C 资格。CPU 代理取顶层 0+1，core 为重叠诊断。GPU 为 NVML 本机四卡和。cpu_logged_W 为日志顶层 W，upstream_sum_diagnostic 为包含子域的历史诊断，overlap_increment_W 为后者减前者。gpu_linear_W 为线性插值敏感性。negative、gap、invalid_dt、nonfinite 等是质量标记，最终看 valid。超过三倍会话中位间隔按缺口处理。
- duration_s 为窗长，cpu_valid_s、gpu_valid_s 分别是两侧有效秒，valid_s 是主窗口表的共同有效秒，missing_s 为未覆盖秒数。eligible_cpu 以 CPU 自有覆盖为准，eligible_pair 以两域交集为准。coverage_90/100 在逐窗表为布尔，在汇总表为窗数。delta_allowed 仍需分母为正。energy_scope 的 observed_time_only 表示只对实测秒积分。cpu_gpu_ratio=CPU/GPU，cpu_share=CPU/(CPU+GPU)，two_component_W 为两项和。cpu0_share=域 0/CPU，socket_diff_W=域 0−域 1。域名称未逐机核实，以上合计均不代表节点。
- SD 在窗内为时长加权总体标准差，跨运行 B 表按归一化权重 w 计算平方离差加权和除以 1−Σw² 再开方。CV=SD/绝对均值，IQR=P75−P25。pXX 为百分位。B 跨运行等权取线性分位，不等权按累计权重中点插值。窗内分位按累计时长左逆。_pct 表示百分数，share、ratio、fraction、coverage、cv、ape、delta 以小数表示。n_ 表示对应支持数量。近常量、缺少分母、未识别事件或缺独立状态时保留原因，不以零补值。
- C 的 pooled、between、within、within_condition 分别为族内运行、组均值、组内中心化和同组同需求同种子中心化。pearson、spearman 为无量纲相关，slope_W_per_W 为 CPU 对 GPU 带截距斜率。每百瓦或千瓦仅换算斜率。原生及多尺度统计、需求响应拟合和预测误差属于不同研究对象。查阅 [C 逐表口径](../03_mean_power_association/field_dictionary.csv)、[D 指标和滞后方向](../04_temporal_analysis/metric_dictionary.md)、[E 评分](../05_simplification/metric_dictionary.csv)。
- E 由 evaluation、candidate、run_id 关联冻结预测与评分，用 fit_id 追溯训练成员。绝对误差为 |预测−观测|，MAE 为均值，RMSE 为平方误差均值开方，bias 为有符号均值，MAPE 和 MdAPE 分别为 APE 的均值和左中位数。support 的 full、in_range、extrapolation 分别为完整评价、训练坐标范围内与至少一维范围外。单会话不作独立外部验证。
- scientific_verdict.json 按 RQ1–RQ6 读取。measurement_status 为计量身份，mean_power_structure 与 shape_structure_by_timescale 分别为均值结构及分尺度形状，demand_response_evidence 与 gpu_mapping_increment 记录需求响应及 GPU 增量。hardware_scaling_status、state_anchor_status 记录硬件迁移和参照，evaluation_scope 给出评价范围，engineering_approval 不能从科学支持等级推导，next_stage_recommendation 是下一阶段建议。
"""

if __name__=='__main__':
    main()
