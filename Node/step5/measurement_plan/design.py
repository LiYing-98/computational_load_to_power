"""Generate the offline design and empty import forms. Does not read, start or control hardware."""
from pathlib import Path
import csv
import hashlib
import json

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent


def rows(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))


def emit(name, data, fields=None):
    fields=fields or list(data[0])
    target=HERE/(name+'.csv')
    if not data and target.exists():
        with target.open(encoding='utf-8-sig',newline='') as f:
            assert next(csv.reader(f))==fields
        return  # Never overwrite a field log.
    with target.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f, fieldnames=fields,lineterminator='\n')
        w.writeheader()
        w.writerows(data)


def templates():
    extra={
        'hosts':'session_id topology_id policy independent_N independent_domains sync_proof background_list clock_log service_source action_source',
        'channels':'session_id max_gap_s modulus_J max_W mapping_proof',
        'measurement_log':'session_id window_id end_utc event_source engine_loaded resident warm ready overlaps_call decoding stable background_clean request_count completion_count rejection_count new_accepts',
        'windows':'schedule_id expected_state service_mode policy topology_id kind phase action_id',
        'pairs':'transition_ids event_block event_source session_id block_id run_id',
    }
    for name, ext in extra.items():
        with (ROOT/'templates'/f'{name}.csv').open(encoding='utf-8-sig',newline='') as f:
            cols=next(csv.reader(f))
        emit(name, [], list(dict.fromkeys(cols+ext.split())))
    emit('readings', [], 'host_id session_id channel_id utc_time native_value quality_flag raw_locator'.split())
    emit('milestones', [], 'host_id session_id block_id event_block milestone utc_time event_source run_id deployment_id from_window to_window quality_flag'.split())
    emit('environment', [], 'host_id session_id block_id window_id utc_time device_id metric value unit sensor_id response_s offset_ms verified quality_flag'.split())


def schedule():
    schedules=[]
    levels={'E2':('low',.2),'E3':('mid',.5),'E4':('high',.8)}
    def block(arm, i, k, sequence, job, config='single', host='A', day=1):
        for j,step in enumerate(sequence,1):
            level,rate=levels.get(step,('',0))
            state='S0' if step in ('E0','E6') else 'S1' if step in ('E1','E5') else 'S2'
            schedules.append(dict(planned_round=i,block=k,order=j,experiment=step,level=level,
                stable_s=300,relative_rate=rate if arm!='batch' else '',schedule_id=f'{k}-{j}',
                arm=arm,host_role=host,day=day,expected_state=state,service_set=config,action=job,
                active_gpu_plan='' if step in ('E0','E6') else int(config[6:]) if config.startswith('cards=') else 4,
                allocation='整机留出' if arm=='second' else '异日留出' if arm=='day2' else '稳态与过渡分开记录'))
    for arm,prefix,host,day in [('base','','A',1),('day2','D2','A',2),('second','H2','B',1)]:
        for i,order in enumerate(['234','342','423'],1):
            for j,level in enumerate(order,1):
                block(arm,i,f'{prefix}R{i}B{j}',('E0','E1','E'+level,'E5','E6'),
                      '每块独立启停。预热、排空和冷却另计',host=host,day=day)
    for i,order in enumerate(['234','342','423'],1):
        for tag,seq in [('UP','23432'),('DOWN','43234')][::1 if i%2==1 else -1]:
            block('resident',i,f'C{i}{tag}',['E1',*('E'+l for l in seq),'E5'],'同一常驻，逐档保留过渡')
        for level in order:
            block('batch',i,f'O{i}{level}',['E0','E'+level,'E6'],'独立批量，改真实批大小，无 S1')
        for j,active in enumerate([[1,2,4],[2,4,1],[4,1,2]][i-1],1):
            block('E7',i,f'G{i}B{j}',['E0','E1','E3','E5','E6'],'固定模型、精度和绝对档，容量满足才执行',
                  config='cards='+str(active))
        block('E8',i,f'M{i}A0',['E0'],'无服务',config='none')
        for solo in ('AB' if i%2 else 'BA'):
            block('E8',i,f'M{i}{solo}1',['E1'],'单服务就绪，各自独立装卸',config=solo)
        block('E8',i,f'M{i}AB1',['E1'],'同时就绪，记录两个实例拓扑',config='AB')
        for j,active in enumerate([['A','B','AB'],['B','AB','A'],['AB','A','B']][i-1],1):
            block('E8',i,f'M{i}ABrun{j}',['E3'],'两服务常驻，按各自锁定的绝对负荷发流给 '+active,config='AB')
        block('E8',i,f'M{i}close',['E5','E6'],'停发、排空、卸载并恢复',config='AB')
    assert len({s['schedule_id'] for s in schedules})==len(schedules)
    base=[r for r in schedules if r['arm']=='base']
    prev=ROOT/'../step4/measurement_plan/schedule.csv'
    if prev.is_file():
        old=rows(prev)
        assert len(old)==len(base) and all(str(r[k])==v for r,o in zip(base,old) for k,v in o.items())
    assert len(base)==45 and sum(r['stable_s'] for r in base)==13500
    emit('schedule',base)
    emit('extensions',[r for r in schedules if r['arm']!='base'])
    totals=[]
    for key in dict.fromkeys(r['arm'] for r in schedules):
        chosen=[r for r in schedules if r['arm']==key]
        totals.append(dict(arm=key,windows=len(chosen),S0=sum(r['expected_state']=='S0' for r in chosen),
                           S1=sum(r['expected_state']=='S1' for r in chosen),S2=sum(r['expected_state']=='S2' for r in chosen),
                           nominal_stable_s=sum(r['stable_s'] for r in chosen),live_measurements=0))
    emit('cost',totals)
    print('Nominal windows by plan:',[(r['arm'],r['windows']) for r in totals])


def priorities():
    rows_in=rows(ROOT/'scope/targets_v1.csv')
    sha=hashlib.sha256((ROOT/'scope/targets_v1.csv').read_bytes()).hexdigest()
    assert sha==json.loads((ROOT/'scope/lock.json').read_bytes())['sha256']['scope/targets_v1.csv']
    priorities=[
        ('全路交流电表与逐卡','一台主机全部馈线与每张实装板卡','B 的绝对值、能量及同机变化','不能分解 C 与 R，板卡含未参与者'),
        ('全封装累计能量','核实插槽映射和回绕上限','同一有效区间上的 C、R 与两路线比较','未独立测量的子项仍在 R'),
        ('服务事件及同步','准入的状态与动作均需要','识别就绪、积压、排空延迟与过渡','端点差不能证明响应期限'),
        ('独立 DRAM','包外域与时钟明确','R 扣除 DRAM 的诊断','包内域不再扣'),
        ('风扇功耗与温度','分项电表，转速及进风温度','热响应及滞后','仅有 RPM 不可直接转成 W'),
        ('PSU 输入输出','同步输入与输出','损耗诊断','整机交流输入已含损耗'),
        ('主机网络及磁盘','功率与 I/O 计数器同步','分别估计接口和存储贡献','仅流量无法归因，外置设备单列'),
        ('第二台同型服务器','策略、部署和负荷保持一致','检验跨机偏差与拒答','一对主机不足以估计全平台分布')]
    emit('priorities',[dict(priority=i,addition=a,controls=b,question=c,limits=d) for i,(a,b,c,d) in enumerate(priorities,1)])
    keys=['target_id','group_id','quantity','usage_mode','service_mode','applicable','exclusion']
    links=[]
    for r in rows_in:
        if 'H100' not in r['gpu_sku'] or r['installed_gpus']!='4':
            continue
        links.append(dict({k:r[k] for k in keys},notes='仅同类硬件需求线索，未测量，不计命中'))
    emit('demand_links',links)


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('Enable assertions')
    templates()
    schedule()
    priorities()
