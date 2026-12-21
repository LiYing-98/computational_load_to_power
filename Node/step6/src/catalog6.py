"""Aggregate per-study metadata, validate file contents, and publish a complete schema."""
from base6 import *
from collections import defaultdict

def sources(out):
    meta=defaultdict(list)
    for p in sorted((out/'audit').glob('*_sources.csv')):
        for r in rows(p):
            meta[r['path']].append(r)
    raw=out/'audit/raw_inputs.csv'
    if raw.exists():
        for r in rows(raw):meta[r['path']].append(r)
    orig=R/'.runtime/upstream.json'
    before=js(orig) if orig.exists() else {r['path']:r['sha256']for r in rows(R/'audit/sources.csv')}
    before.update({r['path']:r['sha256'] for r in rows(R/'audit/cache_before.csv')})
    pinned=rows(R/'audit/pinned_inputs.csv')
    assert len(pinned)==33
    for r in pinned:meta[r['path']].append(dict(key='path',use='执行包 33 项基线',sha256=r['sha256']))
    folder=N/'step5'
    pub=folder/'reproducibility/public_manifest.csv'
    meta[rel(pub)].append(dict(key='path',use='5.2 文件清单'))
    manifest=rows(pub);assert len(manifest)==504
    for r in manifest:
        meta[rel(folder/r['path'])].append(dict(key=r['role']+'/path',use='Step5.2 全量摘要与 review 校验',sha256=r['sha256']))
    paths=[]
    for k,v in sorted(meta.items()):
        p=ROOT/k
        assert p.resolve().is_relative_to(ROOT) and not p.resolve().is_relative_to(R)
        h=digest(p)
        assert h==before[k],k
        for d in v:assert not d.get('sha256') or h==d['sha256'],(k,h,d.get('sha256'))
        def concat(field):return ' | '.join(dict.fromkeys(str(d[field]) for d in v if d.get(field)))
        name='/'.join(k.split('/')[:2]) if k.startswith(('CPU/','Node/'))else k.split('/')[0]
        version={'Node/step5':'5.2 / 5.1 schema','step8':'frozen final fit','step8_exp_1_2':'B3 locked'}.get(name,'local frozen')
        paths.append(dict(source=name,path=k,sha256=h,bytes=p.stat().st_size,version=version,key=concat('key'),use=concat('use'),
             enters_prediction=any(yes(d.get('enters_prediction'))for d in v),baseline_match=True))
    write(out/'audit/sources.csv',paths)
    print('Source identities',len(paths))
def dictionary(out):
    seen=defaultdict(list)
    for p in sorted((out/'audit').glob('*_dictionary.csv')):
        for r in rows(p):
            seen[p.stem.split('_')[0],r['field']].append(r)
    defs={}
    def reg(names,unit,calculation):
        for k in names.split():defs[k]=(unit,calculation)
    reg('info_mode','类别','P 事前，K 独立更早同机标定，X 回查')
    reg('formal','布尔','正式许可，计算或检查通过不产生授权')
    reg('observed_event','布尔','是否有真实动作证据')
    reg('kind','类别','结果性质或契约特征类型')
    reg('status support_status support','类别','业务返回或邻域状态，绝对评分为全体、去重离线参考或可答参考')
    reg('task model model_id gpu_model','类别','任务、模型、卡型按已锁定配置逐项登记')
    reg('installed active gpu_count','张','实装、参与或模型卡数')
    reg('level levels first_level','类别','所用、覆盖及最早可获得的绝对模型层级')
    reg('columns','列','该层事前列数')
    reg('artifact origin','路径','工件或来源文件的仓库相对位置')
    reg('fit_id pair_id paper_row_id ref_id case_id prediction_key','键','冻结拟合、非自配对、原运行、部署参考、操作示例或推理唯一键')
    reg('algorithm target_strategy','类别','锁定算法和训练尺度，导出均已还原总量')
    reg('method source','类别','工件、冻结表、历史回放或分项声明来源')
    reg('transfer_validation_status','类别','固定部署外部到达率迁移验证状态')
    reg('feature unit source_columns formula availability na_rule unknown','契约','冻结特征名称、单位、派生式、来源列、事前可用性与缺失规则，或核算式')
    reg('B3_needed','布尔','相对 API 的七个必要字段之一')
    reg('sha256','摘要','冻结工件字节 SHA-256')
    reg('api_k offline_k','倍','当前 API 和历史离线预测功率比')
    reg('diff','倍','API 减冻结离线比值')
    reg('measured_power_input measured_W_input W_passed actual_label_input labels_in_X','布尔','是否将实测功率标签作为模型输入')
    reg('group_hat_W pred_W','W','已还原的充分供应组功率预测')
    reg('actual_W','W','充分供应窗口实测能量除时长')
    reg('frozen_W','W','原 y_pred_total 直接取组总量')
    reg('diff_W max_diff_W','W','重放减冻结输出或最大绝差')
    reg('n models n_models','个','去重运行或模型数')
    reg('weighting','类别','逐运行等权或模型内等运行再等模型')
    reg('error_W bias_W','W','预测减实测，有权重时取平均')
    reg('mae_W','W','加权平均绝对误差')
    reg('mape_pct','%','加权平均绝差除各自实测值的百分数')
    reg('rmse_W','W','加权均方误差开方')
    reg('p90_abs_W max_abs_W','W','绝差加权经验分布 90% 分位或最大值')
    reg('regime','类别','充分供应参考或变负荷')
    reg('rho from_rho to_rho','倍','目标或变化两端的请求率与参考率之比')
    reg('rho_origin','说明','历史吞吐代理或事前需求情景')
    reg('overload_ratio','倍','超过参考容量时 ρ−1')
    reg('reference_W','W','锁定绝对模型对参考部署的组总功率')
    reg('k','倍','B3 功率比，充分供应时定义为 1')
    reg('group_W G_group_W GPU_group_W','W','k 乘预测参考组功率')
    reg('inactive_W','W','假设额外未参与卡功率之和，无额外卡为零')
    reg('G_W','W','实装全卡，同一物理卡只计一次')
    reg('band','类别','压力假设低、中、高三个索引，无概率意义')
    reg('C_assumed_W R_assumed_W','W','显式假设 CPU 全封装与其余残差，和等于情景 B')
    reg('B_W','W','规划假设的非 GPU 合计')
    reg('N_W N_scenario_W','W/台','全卡 G 加一次 B，算例表按 op 路径核算')
    reg('split_N_W','W/台','分项对照 G+C+R，与直接式互斥')
    reg('layout card_map scope boundary','口径','参与组与实装组关系、计量域或边界限制')
    reg('gpu_share','比例','全卡组 G / 假想 N')
    reg('reason validation warning warnings assumption basis baseline','说明','缺证、限制、假设及迁移条件')
    reg('count m slots','台','规模、固定目标台数或 floor(预算W/N)')
    reg('hours','h','假设同状态持续时长')
    reg('budget_kW','kW','净 IT 平均功率预算')
    reg('threshold_W','W/台','净预算除目标台数')
    reg('unused_W','W','净预算减可容纳台数乘情景 N')
    reg('B_max_W','W','容量阈值表为预算/m−G，其余为情景 B 上端')
    reg('idle_max_W','W','预算/m−参与组−B，额外卡合计允许上端')
    reg('k_max','倍','(预算/m−B−未参与卡)除参考组功率')
    reg('feasible G_alone_exceeds','布尔','是否可容纳 m 台或单计 G 已超出')
    reg('B_min_W','W','压力情景 B 下端')
    reg('alpha','比例','GPU 乘性误差幅度假设，情景表相对预测中心')
    reg('G_lo_W G_hi_W','W','G×(1±α) 分开列示')
    reg('fixedG_lo_W fixedG_hi_W','W','固定 G 加 B 两端')
    reg('box_lo_W box_hi_W','W','矩形可行假设下 G 和 B 同侧端点相加')
    reg('N_lo_W N_hi_W','W/台','可行组合下整机区间下、上端')
    reg('power_kW on_kW fleet_kW','kW','同态 N×台数/1000，分别对应同型、运行、全群')
    reg('energy_MWh','MWh','群功率 kW×小时/1000')
    reg('relation','假设','共同偏差、独立零均值残差或共享锚点')
    reg('power_error_kW energy_error_MWh','按后缀','共同误差按台数线性相加，独立仅列标准差按台数开方')
    reg('deltaG_W','W','全卡终点减起点')
    reg('dB_lo_W dB_hi_W','W','假定非 GPU 变化上下界')
    reg('delta_lo_W delta_hi_W','W','ΔG 加 ΔB 两端')
    reg('cut_lo_W cut_hi_W cut_W','W','削减为前态减后态，变号同时交换区间上下界')
    reg('direction','类别','按变化方向，区间含零一律不确定')
    reg('delay_s transition_Wh guaranteed_cut_W','按后缀','真实动作时延、过渡能量和保证削减，缺证留空')
    reg('op','类别','算例操作，见 audit/engine.md')
    reg('priority question minimum_fields control isolation unlock still_unproven','文本','补测优先级、问题、字段、控制、隔离、能力及遗留限制')
    result=[]
    for p in sorted((out/'results').glob('*.csv')):
        if p.name=='field_dictionary.csv':continue
        name=p.stem
        tag=('gpu' if name.startswith('gpu_')else 'non' if name.startswith(('fixed_B','bw_','orfeo_','endpoints'))else 'physical' if name.startswith(('upstream_','physical_'))else 'handoff' if name.startswith(('handoff','coverage','o5n','isolation','permissions'))else 'step6')
        with p.open(encoding='utf-8-sig',newline='')as f:fields=next(csv.reader(f))
        for k in fields:
            known=seen.get((tag,k),[])
            if known:
                d=known[0].copy()
                d={i:d[i]for i in ('field','unit','calculation','missing','use')}
            else:
                if k not in defs:raise KeyError((tag,name,k))
                unit,calc=defs[k]
                if unit=='按后缀':unit=k.split('_')[-1]
                d=dict(field=k,unit=unit,calculation=calc,missing='缺值、未获支持或对当前操作不适用，禁止补零',use='事前输入、历史对比与条件情景分列，见 '+name)
            result.append(dict(table=name,**d))
    write(out/'results/field_dictionary.csv',result)
    print('Dictionary',len(result))
def build(out):
    sources(out);dictionary(out)
