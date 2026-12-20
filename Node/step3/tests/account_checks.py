"""Offline fixture tests and accounting scenarios. No production database writes."""
import copy
import csv
import hashlib
import io
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
from src import accounting as a

PACK = json.loads((HERE/'examples/acceptance.json').read_text('utf-8-sig'))
EPS = PACK['tolerance_W']


def write_csv(path, rows):
    dst = HERE/path
    dst.parent.mkdir(parents=True, exist_ok=True)
    with dst.open('w', encoding='utf-8-sig', newline='') as stream:
        w = csv.DictWriter(stream, fieldnames=list(dict.fromkeys(k for r in rows for k in r)),
                           lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def dump(path, obj):
    dst = HERE/path
    dst.parent.mkdir(parents=True, exist_ok=True)
    txt = json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) if not isinstance(obj, str) else obj
    dst.write_bytes((txt.rstrip()+'\n').encode('utf-8'))


def read_csv(path):
    with (HERE/path).open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def json_text(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',',':'), allow_nan=False)


def equal(x, y):
    if type(y) in (float, int):
        return type(x) in (float, int) and math.isclose(x, y, abs_tol=EPS, rel_tol=0)
    if isinstance(y, list):
        return isinstance(x, list) and len(x)==len(y) and all(equal(i,j) for i,j in zip(x,y))
    if isinstance(y, dict):
        return isinstance(x,dict) and set(x)==set(y) and all(equal(x[k],y[k]) for k in y)
    return type(x) is type(y) and x == y


def fixture(record):
    """Only the synthetic cases use this adapter. All production strict evidence is explicit."""
    r = copy.deepcopy(record)
    # In the synthetic design, host idle implies power on and an idle background,
    # the device list is the complete installed inventory, and N_b is a meter value.
    r['powered_on'] = r['host_idle_confirmed']
    r['installed_confirmed'] = bool(r['physical_ids'])
    r['background_known'] = r['host_idle_confirmed']
    r['window_known'] = r['window'] in ('mean_same_weights','separate_P85')
    r['direct_measured'] = r.get('N_b_W') is not None
    r.setdefault('confirmed_state','S0' if r['all_S0_evidence'] is True else 'unknown')
    r.setdefault('G_b_source','same_equipment')
    return r


def execute(record):
    r = copy.deepcopy(record)
    if 'physical_ids' in r:
        r = fixture(r)
        try:
            return a.ledger(r)
        except a.Invalid as exc:
            out = dict(invalid_input=True, message=str(exc))
            if 'G_t_group_total_W' in r:
                # Reject the duplicate. Check whether choosing either representation alone agrees.
                group = r.pop('G_t_group_total_W')
                single = a.ledger(r)['G_t_total_W']
                aggregate = a.physical_sum(r['physical_ids'], [(r['physical_ids'], group)])
                if equal(single, aggregate):
                    out.update(allowed_total_if_deduplicated_W=single)
            return out
    if 'qualifier' in r:
        return a.qualified(r['value'],r['unit'],r['qualifier'])
    if 'host_W' in r:
        vals = a.apa_alternatives(r['host_W'], r['mutually_exclusive_options_W'], r['base_match'])
        return dict(conditional_alternatives_W=vals, evidence='assumed' if r['base_match']=='assumed' else 'APA')
    if 'processor' in r:
        return dict(domain=a.host_domain(r['processor']))
    if 'N_Wh' in r:
        return a.energy_difference(r['N_Wh'], r['G_all_J'], r['seconds'], r['aligned'])
    if 'rack_input_W' in r:
        return dict(aggregate_W=a.aggregate_rack(r['rack_input_W'], r['node_W'], includes=r['already_includes_nodes']))
    if 'train_alias' in r:
        try:
            a.guard_holdout([r['train_alias']],[r['test_alias']])
            return dict(valid_split=not r['same_platform'])
        except a.Invalid as exc:
            return dict(valid_split=False, reason=str(exc))
    if 'comparable' in r:
        return dict(direct_observed_pair=a.direct_pair(r['comparable'],r['grade'],r['source']))
    if 'units_on' in r:
        return a.scale(r['units_on'],hours=r['hours'],common_error_W=r['common_error_W'])
    raise RuntimeError('unrecognized fixture schema')


def denied(record, out, verb):
    """Check every denial against outputs separately from matching numeric expectations."""
    r, q = record, out
    matched = q.get('B_method') in ('T1','T2')
    if verb in ('strict_N0','use_S0_as_b'):
        return q.get('N0_W') is None
    if verb in ('T1','T2'):
        return q.get('B_method') != verb
    if verb in ('measured_B','unmarked_imputation','paired_mean'):
        return not matched and q.get('measured_B_W') is None and q.get('B_b_W') is None
    if verb=='P85_of_difference':
        return q.get('B_method')=='T3' and q.get('B_b_W') is None
    if verb in ('double_count','sum_group_plus_individuals'):
        return q.get('invalid_input') is True and q.get('N_t_W') is None
    if verb=='point':
        return q['mid_W'] is None
    if verb in ('sum_options','multiply_by_count'):
        options = r['mutually_exclusive_options_W']
        return len(q['conditional_alternatives_W'])==len(options) and all(
            equal(v-r['host_W'], opt) for v,opt in zip(q['conditional_alternatives_W'], options))
    if verb=='measured_Nb':
        return q.get('evidence')=='assumed' and q.get('N_b_W') is None
    if verb=='host_only_plus_GPU':
        try:
            a.transfer(100, g=20, u=0, comparable=True, integrated=q['domain']=='integrated')
        except a.Invalid:
            return True
        return False
    if verb=='add_nodes_again':
        return equal(q['aggregate_W'],r['rack_input_W'])
    if verb=='leakage':
        return q['valid_split'] is False
    if verb=='measured_pair':
        return q['direct_observed_pair'] is False
    raise RuntimeError('unknown negative test '+verb)


def pack_tests():
    a.require(PACK['dataset']=='synthetic_only' and PACK['unit']=='W','wrong acceptance package')
    a.require(len(PACK['tests'])==len({t['id']for t in PACK['tests']})==18,'acceptance test inventory')
    rows, detail = [], []
    for item in PACK['tests']:
        rec = {} if item['standalone'] else copy.deepcopy(PACK['common'])
        rec.update(copy.deepcopy(item['inputs']))
        out = execute(rec)
        checks = {k: k in out and equal(out[k],v) for k,v in item['expect'].items()}
        exclusions = {k: denied(rec,out,k) for k in item['deny']}
        ok = all(checks.values()) and all(exclusions.values())
        rows.append(dict(test_id=item['id'],suite='synthetic_only',expected=json_text(item['expect']),
                         actual=json_text(out),denied_uses=json_text(exclusions),tolerance=EPS,
                         passed=ok))
        detail.append(dict(test_id=item['id'],synthetic=True, effective_inputs=rec, expected=item['expect'],
                           actual=out, equalities=checks, prohibited_uses_excluded=exclusions,
                           tolerance=EPS,passed=ok))
    write_csv('validation/account_acceptance.csv',rows)
    dump('validation/account_acceptance.json',detail)
    return rows


def extra_tests():
    checks=[]
    def check(topic,expected,fn):
        try:
            actual=fn()
            reason=''
        except a.Invalid as exc:
            actual='invalid'
            reason=str(exc)
        checks.append(dict(test_id='A%03d'%(len(checks)+1),suite='extra_synthetic',topic=topic,
                           expected=json_text(expected),actual=json_text(actual),tolerance=EPS,
                           passed=equal(actual,expected),reason=reason))
    def refuse(topic,fn):
        check(topic,'invalid',fn)
    common=fixture(PACK['common'])
    def ledger(**kwargs):
        return a.ledger(dict(common,**kwargs))
    # An in-memory catalog, never read by the planning CLI.
    demo=[dict(common,reference_id='DEMO-ONLY',synthetic=True)]
    def strict_ids(allow_demo):
        return [r['reference_id'] for r in demo if (allow_demo or not r.get('synthetic')) and a.strict(r)]
    check('临时库有条件严格记录',['DEMO-ONLY'], lambda:strict_ids(True))
    check('默认排除合成记录',[], lambda:strict_ids(False))
    for k in a.STRICT_FACTS:
        old=demo[0][k]
        demo[0][k]='unknown'
        check('撤销严格证据 '+k,[],lambda:strict_ids(True))
        demo[0][k]=old
    check('未明测点不可作严格基准',None,lambda:ledger(N_port='BMC')['N0_W'])
    check('声明待机优先于冲突裸空闲',None,lambda:ledger(confirmed_state='S1')['N0_W'])
    check('无卡侧数据仍可严格判定',900,lambda:ledger(G_b_W=None)['N0_W'])
    check('三卡不外推第四卡',None,lambda:ledger(G_b_W={'a':70,'b':70,'c':70})['N_t_W'])
    check('缺证据但仍计同窗差额',620,lambda:ledger(all_S0_evidence=None)['B_b_W'])
    check('无完整电源输入不出差额',None,lambda:ledger(complete_feeds=False)['B_b_W'])
    check('异源拒绝作为同机',None,lambda:ledger(G_b_source='other')['B_b_W'])
    check('异源显式启用只可 T4','T4',lambda:ledger(G_b_source='other',donor_id='q',
                                           allow_external=True,external_match=True)['B_method'])
    check('部分通道长期为零不作完整差额',None,
          lambda:ledger(G_b_W={'a':70,'b':70,'c':0,'d':70})['B_b_W'])
    check('负差额保留原值',-180,lambda:ledger(N_b_W=100)['raw_signed_difference_W'])
    check('负差额不得回代',None,lambda:ledger(N_b_W=100)['N_t_W'])
    check('单个组总只加一次',2720,lambda:ledger(G_t_W=None,G_t_group_total_W=2000,
                                                     group_physical_ids=list('abcd'))['N_t_W'])
    refuse('组总与单卡重复项',lambda:ledger(G_t_group_total_W=2000))
    refuse('同卡跨组分摊',lambda:a.physical_sum(list('abcd'),[(['a','b'],1000),(['a','c','d'],500)]))
    refuse('跨节点串卡',lambda:a.physical_sum(['a'],[(['b'],500)]))
    refuse('重复物理设备',lambda:a.physical_sum(['a','a'],[(['a'],500)]))
    refuse('参与组缺一张卡',lambda:a.physical_sum(list('abc'),[(['a','b'],500)]))
    refuse('整机重复动态量',lambda:ledger(delta_non_GPU_W=100))
    check('统一非卡动态量',2720,lambda:ledger(delta_non_GPU_W=100,delta_CPU_W=None,delta_R_W=None)['N_t_W'])
    check('CPU 未知保留空白',None,lambda:ledger(delta_CPU_W=None)['N_t_W'])
    check('两动态项缺失', ['delta_CPU_W','delta_R_W'],lambda:ledger(delta_CPU_W=None,delta_R_W=None)['missing_changes'])
    check('CPU 与 DRAM 另扣分层',{'R_W':119,'R_ex_DRAM_W':44.6},
          lambda:a.partition(171.3,52.3,74.4,cpu_excludes_dram=True))
    refuse('DRAM 计量域未核实',lambda:a.partition(171.3,52.3,74.4))
    refuse('整柜边界不明',lambda:a.aggregate_rack(8000,[7000],includes=None))
    refuse('APA 差额与板卡重复',lambda:a.transfer(116.6,apa=63,g=70,stress=True))
    refuse('主机与实装未知迁移',lambda:a.transfer(116,g=144))
    check('缺 U 无默认零',None,lambda:a.transfer(116,g=144,comparable=True)['N_W'])
    check('仅单列 U 为零压力情景',260,lambda:a.transfer(116,g=144,stress=True)['N_W'])
    refuse('一体域不可作为空底座',lambda:a.transfer(980,g=100,u=50,integrated=True,comparable=True))
    refuse('异名同型',lambda:a.guard_holdout(['DELL EMC R7725'],['Dell R7725']))
    refuse('同源跨折',lambda:a.guard_holdout(['A'],['B'],train_sources=['S'],test_sources=['S']))
    refuse('上游使用测试标签',lambda:a.guard_holdout(['A'],['B'],upstream_targets=['obs'],held_targets=['obs']))
    refuse('测试组自身作供体',lambda:a.guard_holdout(['A','B'],['B']))
    check('分折互斥正例',True,lambda:a.guard_holdout(['A'],['B'],train_sources=['C'],test_sources=['D']))
    check('旧类比不可作为实测配对',False,lambda:a.direct_pair(True,'C','controlled'))
    check('实测配对正例',True,lambda:a.direct_pair(True,'A','controlled'))
    refuse('负台数',lambda:a.scale(-2,100))
    refuse('非整数台数',lambda:a.scale(1.3,100))
    refuse('无单位功率',lambda:a.watts(2.9,''))
    refuse('非法功率单位',lambda:a.watts(3,'kWh'))
    refuse('非法能量单位',lambda:a.from_energy(2.5,'kW',5))
    refuse('非有限读数',lambda:a.watts('nan','W'))
    refuse('电量时间不重叠',lambda:a.energy_difference(2.5,2800,10,False))
    check('无台时不推电量',None,lambda:a.scale(100,100)['energy_MWh'])
    check('时长变化与符号',-50,lambda:a.scale(1000,100,hours=500,common_error_W=-100)['error_MWh'])
    check('点值和严格下界分开',None,lambda:a.qualified(2.9,'kW','>')['mid_W'])
    check('待机状态切换的绝对量',1100,lambda:ledger(G_t_W={k:120 for k in 'abcd'},
                                                   delta_CPU_W=0,delta_R_W=0)['N_t_W'])
    # Synthetic synchronized blocks with explicit interval semantics, no interpolation.
    raw={'p1':[(0,2,600),(2,4,400),(4,6,400),(6,8,400)],
         'p2':[(0,2,500),(2,4,500),(4,6,500),(6,8,500)],
         'a':[(j,j+1,175 if j<2 else 70) for j in range(8)],
         'b':[(j,j+1,95 if j<2 else 70) for j in range(8) if j!=4]}
    caps={'p1':2,'p2':2,'a':1,'b':1}
    def align(traces=None,**kw):
        return a.align(['a','b'],['p1','p2'],raw if traces is None else traces,
                       caps,synchronized=kw.pop('synchronized',True),**kw)
    full=align()
    stable=align(trim_start_s=2)
    check('不同周期按粗窗聚合',6,lambda:full['valid_s'])
    check('最长断点',2,lambda:full['longest_gap_s'])
    check('全段共同有效比例',.75,lambda:full['effective_share'])
    check('时长加权原始共同段',(830+760+760)/3,lambda:full['B_W'])
    check('剔除首个粗窗',760,lambda:stable['B_W'])
    check('同步能量法',stable['N_W']-stable['G_W'],lambda:stable['B_W'])
    check('跨时区 ISO 对齐',0,lambda:a.epoch('2026-01-01T00:00:00Z')-a.epoch('2026-01-01T08:00:00+08:00'))
    refuse('无时区时间戳',lambda:a.epoch('2026-01-01T08:00:00'))
    refuse('未核实时间同步',lambda:align(synchronized=False))
    refuse('无重叠',lambda:align(dict(raw,a=[(9,10,70)])))
    refuse('半格错位不能切分区间均值',lambda:align(dict(raw,a=[(.5,1.5,70),(1.5,2.5,70)])))
    refuse('重复时间戳',lambda:align(dict(raw,a=[(0,1,70),(0,1,70)])))
    refuse('遗漏电源通道',lambda:align({k:v for k,v in raw.items() if k!='p2'}))
    refuse('计数器回退或回绕',lambda:a.counter_blocks([(0,25),(1,12)]))
    refuse('时间倒序',lambda:a.counter_blocks([(2,13),(1,25)]))
    check('毫焦耳重建',[(0,2,80)],lambda:a.counter_blocks([(0,1000),(2,161000)],unit='mJ'))
    check('长缺口拒绝平摊',None,lambda:align(dict(raw,a=[(0,8,70)]))['B_W'])
    check('时序负差额留痕',-995,lambda:align(dict(raw,a=[(0,1,2000),(1,2,2000)]))['rejected'][0]['B_W'])
    check('停报零值隔离',None,lambda:align(dict(raw,a=[(0,1,0),(1,2,0)]))['B_W'])
    irregular=a.align(['a'],['n'],{'n':[(0,1,650),(1,4,900)],'a':[(0,1,50),(1,4,100)]},
                      {'n':3,'a':3},synchronized=True)
    check('非均匀时长加权',750,lambda:irregular['B_W'])
    dump('validation/account_alignment.json',dict(dataset='synthetic_only',raw=raw,max_interval_s=caps,
        common=full,trim_first_2s=stable,irregular=irregular))
    write_csv('validation/account_additional.csv',checks)
    return checks


def scenarios():
    # Controlled synthetic accounting. The 0 increments below are explicit assumptions.
    demo=fixture(PACK['common'])
    cards=demo['physical_ids']
    standby={k:120 for k in cards}
    rows=[]
    def branch(case, label, b, t, cpu, residual, merged=None, refs=None):
        ref='DEMO-S0' if b=='S0' else 'DEMO-S1'
        refp=demo['N_b_W'] if b=='S0' else 1100
        refg=demo['G_b_W'] if b=='S0' else standby
        r=dict(demo,confirmed_state=b,all_S0_evidence=(b=='S0'),N_b_W=refp,G_b_W=refg,G_t_W=t,
               delta_CPU_W=cpu,delta_R_W=residual,delta_non_GPU_W=merged)
        result=a.ledger(r)
        rows.append(dict(case_id=case,reference_id=ref,source='examples/acceptance.json 合成变体',
            evidence='假设，禁止入库',port='AC_input_all_feeds − board',reference_state=b,
            current_states=label,G_b_by_card_W=json_text(refg),G_t_by_card_W=json_text(t),
            N_b_W=refp,G_b_W=result['G_b_total_W'],B_b_W=result['B_b_W'],G_t_W=result['G_t_total_W'],
            delta_CPU_W=cpu,delta_R_W=residual,delta_non_GPU_W=result['delta_non_GPU_W'],
            N_t_via_N_W=result['via_N_W'],N_t_via_B_W=result['via_B_W'],
            closure_W=result['closure_W'],missing=' '.join(result['missing_changes']),
            meaning='仅验证同基准记账。增量与当前状态相对表内参考态定义。'))
    branch('S01','四卡全部裸空闲','S0',demo['G_b_W'],0,0)
    branch('S02','四卡全部清醒待机','S0',standby,0,0)
    branch('S03','四卡工作','S0',demo['G_t_W'],60,40)
    branch('S04','四卡工作','S1',demo['G_t_W'],60,40)
    branch('S05','两卡工作、一卡待机、一卡裸空闲','S0',dict(zip(cards,[500,500,120,70])),0,0)
    branch('S06','四卡全部清醒待机','S1',standby,0,0)
    branch('S07','四卡工作，只有合并增量','S1',demo['G_t_W'],None,None,100)
    branch('S08','四卡工作，缺动态增量','S1',demo['G_t_W'],None,None)
    branch('S09','四卡工作，缺其余增量','S0',demo['G_t_W'],60,None)
    branch('S10','只报两张工作卡','S0',dict(zip(cards[:2],[500,500])),60,40)
    expect=[900,1100,2720,2720,1810,1100,2720,None,None,None]
    a.require(all(equal(x[k],y) for x,y in zip(rows,expect)
                  for k in ('N_t_via_N_W','N_t_via_B_W')), 'synthetic branches')
    write_csv('results/account_paths.csv',rows)

    # Distinguish arithmetic checks, estimates, inequalities and hypothetical stresses.
    host={r['case_id']:r for r in read_csv('inputs/node2/analysis_server_bases.csv')}
    params={r['parameter_id']:r for r in read_csv('inputs/node2/analysis_parameters.csv')}
    historical=[]
    for i,r in enumerate(read_csv('inputs/original/perlmutter_table_II.csv'),1):
        key='N%02d'%i
        info=host[key]
        n=float(r['node_W'])
        g=math.fsum(float(r[f'gpu{j}_W']) for j in range(4))
        b=n-g
        cpu,dram=map(float,(r['cpu_W'],r['dram_W']))
        rest=a.partition(b,cpu,dram,cpu_excludes_dram=True)
        a.require(equal(b,float(info['non_GPU_W'])),'historic offset')
        historical.append(dict(reference_id=key,source_id=info['source_id'],locator=info['locator'],
            source='inputs/original/perlmutter_table_II.csv',port=info['port'],original_state=info['reference'],
            status='表 II 转录，静态算术复核，无独立预测',N_b_W=n,G_b_W=g,B_arithmetic_W=b,
            C_b_W=cpu,R_including_DRAM_W=rest['R_W'],DRAM_W=dram,R_excluding_DRAM_W=rest['R_ex_DRAM_W'],
            D_R_rule='按论文列分列代数复核，仅在 CPU 不含 DRAM 时可作物理解读',
            via_N_W=n+g-g,via_B_W=b+g,closure_W=n-b-g))
    write_csv('results/account_historical.csv',historical)

    sizes=(100,1000)
    scales=[]
    for key in ('N05','N06'):
        obs=host[key]
        val=float(obs['mid_W']) if obs['mid_W'] else None
        lower=float(obs['strict_lower_W']) if obs['strict_lower_W'] else None
        for size in sizes:
            for hours in (None,4380,8760):
                base=a.scale(size,val,hours,common_error_W=100)
                limit=a.scale(size,lower,hours)
                scales.append(dict(reference_id=key,source_id=obs['source_id'],locator=obs['locator'],
                    installed=obs['configuration'],state=obs['reference'],port=obs['port'],
                    statistic=obs['statistic'],raw=obs['raw_value']+' '+obs['raw_unit'],
                    value_kind='point' if val else 'lower_exclusive',
                    per_unit_W=val,lower_exclusive_W=lower,**base,lower_exclusive_kW=limit['power_kW'],
                    lower_exclusive_MWh=limit['energy_MWh'],assumed_common_error_W=100,
                    evidence='旧表原口径按台数与明确时长复制。每台偏差另作假设，非原记录误差界。',
                    limitation='不能从单机中位数推出全场中位数或年均值。严格下界无中心，禁止比较代际。'))
    write_csv('results/account_scale.csv',scales)
    a.require([x['error_MWh'] for x in scales if x['units_on']==1000 and x['hours']==8760]==[876,876],
              'per-node coherent error')

    # Direct board support and marked cross-source perturbations are kept apart.
    stress=[]
    cases=[('H100','N05','A1_h100_dose_response_bare_idle','F09'),
           ('B200','N06','A1_b200_dose_response_bare_idle','E18'),
           ('B200','N06','A1_b200_dose_response_flag_bare_idle','E18')]
    for family, key, high_id, low_id in cases:
        donor1,donor2=params[high_id],params[low_id]
        ncard=int(host[key]['equivalent_cards'])
        a.require(donor1['device_id']==donor2['device_id'] and donor1['state']==donor2['state']=='S0',
                  'inconsistent idle state')
        p,q=float(donor1['mid_W']),float(donor2['mid_W'])
        change=ncard*(p-q)
        for size in sizes:
            for hours in (None,8760):
                impact=a.scale(size,hours=hours,common_error_W=change)
                stress.append(dict(accelerator=family,layout_reference_only=key,cards_per_node=ncard,
                    a_id=high_id,b_id=low_id,a_source=donor1['source_id'],b_source=donor2['source_id'],
                    a_policy=donor1['policy'],b_policy=donor2['policy'],
                    state='S0',port='板侧折算，未匹配整机',a_per_card_W=p,b_per_card_W=q,
                    difference_per_card_W=p-q,difference_per_node_W=change,
                    units_on=size,hours=hours,delta_G_kW=impact['error_kW'],delta_G_MWh=impact['error_MWh'],
                    delta_B_if_N_fixed_kW=-impact['error_kW'],delta_B_if_same_G_in_N_kW=0,
                    evidence='仅假设所有卡能重复同一供体，不给目标机器插值，不能作为误差上限。',
                    condition='A−B，两种裸空闲观察。若 N 独立则按反号传递至 B，若 N=H+U+同一G 则该误差相消。'))
    write_csv('results/account_gpu_sensitivity.csv',stress)

    mix=[]
    def group(name,size,base,hours,err):
        return dict(group=name,nominal_W=base,assumed_bias_W=err,**a.scale(size,base,hours,err))
    for mix_id,groups in [
        ('M01',[group('甲',60,900,8760,100),group('乙',40,1600,8760,100)]),
        ('M02',[group('甲',60,900,8760,100),group('乙',40,1600,4380,-50)]),
        ('M03',[group('甲',60,900,8760,100),group('乙',40,None,4380,None)]),
    ]:
        known=[x for x in groups if x['power_kW'] is not None]
        missing=[x for x in groups if x['power_kW'] is None]
        total={k:math.fsum(x[k] for x in known) for k in ['units_on','power_kW','energy_MWh',
                                                           'error_kW','error_MWh','unit_hours']}
        total.update(group='已覆盖小计' if missing else '合计',
                     unknown_units=sum(x['units_on'] for x in missing),
                     unknown_unit_hours=sum(x['unit_hours'] for x in missing))
        for unit in groups+[total]:
            mix.append(dict(scenario=mix_id,**unit,scope='合成配置，AC 全路，每台原状态固定，组间假设测点相符。',
                         convention='功率按事件时刻全部开机，能量按各组具体台时。偏差按估计减真实。'))
    write_csv('results/account_mix.csv',mix)
    a.require(equal(mix[2]['power_kW'],118) and equal(mix[5]['energy_MWh'],753.36)
              and mix[8]['unknown_units']==40, 'mixed arithmetic')
    return rows,historical,scales,stress,mix


def main():
    package=pack_tests()
    added=extra_tests()
    failures=[x['test_id'] for x in package+added if not x['passed']]
    if failures:
        raise RuntimeError('failed '+str(failures))
    paths,hist,scales,stress,mix=scenarios()
    witness=next(x for x in stress if x['a_id']=='A1_b200_dose_response_bare_idle'
                 and x['units_on']==1000 and x['hours'] is None)
    denied_count=sum(len(t['deny']) for t in PACK['tests'])
    status=dict(result='PASS',acceptance_cases=len(package),prohibitions=denied_count,
                additional_checks=len(added),total_cases=len(package)+len(added),
                tolerance_abs=EPS,failures=failures,path_examples=len(paths),
                closed_ledgers=sum(x['closure_W'] is not None for x in paths),
                unknown_ledgers=sum(x['closure_W'] is None for x in paths),
                inputs_sha256={n:hashlib.sha256((HERE/n).read_bytes()).hexdigest() for n in [
                'examples/acceptance.json','inputs/original/perlmutter_table_II.csv',
                'inputs/node2/analysis_server_bases.csv','inputs/node2/analysis_parameters.csv',
                'src/accounting.py','tests/account_checks.py']},
                scope='仅核对本模块、给定例和数据口径，不验证真实设备的跨平台预测能力')
    dump('validation/account_status.json',status)
    report=f"""# 开机基础功率的核算、情景与接口测试

**已知整机空闲输入时，先核对参考状态包含的全部物理卡。** 只有同一时间窗、同一组设备且统计规则相容时，才能把整机基准和卡侧增量直接组合。若只有整机中位数或单侧界，先保留其原状态的量或约束。已确认裸空闲状态与取得全部卡的瓦数独立判断。

## 一台服务器怎样算

令 N 为全部电源输入，G 为全部物理加速器的组总，B 为核算差额 N−G。当前取电等于 Nᵦ + (Gₜ−Gᵦ) + ΔC + ΔR，也等于 Bᵦ + Gₜ + ΔC + ΔR。若只知道非卡侧增量 Δ(N−G)，由它替代两项。R 默认包括独立 DRAM，额外扣除 DRAM 需要确认 CPU 计数器未计入该项。

下列均为[给定合成试验](../examples/acceptance.json)及其变体，AC 全路减板级读数，单位 W/台。它们不进入生产参数库。

| 参考态 | 当前状态 | Nᵦ | Gᵦ | Bᵦ | Gₜ | 增量合计 | 整机法 | 差额法 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
"""
    for x in paths:
        vals=[x[k] for k in ('N_b_W','G_b_W','B_b_W','G_t_W','delta_non_GPU_W','N_t_via_N_W','N_t_via_B_W')]
        report+='| '+x['reference_state']+' | '+x['current_states']+' | '+' | '.join(
            '缺' if k is None else f'{k:g}' for k in vals)+' |\n'
    report+=f"""
两种起点都假定 Bᵦ 为 620 W，不能由此推断真实系统更换状态后非卡部分不变。两式相等只检验记账。缺某张工作卡或任一动态量时，总功率保留空白。见[逐项核算](../results/account_paths.csv)。

另从[原表转录](../inputs/original/perlmutter_table_II.csv)求和并复算 N01 与 N02，静态算术差额分别为 {hist[0]['B_arithmetic_W']:.2f} 和 {hist[1]['B_arithmetic_W']:.2f} W。节点 PM 测点不能直接换成墙端 AC。N01 的 119.00 W 已扣 CPU，44.60 W 再扣独立 DRAM。只核对列运算，原表不支持按秒复原。[计算明细](../results/account_historical.csv)

## 规划规模和台时

旧快照 N05 的八卡 H100 整机空闲中位数为 1,860 W，来自报告的节点 PDU/DCIM。等条件复制 100 和 1,000 台，分别得到 186 和 1,860 kW。N06 八卡 B200 评测仅报略高于 2.9 kW，测点未详，照此两种规模只得到大于 290 和大于 2,900 kW 的单侧约束。以上只演示[旧表](../inputs/node2/analysis_server_bases.csv)口径的复制，不能把单机中位数乘台数当成集群实测分位数，亦不能据此比较两代硬件。

| 同向偏差假设 | 全部开机功率偏差 | 每台开机 4,380 h | 每台开机 8,760 h |
|---|---:|---:|---:|
| 100 台各 +100 W | +10 kW | +43.8 MWh | +87.6 MWh |
| 1,000 台各 +100 W | +100 kW | +438 MWh | +876 MWh |

功率按每台偏差乘同期开机数，电量按每组偏差乘实际台时求和。系统性偏差不按台数平方根衰减。若时长未给，电量不返回。[规模计算](../results/account_scale.csv)

混合例 M02 假设 60 台甲型各 900 W 开 8,760 h，40 台乙型各 1,600 W 开 4,380 h。两组同时开机对应 {mix[5]['power_kW']:g} kW，累计 {mix[5]['energy_MWh']:.2f} MWh。若甲高估 100 W、乙低估 50 W，则同时开机偏差 {mix[5]['error_kW']:+g} kW，电量偏差 {mix[5]['error_MWh']:+.2f} MWh。M03 缺乙型时只能给出已知 60 台小计，另列 40 台及其未覆盖台时。[混合机型](../results/account_mix.csv)

## 仅供敏感性分析的异源差异

沿用 Node_step2 记录 {witness['a_id']} 和 {witness['b_id']}，同为 B200 裸空闲，差约 {witness['difference_per_card_W']:.2f} W/卡。假设八卡配置全部同向复现，1,000 台对应约 {witness['delta_G_kW']:.2f} kW。若 Nᵦ 由独立仪表取得，Bᵦ 会反向变化相同幅度。若 Nᵦ 来源于 H + U + 同一估计 Gᵦ，再减 Gᵦ 后该误差抵消。没有可比实装试验时 U 未知。上述对比不赋予 N06 任何中心值，也不将来源差距当成误差上界。[分支及误差传播](../results/account_gpu_sensitivity.csv)

## 程序验收与复现

在本阶段根目录运行 python -B -X utf8 tests/account_checks.py。只需 Python 标准库。本次执行包 {len(package)} 项通过，逐条核对 {denied_count} 项禁用操作。另通过 {len(added)} 项补充测试。判断容差为 {EPS:g} 的绝对误差，缺失字段须明确为空，布尔值单独核对。

- [原测试结果](../validation/account_acceptance.csv)及[逐项适配输入](../validation/account_acceptance.json)。按顶层替换 common，独立测试不继承。仅在合成适配器中，给定主机确认空闲代表已开机且后台已核，清单视为实装清单，Nᵦ 视为直接仪表值，未注明异源时按同机关联。生产判定需要逐字段证据。
- [附加测试](../validation/account_additional.csv)覆盖独立证据、严格记录撤销、时序对齐、重复设备、冲突、泄漏、单位与缺失。核算模块的内存测试库仅使用合成记录。生产查询与平台级验证另验。
- [对齐样例](../validation/account_alignment.json)采用同步的区间均值、已核时钟和物理域。先按共同边界汇总能量再按时长加权，所有通道均完整时才计入。原始 8 秒有效 6 秒，最长缺口 2 秒。完整块共同均值差约 783.33 W，剔除预设首个 2 秒过渡块后为 760 W。故障或错位区间不插值，累计能量回退直接拒绝。瞬时读数应先按仪表定义转换为可信窗口，不能直接充当均值。
- [验收及指纹](../validation/account_status.json)对应本次核算模块。没有从合成场景推断真实服务器的计量精度、动态响应或跨厂商泛化能力。
"""
    dump('reports/accounting.md',report)
    print('PASS accounting',len(package),'required,',denied_count,'prohibitions,',len(added),'extra,',len(paths),'ledger scenarios')


if __name__=='__main__':
    main()
