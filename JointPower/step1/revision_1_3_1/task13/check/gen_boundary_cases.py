"""Generate supplemental non-model cases for JointPower Step1 revision 1.3.
Example: python -I -S -B -X utf8 gen_boundary_cases.py --baseline JointPower/step1/revision_1_2 --out tmp13
Python 3.10+ standard library only. Never imports project code. Uses a new output
directory. Run the 1.3 candidate on inputs/ alone before reading expectations.json.
"""
import argparse
import hashlib
import json
from copy import deepcopy
from datetime import datetime, timedelta
from pathlib import Path

ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument('--baseline', type=Path, required=True, help='Root of revision_1_2')
ap.add_argument('--out', type=Path, required=True, help='A fresh directory')
a = ap.parse_args()

def read(name):
    src = a.baseline / 'cases' / (name + '.json')
    return json.loads(src.read_text(encoding='utf-8-sig'))

def shift(ts, seconds):
    return (datetime.fromisoformat(ts) + timedelta(seconds=seconds)).isoformat()

def encode(x):
    return (json.dumps(x, allow_nan=False, ensure_ascii=False, indent=2)+'\n').encode('utf8')

specs = []
payloads = {}

def add(name, x, expected, check, **attrs):
    if name in payloads:
        raise ValueError('duplicate case ' + name)
    buf = encode(x)
    payloads[name] = buf
    specs.append(dict(id=name, expected=expected, check=check,
                      input_sha256=hashlib.sha256(buf).hexdigest(), **attrs))

def bare(x, start, end):
    return [dict(start=start, end=end, host_id=h, slot=i)
            for h, host in x['config']['hosts'].items() for i in range(host['cards'])]

source=read('train24x8')
s=source['schedule']
start, end = s['start'], s['end']
if s['jobs'][0]['N'] != 24 or shift(start, 900) != end:
    raise ValueError('wrong train24x8 baseline')
m, n = shift(start, 317), shift(start, 318)
x = deepcopy(source)
x['schedule']['jobs'] = []
for state in x['schedule']['states']:
    state['state'] = 'off'
add('J01', x, 'reject_layout', '登记 job/task 有效，删除作业、关机，拒绝')
x['config']['bindings'] = {}
add('J02', x, 'complete', '解除全部登记且执行关机，整机功率为零，设施仍计', server_kWh=0.0)
x=read('shared')
x['schedule'].update(loads=[],bare=bare(x,start,end))
add('J03', x, 'reject_layout', '登记 instance/i1 有效，删除负荷、改报裸卡，拒绝')
x['config']['bindings']={}
add('J04', x, 'complete', '合法释放并报告裸卡。4×60 W 与 350 W 主机项各一次', server_kWh=0.1475)
x=read('shared')
x['schedule']['loads'][0].update(rho_exec='0',rho_online_exec='0',rho_batch_exec='0')
add('J05', x, 'complete', '零需求且仍在部署，实例照常调用，不能当成释放',
    instances=1, rho=0.0)
x=deepcopy(source)
j=x['schedule']['jobs'][0]
x['schedule']['jobs']=[dict(j, start=b, end=e, actual_start=start, actual_end=end)
                       for b,e in [(start,m),(n,end)]]
x['schedule']['bare']=bare(x,m,n)
add('J06', x, 'reject_layout', '仅中间一秒漏传作业，由裸卡补全表面占用，拒绝',
    error_interval=[m,n])
x=deepcopy(source)
rows=x['config']['bindings']['job/task']
rows.append(dict(rows[0],start=m,end=n))
add('J07', x, 'reject_layout', '同一有效登记中间重叠一秒，拒绝', error_interval=[m,n])
x=deepcopy(source)
x['config']['bindings']={}
add('J08', x, 'reject_layout', '保留作业但删除对应登记，拒绝')
x=deepcopy(source)
x['config']['bindings']['job/task'][0]['slots'][0][1]=False
add('J09', x, 'reject_layout', '登记卡号 False 与执行卡号 0 比较前先核实类型，拒绝')
x=deepcopy(source)
row=x['config']['bindings']['job/task'][0]
x['config']['bindings']['job/task']=[dict(row,end=m),dict(row,start=m)]
x['schedule']['jobs'][0]['slots'].reverse()
add('J10', x, 'complete', '登记在第317秒合法换行，调度不换行且卡位顺序相反，保持原业务功率',
    train_gpu_kWh=3.256948328583281, server_kWh=3.557034499236514)
x=deepcopy(source)
x['config']['bindings']['job/ghost']=[dict(start=m,end=n,slots=[['0',0]])]
add('J11', x, 'reject_layout', '一秒额外登记与既有作业重占同一卡位，拒绝',error_interval=[m,n])
x=deepcopy(source)
x['config']['bindings']['job/ghost']=[dict(start=m,end=n,slots=[['missing_host',0]])]
add('J12', x, 'reject_layout', '额外登记主机不存在，拒绝', error_interval=[m,n])
x=deepcopy(source)
x['config']['bindings']['job/ghost']=[dict(start=m,end=n,slots=[['0',8]])]
add('J13', x, 'reject_layout', '额外登记的槽号越界，拒绝',error_interval=[m,n])
x=deepcopy(source)
x['config']['bindings']['job/later']=[dict(start=end,end=shift(end,10),slots=[['0',0]])]
add('J14', x, 'complete', '窗外登记恰在报告期末开始，本期不算且不误报',
    center_kWh=5.0422988986516835)
x=read('cross')
instances=x['schedule']['loads'][0]['instances']
instances['i2'][0],instances['i3'][0]=instances['i3'][0],instances['i2'][0]
add('J15', x, 'reject_layout', '两实例互换卡位，总卡数未变，拒绝')
x=read('shared')
r=x['schedule']['loads'][0]
x['schedule'].update(loads=[dict(r,end=m),dict(r,start=n)],bare=bare(x,m,n))
add('J16', x, 'reject_layout', '推理仅中间一秒漏传，由裸卡补全表面占用，拒绝',
    error_interval=[m,n])
x=read('train3x8')
h=x['config']['hosts']['0']['power']
h['Cp_W']=200
j=x['schedule']['jobs'][0]
j.update(cpu_policy='direct',Cp_W=500,basis='JP13 synthetic explicit job target, 500 W per running host')
add('C01',x,'reject_cp','单作业直给500 W与主机直给200 W冲突，无专门覆盖授权，拒绝')
j.update(Cp_W=200,basis='JP13 synthetic explicit job target, 200 W per running host')
add('C02',x,'complete','同值仅采用一次，Cp=200 W、Rp=150 W',
    train_cpu_kWh=0.05, train_residual_kWh=0.0375, non_gpu_kWh=0.0875,
    server_kWh=0.6255555581848512)
h.update(B_W=351)
add('C03',x,'reject_cp','额外 B=351 W 与 200+150 W 矛盾，拒绝')
h.update(B_W=350,path='direct')
add('C04',x,'complete','主机 direct 只计 B=350 W，显式分项只作核对，不另计',
    train_cpu_kWh=None,train_residual_kWh=None,non_gpu_kWh=0.0875,server_kWh=0.6255555581848512)
add('C05',read('multi_cpu_explicit'),'complete','旧例，主机明示合并依据，240 W 和 150 W 各计一次',
    train_cpu_kWh=0.06,train_residual_kWh=0.0375,non_gpu_kWh=0.0975,server_kWh=1.034337747926591)
add('C06',read('multi_cpu_unknown'),'partial','旧例，同机多作业各自 Cp 不同且无合并依据，GPU 已知，主机与入口未核定',
    train_gpu_kWh=0.906837747926591,train_cpu_kWh=None,server_kWh=None,center_kWh=None,coverage=0.0)
add('C07',read('train_direct'),'complete','旧例，B 已给，Cp 未知也不重复要求拆分',
    train_cpu_kWh=None,train_residual_kWh=None,non_gpu_kWh=0.0875,server_kWh=0.6255555581848512)

# Only change reporting windows. Keep full input rows and physical assignments.
for k, original, second in [('D01','train24x8',450),('D02','moving',317)]:
    x=read(original)
    cut=shift(x['schedule']['start'],second)
    x['schedule']['cuts']=[cut]
    add(k+'_full',x,'complete','含相同切点的完整计算，供续算对照')
    first,second_part=deepcopy(x),deepcopy(x)
    first['schedule']['end']=cut
    second_part['schedule']['start']=cut
    add(k+'_head',first,'complete','仅裁报告窗，原始行完整保留，生成断点')
    add(k+'_tail',second_part,'resume','必须使用前段断点续算。与同切点整段对齐',
        checkpoint_from=k+'_head',compare_with=k+'_full')
    if k=='D01':
        second_part['schedule']['jobs']=[]
        for r in second_part['schedule']['states']:
            r['state']='off'
        add('D03',second_part,'reject_resume','后段漏传且关机，保留作业登记，必须拒绝',
            checkpoint_from=k+'_head')

a.out.mkdir(parents=True,exist_ok=False)
dst=a.out/'inputs'
dst.mkdir()
for name,blob in payloads.items():
    (dst/(name+'.json')).write_bytes(blob)
(a.out/'expectations.json').write_bytes(encode(specs))
print('Wrote',len(specs),'cases to',a.out)
