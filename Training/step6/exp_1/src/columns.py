"""Column-level physical units, time basis and null census for reproducible public tables."""
from common import *
times={}
for key,names in [
 ('登记或设计条件，无采样时间','boundary equipment field_roles parameters models catalog index acceptance failures data_sources hardware_sources sources history inherited holdouts independent changed official regression epa_fields epa_keys epa_support dual9554 h100_options'),
 ('同一规划平均尺度，容量情景不代表瞬时峰值','critical stair hand budget feasibility conversion_budget rail_cutoffs'),
 ('论文单工况平均，秒数为表列时长','condition_groups condition_levels eight_card literature_overlap literature_check paper_allowances paper_deletions paper_pairs paper_summary shares'),
 ('电源实验室负载点或稳态假设','psu psu_lab psu_points coupling'),
 ('逐行duration_s，年度为8760小时','effects'),('同一原始时间轴，合成900秒','peak_control'),
 ('逐行给定作业、窗或计量路径','measurement coverage visual_support'),
 ('逐作业共同观测段，含短尾','host_energy energy runs slots raw_recheck'),
 ('以全组共同起点为零，名义900秒，短尾另列','host_quarter quarter'),
 ('作业起点锚定4×900秒，按有效秒','hours'),
 ('2025年9月调度分区，UTC与当地时钟对照','jobs month_control anchor_pairs'),
 ('逐作业共同段及其合格刻钟、小时','known_groups known_comparison support'),
 ('joint为共同段，q为刻钟，h为四个合格刻钟','known_thresholds'),
 ('以各目标作业预测起点作截断','historical_cutoffs'),
 ('原始跨度与两钟相同完整支持','eagle_span eagle_support'),
 ('scale_s指定900或3600秒，记录内均值诊断','eagle_shape eagle_long eagle_segments'),
 ('日程真实交集或快照，缺时长无电量','plans trials')]:
 for n in names.split():times[n]=key
units={}
for unit,fields in [
 ('台','planned_nodes agents_per_job hosts_per_job max_hosts nodes nodes_requested gpu_nodes_occupied matched_meter_nodes unknown_hosts complete_hosts'),
 ('台或台次','hosts'),('卡','installed_cards slot_count_recorded gpu_requested slots'),('个','n_cpu n_dimm n_ssd n_hdd n_psu n_redundant count_12 count_54 PSU_count'),
 ('刻钟数','nominal_q L95 Lfull common_q paired_q job_q host_q matched_N_job_q matched_N_host_q n_q'),
 ('整小时窗数','job_h n_h common_h job_h4q host_h4q paired_h4 aligned_4q'),('节点小时','unknown_node_h'),
 ('节点秒','node_q_s'),('V','rail_V'),('Wh','max_Wh_difference'),('W','conversion_W_at_cap max_W_diff'),('J','max_J_diff'),
 ('W/台','GC_proxy_W_per_node parts_W_per_node C_proxy_W_per_node G_W_per_node measured_parts_W_per_node covered_dc_W_per_host'),
 ('kW/(W/台)','unit_kW_per_W inventory_unit_kW_per_W'),('kWh/(W/台)','unit_kWh_per_W inventory_unit_kWh_per_W'),
 ('%','pct_N abs_pct_Nstar mean_abs_pct_reported_N'),('s','seconds_q nominal_seconds old_seconds'),
 ('1，比例','common_fraction_of_span covered_fraction assumed_efficiency eta12 eta54'),
 ('秒级或亚秒时间戳，UTC','scheduler_start_utc scheduler_end_utc submit_utc'),('时间戳，组件当地时钟','stream_anchor_local stream_end_local'),
 ('UTC日期或来源登记日期','access_date'),('按原列unit','low value high raw_value'),('按原列input_unit','source_value'),
 ('标识或序号','i idx key id row_id session pd_id order attempt priority slot_in_log first_true_peak_i first_surrogate_peak_i first_Bstar_peak_i option number'),
 ('标志','author_final approved usable_as_default independent prior_exposure verified exclusive_verified confirmed_inventory'),
 ('按来源说明','memory storage internal_network power_supply conversion_to_W_per_node'),
 ('计数','n configurations product_ids platforms with_H prior_flags confirmed_training cases test_cells donor_min improved worsened within1 within3 within5 rows independent_jobs_verified count negative_count records windows parents codes blocks shifted_peak_count completed timeout paired_records paired_parents paired_blocks multi_q_records multi_h_records pass_count max_jobs job_id_matches stream_count shared_job_count other_jobs_positive_intersection host_job_intersections undated_or_nonpositive_same_hosts complete trained_residual_labels independent_groups donor_rows donor_hosts matched_branches host_attempts losses NG_only runs start_spread_lt_100ms tail_ge855 match both_absent different end_precedes_start_local same_configuration also_disjoint_codes read_time_verified confirmed_independent_hardware qualified_donors total_units excluded material_count qualified_labels distinct_job_id present zero positive negative raw_Wh_nonempty shared_nonempty instances raw_logs max_independent_jobs')]:
 for field in fields.split():units[field]=unit
def unit(name,k,values):
 if k=='active' and name in ('condition_levels','paper_deletions'):return '工作卡数'
 if k=='APA_H100_positions':return '认证表选件位置序号'
 if k=='missing' and name=='month_control':return '缺失记录数'
 if k=='n' and name=='hand':return '台'
 if k=='order'and name=='holdouts':return '隔离顺序类别'
 if k=='agents_per_job':return '物理台/完整作业'
 if name=='coverage' and k in ('eligible','total'):return '按本行unit计数'
 if name=='holdouts' and k=='eligible':return '计数'
 if name=='plans'and k=='unknown_node_h':return '节点小时'
 if name=='known_groups'and k=='n':return '作业数'
 if name=='eight_card'and k=='n':return '台'
 if name=='boundary'and k=='count':return '见设备适用条件'
 if k=='summary_max_abs':return '对账中各原单位的最大数值差'
 if k in units:return units[k]
 if k.endswith('_group'):k=k[:-6]
 for suffix,kind in [('W','W'),('kW','kW'),('kWh','kWh'),('Wh','Wh'),('J','J'),('pct','%'),('GB','GB'),('us','μs'),('s','s'),('h','h')]:
  if k.endswith('_'+suffix):return kind
 if values and set(values).issubset({'True','False','true','false'}):return '标志'
 return '文字、分类或标识，无量纲'
notes={'G':'全部实装卡','N':'整机全部输入','R':'整机扣卡与完整封装','R_proxy':'整机扣卡与代理','C_proxy':'顶层0+2代理','B':'非GPU，含CPU',
       'Bstar':'仅Eagle的双钟诊断差额','Nstar':'仅Eagle的iLO诊断','W':'有功功率','bias':'估计减对照','net':'有符号净差'}
def explain(name,k):
 special={'common_h':'四个对齐共同刻钟的组数','job_h':'四个合格作业刻钟的组数','n_h':'组内候选小时数','remaining_W':'总容限扣减或单项容限，负为缺口',
 'limit_R_W':'对应预算允许上限','critical_R_W':'余量临界线，未作运行估计','critical_W':'同尺度容量限额','unknown_node_h':'整机未闭合的节点小时',
 'eligible':'按目标与证据门槛判定或计数','prior_exposure':'历史已见，不能当盲样本','author_final':'1为作者终表保留，0为未保留','operating':'运行条件',
 'i':'以各段起点为参考，原表序号','grade':'工程、情景、历史或未解决，见本行证据层','approved':'全部未签发','G_includes_idle':'全卡边界不剔除非工作卡',
 'agency':'证据归属','parameter_id':'参数登记键','low':'只在有对应下界时填写','high':'只在有对应上界时填写','value':'相应口径的点值，缺失不代表0',
 'mask_sha256':'有效区间记录摘要','scope':'计量或对照范围','source_ids':'回查audit/sources.csv，按分隔符拆分','source_id':'回查audit/sources.csv',
 'H_by_protocol_W':'认证条件基础量，不是运行剩余量','active':'工作卡数或工况标记','complete':'完成状态计数，非独立硬件数','clock':'L为当地、Z为原始Z，未择优',
 'status':'具体状态见相应方案、计量或程序上下文','slot_in_log':'逻辑槽号，非设备序列号','readable_at':'预测起点时可读证据缺失',
 'aligned_4q':'作业起点对齐四个连续合格刻钟的组数','losses':'相邻共同有效区间之间的空隙数','shared_nonempty':'共享字段非空记录数','NG_only':'仅整机与全卡成对记录数','nominal_us':'完整900秒或未补足的短尾','first_true_peak_i':'首次原峰窗序号'}
 if k in special:return special[k]
 for t in ('R_proxy','C_proxy','Bstar','Nstar','G','N','B','R','bias','net'):
  if re.search('(^|_)'+t+'(_|$)',k):return notes[t]
 return '按本行单位和时间尺度读取'
def main():
 out=[]
 for d in ('results','audit','tests','config','figures'):
  for f in sorted((B/d).glob('*.csv')):
   if f.name=='columns.csv':continue
   name=f.stem;rr=rows(f);assert name in times,name
   for k in rr[0]:
    v=[r[k]for r in rr if r[k]!='']
    out.append(dict(path=f.relative_to(B).as_posix(),column=k,unit=unit(name,k,v),time_basis=times[name],meaning=explain(name,k),
        records=len(rr),nonempty=len(v),empty=len(rr)-len(v)))
 table('audit/columns.csv',out)
 print('fields',len(out),'tables',len(set(x['path']for x in out)))
if __name__=='__main__':main()
