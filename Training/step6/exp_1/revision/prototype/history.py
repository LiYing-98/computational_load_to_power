"""Warnings derive only from scoped deployment evidence; do not rewrite the historical ledger."""
from frozen import PLATFORM,read_csv
from pins import local
def warnings(q,z):
    mode=q.get('mode','inventory')
    if z.get('status')=='reject' or mode not in ('S01','inventory'):return []
    if mode=='S01':
        req=q.get('rows',[]);ledger=z.get('original',{}).get('ledger',[])
    else:
        if 'representative_block'not in z:return []
        block=z['representative_block'];req=block['request']['rows'];ledger=block['response']['ledger']
    groups={r['configuration']:r for r in read_csv(local('base_known_groups.csv'))}
    flags={}
    for x in req:
        m=x.get('job_nodes');job=x.get('job');biz=x.get('business')
        if x.get('platform')!=PLATFORM or biz!='LoRA' or x.get('model')!='Llama-2 70B LoRA' or type(m)is not int:continue
        key=f'{biz}-{m:02}'
        r=groups.get(key)
        if not r or int(r['complete']) or int(r['n'])<=0:continue
        rows=[t for t in ledger if t.get('job')==job and t.get('evidence')=='frozen_component_scenario'and t.get('declared_hosts')==m]
        if not rows:continue
        if mode=='S01':
            group=job;affected=job
        else:
            group='inventory';affected='整批 '+str(z['block_count'])+' 个独立作业'
        if (group,key)in flags:continue
        used=any('S01_LoRA_'+str(4*m)+'_full'in t.get('parameter_ids',[])for t in rows)
        flags[group,key]=dict(code='NO_COMPLETED_RUN',business=biz,job_nodes=m,runs=int(r['n']),completed=int(r['complete']),
             configuration=key,job_id=job if mode=='S01'else None,affected=affected,job_count=1 if mode=='S01'else z['block_count'],
             incomplete=any(not t['deployment_complete']for t in rows),matched_parts=used,
             origin='exp/results/jobs.csv + known_groups.csv, S01 deployment',
             message=f'{affected} 所用 {m} 台 LoRA 档有 {r["n"]} 次历史作业，正常完成 0 次，全部取消。仅可回放已有分项，或按外部明确占用日程试算。不可据此预测正常完工时间、全程电量或阶段占比。缺机或时段缺报仍为空。')
    return list(flags.values())
def describe(q,z):
    mode=q.get('op',q.get('mode','inventory'))
    z.update(approved=False,independently_verified=False)
    if z.get('status')=='reject':return z
    w=warnings(q,z)
    if 'op'not in q:z['history_warnings']=w
    if w and 'workload_trial'in z:
        z.pop('workload_trial');z['time_basis']='workload only'
        z['missing'].append('无正常完成样本，需要外部占用日程')
    tag=None
    if mode=='meter_check':
        tag=True;descr='声明的全部交流进线。区间合计已含损耗，未独立验证。'
    elif mode in ('energy','sum','dc'):
        v=z['values'];total=v.get('N_W') if mode!='energy'else v.get('mean_B_W')
        tag=True if total is not None else None
        descr={'dc':'直流合计仅转换一次。N、R 含电源损耗。','energy':'合成同窗电量，B 含 CPU。多台只报组级。','sum':'合成输入侧 B 或同域 C+R，损耗已包含，禁止二次折算。'}[mode]
    elif mode=='trial':
        tag=True if z.get('scenario_kW') is not None else None
        descr='已知分项不含服务器电源损耗，试算总量逐情景含一次。交流预留只影响预算。'
    elif mode=='components':
        tag=True if z.get('scenario_kW') is not None else None
        descr='每台设备清单为直流。转换成功后的整批情景值才含一次电源损耗。'
    elif mode=='portfolio':
        tag=True;descr='组合假设的 R 与已知项同域，R 含损耗。仅判同期情景。'
    elif mode=='synthetic':
        descr='仅合成声明，B 或配套的 R 约定包含损耗，未提供的组分不能补齐。'
        if z.get('scenario_kW')is not None:tag=True
    elif mode=='specification':
        descr='厂商条件上限，不推运行均值或分解电源损耗。'
    elif mode in ('capacity','budget'):
        descr='合成预算或误差代数。预留在交流侧，未测量任何输入。'
    else:
        tag=False if z.get('known_kW')is not None or z.get('known_kWh')is not None else None
        descr='已知 G 和 CPU 代理按物理机及时段去重，不含服务器 PSU 损耗。无完整全路实测。'
    z['psu_loss_included']=tag
    dom=z.get('cpu_domain') or q.get('C_domain')
    if mode=='dc' or mode=='components':dom='package'
    if mode=='energy'and q.get('C')is not None:dom=dom or 'package'
    if mode=='S01':dom='RAPL_top0+2_proxy'
    if mode=='portfolio':dom='per member'
    if mode=='synthetic':dom='per ledger row'
    z['measurement']=dict(target='AC active input, all server inlets',unit_scope='group'if mode in ('energy','meter_check')and z.get('hosts',q.get('hosts',1))>1 else
        'single host'if mode in ('energy','meter_check','dc','sum')else 'per host budget and whole jobs'if mode in ('capacity','budget')else 'deployment',
        cpu_domain=dom,known_components_include_psu=False if z.get('known_kW')is not None or mode in ('S01','inventory','trial')else None,
        evidence=z.get('grade',z.get('scope')),excluded='UPS、机外配电、共享网络及外供冷却',note=descr)
    if mode=='components':
        rails=q.get('rails')
        specified=type(rails)is list and bool(rails)and all(type(v)is dict and 'input_V'in v for v in rails)
        z['measurement']['voltage_check']='各路声明与曲线电压一致，未核实实物' if specified and z.get('conversion')else '未确认，限用户声明的合成算术，不能用于实际设备选型'
    if mode in ('S01','inventory','minimal','trial'):
        z['measurement'].update(verified_inlet_nodes=0,verified_inlet_node_h=0 if z.get('duration_s')is not None else None,
               usage='无全路实证。历史 coverage 是上游分母换算，极小尾数不表示取得全路观测。')
    return z
