"""Offline CPU query. Original conditions, scenarios and approved parameters use separate fields."""
from pathlib import Path
import sys,csv,json,argparse
from functools import lru_cache
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'src'))
from ledger4 import count,number,value,identity,devices
def read(path):
    with (ROOT/path).open(encoding='utf-8-sig',newline='')as f:return list(csv.DictReader(f))
def write(path,rows):
    path=Path(path).resolve()
    if not path.is_relative_to(ROOT):raise ValueError('输出须在 Node/step4')
    path.parent.mkdir(exist_ok=True,parents=True)
    with path.open('w',encoding='utf-8-sig',newline='')as f:
        w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for z in rows for k in z)),lineterminator='\n')
        w.writeheader();w.writerows(rows)
COUNTS={'sockets','gpu_installed','gpu_active','nodes','fleet_nodes','batch_size','service_instances','task_count'}
NUM=COUNTS|{'rate_before_req_s','rate_after_req_s','tdp_per_socket_W'}
CONFIG=set('platform cpu_model sockets gpu gpu_installed gpu_active policy engine model deployment service_instances task_count rate_before_req_s rate_after_req_s batch_size host_id record_id tdp_per_socket_W reference_window'.split())
META=set('question case_id target mode unit nodes fleet_nodes from_state to_state allow_scenario'.split())
STATES={'C0':('','S0'),'C1':('','S1'),'C2':('','S2'),'dC01':('S0','S1'),'dC12':('S1','S2'),'dC02':('S0','S2'),'dC22':('S2','S2'),'cut22':('S2','S2'),'cut21':('S2','S1'),'cut20':('S2','S0'),'N':('','')}
def key(s):return ' '.join(str(s).split()).casefold()
def known(s):return identity(str(s) if type(s)is float else s)is not None
def same(k,a,b):
    if not known(a)or not known(b):return False
    return number(a)==number(b)if k in NUM else key(a)==key(b)
def matches(q,r):return all(same(k,q[k],r.get(k)) for k in q.keys()&CONFIG)
def normalize(q):
    if not isinstance(q,dict)or any(type(k)is not str for k in q):raise ValueError('需单条键值对象，检查 CSV 列数')
    if 'nodes'in q and (q['nodes']is None or not str(q['nodes']).strip()):raise ValueError('开机数不可留空，省略字段才默认为 1 台')
    if any(isinstance(v,(list,dict,tuple))or (type(v)is bool and k!='allow_scenario')for k,v in q.items()):raise ValueError('字段须为单值，布尔值限情景开关')
    q={k:(s.strip() if isinstance(s,str)else s)for k,s in q.items()if s is not None and str(s).strip()}
    if set(q)-CONFIG-META:raise ValueError('不支持的输入或实测特征 '+','.join(sorted(set(q)-CONFIG-META)))
    if q.get('target')not in STATES or q.get('mode')not in ('P','K'):raise ValueError('需指定合法 target 及 P/K')
    if q.get('unit','node')!='node':raise ValueError('仅按开机物理服务器 node 计量')
    q.setdefault('nodes',1)
    for k in NUM&q.keys():
        if k in COUNTS:q[k]=count(q[k],k in ('nodes','gpu_active','task_count','fleet_nodes','gpu_installed'))
        elif value(q[k]) is None:raise ValueError('缺数值')
    if q['nodes']>q.get('fleet_nodes',q['nodes']):raise ValueError('开机组超过总台数')
    if 'tdp_per_socket_W'in q and number(q['tdp_per_socket_W'])<=0:raise ValueError('TDP 须为正数')
    if 'gpu_installed'in q and q.get('gpu_active',0)>q['gpu_installed']:raise ValueError('参与卡超过实装')
    for k,x in zip(('from_state','to_state'),STATES[q['target']]):
        if k in q and (q[k]not in ('S0','S1','S2')or x and q[k]!=x):raise ValueError('状态与目标不符')
    if q.get('from_state')and q['target'].startswith('C'):raise ValueError('单态查询请仅指定 to_state')
    if q['target']in ('dC22','cut22') and {'rate_before_req_s','rate_after_req_s'}<=q.keys() and number(q['rate_before_req_s'])==number(q['rate_after_req_s']):raise ValueError('同一请求档无法构成两档变化')
    for k,s in zip(('rate_before_req_s','rate_after_req_s'),STATES[q['target']]):
        if k in q and s in ('S0','S1')and number(q[k])>0:raise ValueError('空闲或就绪无请求状态与正请求率冲突')
    if key(q.get('allow_scenario',False))not in ('true','false'):raise ValueError('allow_scenario 只接受 true/false')
    q['allow_scenario']=key(q.get('allow_scenario',False))=='true'
    if q['mode']=='P' and q.get('reference_window'):raise ValueError('事前模式禁止使用目标机实测标定窗')
    return q
@lru_cache(maxsize=1)
def database():
    hosts={r['host_id']:r for r in read('idle/hosts.csv')}
    windows={r['window_id']:r for r in read('idle/windows.csv')}
    readings=read('idle/socket_readings.csv')
    records=[]
    for z in read('idle/anchors.csv'):
        if z['strict']!='True'or z['state']!='S0':continue
        w=windows[z['case_id']];h=hosts[z['host_id']]
        p=[s for s in readings if s['window_id']==z['case_id']and s['domain']=='package'and s['unit']=='W']
        if not (w['host_id']==h['host_id']and z['cpu_model']==h['cpu_model']and w['status']=='formal_summary'and w['state']=='S0'and w['state_quality']=='已确认'and w['meter_class']=='已核实全机封装'):continue
        if not len(p)==count(z['n'])==len(devices([s['socket_id']for s in p])or ())==count(h['sockets_installed']):continue
        if not all(value(s['value'])for s in p)or number(z['TDP_W'])!=number(h['tdp_per_socket_W']):continue
        if not number(w['CPU_mean_W'])==number(z['total_W'])==sum(number(s['value'])for s in p):continue
        if z['case_id']!='IJAVA_0':continue
        records.append(dict(target='C0',record_id=z['case_id'],host_id=h['host_id'],cpu_model=h['cpu_model'],platform=h['platform'],tdp_per_socket_W=z['TDP_W'],sockets=z['n'],policy=h['bios_policy'],power_W=z['total_W'],proof=z['proof'],source_id=z['source'],state_ok=True,meter_ok=True,scope_ok=True))
    return tuple(records)
def query(data,db=None):
    try:
        request=json.dumps(data,ensure_ascii=False,sort_keys=True,allow_nan=False)
        q=normalize(data)
    except (ValueError,TypeError) as err:
        q=None
        problem=str(err)
        request=json.dumps(data,ensure_ascii=False,default=str)
    if not isinstance(data,dict):data={}
    out=dict(case_id=data.get('case_id','demo'),target=data.get('target',''),mode=data.get('mode',''),unit='W/node',
             nodes=q['nodes']if q else None,fleet_nodes=q.get('fleet_nodes','')if q else None,accepted=False,status='缺证',record_id='',host_id='',source_id='',policy='',value_W=None,reported_W=None,scenario_W=None,proxy_W=None,subtotal_kW=None,scenario_kW=None,reported_node_delta_W=None,
             available='',missing='',next_field='',path='精准匹配，无自动回退',limits='仅当前开机组，条件分支互斥，不得外推全场',request=request)
    def reject(why,need,status='缺证',info=''):
        return [dict(out,missing=why,next_field=need,status=status,available=info)]
    if q is None:return reject(problem,'核对输入、数值单位和状态','非法输入')
    t=q['target'];n=q['nodes']
    if q['mode']=='K'and (not known(q.get('reference_window'))or not known(q.get('host_id'))):
        return reject('缺指定主机与已批准的独立标定窗','host_id、reference_window、独立时长及状态日志')
    if n==0:return [dict(out,status='本组未开机',subtotal_kW=0,limits='仅本组开机台数为零，单机功率未知，关机待机另计')]
    if t=='N':
        return reject('缺同机状态锚点、全卡功率及余项变化，CPU 单项也未获该机批准','同机 C0/C2、N0、G0、G2、ΔR02 与同窗覆盖','分项缺证','可核对 CPU 型号和实装颗数，不能把绝对 CPU 功率加入已有整机基载')
    if q.get('task_count',1)>1 or q.get('service_instances',1)>1:
        return reject('同机共享的部署及交互作用未核实','同机单跑和并跑、实例数、资源划分及共同基线',info='按物理节点只计一份基载')
    if not known(q.get('cpu_model'))and not (q.get('host_id')or q.get('record_id')):
        return reject('GPU 机型或数量无法确定 CPU 功率','实装 CPU 精确 SKU、颗数、功耗策略及目标状态')
    approved=database() if db is None else db
    candidates=[]
    for r in approved:
        if r.get('target')!=t or not matches(q,r):continue
        if not all(r.get(x)is True for x in ('state_ok','meter_ok','scope_ok')):continue
        if not all(known(r.get(k))for k in ('host_id','record_id','cpu_model','sockets','source_id')):continue
        if not (q.get('record_id')or q.get('host_id')):continue
        if r.get('power_W') in ('',None):continue
        if t in ('C0','C1','C2')and number(r['power_W'])<=0:continue
        if n!=1:return reject('该物理机实测不能直接复制到多台','每台主机实装、策略与独立验证')
        watts=float(number(r['power_W']))
        candidates.append(dict(out,accepted=True,status='原机原态查值',value_W=watts,subtotal_kW=watts/1000,
            record_id=r['record_id'],host_id=r['host_id'],source_id=r['source_id'],policy=r.get('policy',''),
            available=r.get('proof',''),next_field='异机使用须另核策略、实装与测量',limits='原机查询，无未知机预测精度。策略空白仅表示未披露，不可与指定策略匹配'))
    if candidates:return candidates
    if q['mode']=='K':return reject('当前未登记兼容的标定组合','核准参考窗、目标主机和部署关联')
    if t in ('dC22','cut22','C2')and q.get('model'):
        v=[r for r in read('audit/blackwell.csv')if r['version']=='v2']
        for x in v:
            match=dict(cpu_model='Xeon Platinum 8558',sockets=2,gpu='RTX PRO 6000 Blackwell Server Edition',gpu_installed=2,gpu_active=x['model_gpu_count'],policy='deep_idle_disabled',engine='vLLM',model=x['model'],deployment=x['deployment'].removesuffix(' + idle'),rate_after_req_s=x['req_s'])
            required=set(match)-{'engine'}
            if not required<=set(q)or not matches({k:z for k,z in q.items()if k!='rate_before_req_s'},match):continue
            p=x
            if t!='C2':
                p=next((r for r in v if r['model']==x['model']and r['deployment']==x['deployment'] and same('rate_before_req_s',q.get('rate_before_req_s'),r['req_s'])),None)
                if not p:continue
            elif 'rate_before_req_s'in q:continue
            s=-1 if t=='cut22' else 1
            z=s*(float(x['C_W'])-float(p['C_W']))if t!='C2'else float(x['C_W'])
            return [dict(out,status='原文同机描述',record_id=p['summary_id']+' '+x['summary_id']if t!='C2'else x['summary_id'],source_id='S02 v2',reported_W=z,reported_node_delta_W=s*(float(x['N_W'])-float(p['N_W']))if t!='C2'else None,available=x['deployment']+'，实装两卡，未参与卡仍在机内。每档据 3 个 300 s 窗汇总。',missing='无独立未知机器验证',next_field='同部署独立主机留出与逐窗记录',path='原文表 III 对照，保留原报精度',limits='非事前预测。两档均有请求，不能推得待机差值，原报零差保留')]
    if t=='C0'and q['allow_scenario']:
        ref=dict(cpu_model='EPYC 9554',sockets=2,gpu='H100 SXM',gpu_installed=4,platform='Kestrel',tdp_per_socket_W=360)
        if {'cpu_model','sockets','gpu','gpu_installed'}<=set(q) and matches(q,ref):
            row=next(r for r in read('idle/anchors.csv')if r['case_id']=='INLR_group')
            w=float(number(row['per_socket_reported_W'])*number(row['n']))
            assert number(row['conditional_scaled_W'])==number(w)
            return [dict(out,status='显式条件情景',source_id='NLR 附录 A',record_id=row['case_id'],scenario_W=w,scenario_kW=w*n/1000,available='跨节点每颗均值 '+row['per_socket_reported_W']+' W × 2。组内 SD 4.8 W/颗',path='显式 allow_scenario → 同型双路四卡 → 平台折算',missing='无目标节点同机裸空闲支持',next_field='原机双路映射与开机无服务稳定窗',limits='不能与不同机器运行值相减，不能直接用于节点或按颗数外推')]
    need={'C0':'实装颗数、策略与 S0 逐插槽稳定窗','C1':'预热就绪、空队列、无在途与持续功率','C2':'同部署与计划负荷实测','dC01':'同一台机器 S0 和预热后空队列 S1','dC12':'同部署 S1 及 S2 主窗','dC02':'同机 S0 与离线或在线运行主窗','dC22':'同部署的两档真实对照','cut21':'停止接单及排空记录、稳定 S1','cut20':'服务卸载并回到原机 S0 的记录','cut22':'调节前后两档同部署负荷证据'}[t]
    info='没有批准的精确参数'
    if key(q.get('cpu_model'))=='epyc 9554':
        info='同型号平台线索存在，未核目标机。'
        if t in ('C1','cut21','dC12','dC01'):info+='短时无活动与零到达不足以确认 S1。'
        if key(q.get('platform'))=='普通服务器':info+='普通服务器和加速器服务器间迁移未验证。'
    return reject('当前资料不能给出该配置的正式值',need,info=info)
def main():
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--input');g.add_argument('--json');p.add_argument('--output')
    a=p.parse_args()
    def unique(items):
        if len(dict(items))!=len(items):raise ValueError('JSON 字段重复')
        return dict(items)
    if a.input:
        with (ROOT/a.input).open(encoding='utf-8-sig',newline='')as f:
            table=csv.DictReader(f)
            if not table.fieldnames or len(set(table.fieldnames))!=len(table.fieldnames):raise ValueError('CSV 缺表头或字段重复')
            rows=list(table)
    else:rows=[json.loads(a.json,parse_float=str,object_pairs_hook=unique)]
    results=[r for q in rows for r in query(q)]
    if a.output:
        f=(Path.cwd()/a.output).resolve()
        if f.suffix.lower()!='.csv'or (f.exists()and not f.is_relative_to(ROOT/'results')):raise ValueError('使用新 CSV 文件或 results/ 下的输出文件')
        write(f,results)
    else:print(json.dumps(results,ensure_ascii=False,allow_nan=False,indent=2))
if __name__=='__main__':main()
