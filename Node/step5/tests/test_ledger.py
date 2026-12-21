"""Synthetic checks. The 42 supplied IDs are labels only. Dispatch uses input shape."""
from pathlib import Path
import csv
import json
import math
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/'src'))
import ledger5 as L
import interval5 as I


def synthetic_context(d):
    # The kit expressly certifies unspecified identity, time and scope. These
    # defaults are never called in production or for measurements.
    installed,sockets=d.get('gpu_installed',1),d.get('sockets',0) or 0
    gpu=[chr(97+i) for i in range(installed)]
    cpu=list(range(1,sockets+1))
    meta=dict(count_unit='node',measured='AC',requested='AC',independent_N=True,synced=True,
              full_gpu_domain=True,statistic='time_mean',mask_N='M1',mask_G='M1',mask_C='M1',
              N_host=1,G_host=1,C_host=1,feeds_installed=1,feeds_measured=1,
              physical_gpu_ids=gpu,inventory_gpu=gpu,physical_cpu_ids=cpu,inventory_cpu=cpu,
              gpu_installed=installed,group_verified=True,scope='all_packages',
              separate_domains=True,separate_DRAM=True)
    return {**meta, **d}


from synthetic5 import query,record as make_record,fixture,event

def fixture_record(target,mode='P'):
    q=dict(query(mode),target_id=target)
    return make_record(q,value=520,ident='test_'+target)

def count_targets(d):
    demands=[fixture_record(k) for k in d['demand_ids']]
    records=[fixture_record(k) for k in d['eligible_source_targets']]
    reg=fixture(query(),records)
    changes=reg['events']
    before=L.coverage(d['demand_ids'],records,changes,demands,registry=reg)
    changes.append(event(fixture_record(d['revoked_target']),'planning',2,'revoked'))
    after=L.coverage(d['demand_ids'],records,changes,demands,registry=reg)
    return dict(before_covered=before['covered'],after_covered=after['covered'],denominator=before['denominator'])

def lifecycle(d):
    def path(mode,scope):
        r=fixture_record('fixture',mode);r['record_id']=d['record']
        reg=fixture(query(mode),[r])
        r.update(d.get('edits',{}))
        log=[];sequence=[]
        for i,step in enumerate(d['stages'],1):
            who='planning' if step.endswith('planning') else 'local'
            status='approved' if step.startswith('approved_') else 'revoked' if step.startswith('revoked') else step
            log.append(event(r,who,i,status))
            if step=='edit':r['value_W']+=1
            sequence.append(bool(L.grants([r],log,{**r,**d.get('request',{})},scope,reg)))
        return sequence
    return dict(local_available=path('K','local'),transferred_available=path('P','planning'))


def pair_rows(d):
    p=d['pair_id']
    rows=[dict(pair_id=k,abs_error_W=e,mode='test',model_id='synthetic',
               scan=d.get('scan',['s']*len(p))[i],window_id=d.get('ids',list(map(str,range(len(p)))))[i])
          for i,(k,e) in enumerate(zip(p,d['abs_error_W'],strict=True))]
    for row,updates in zip(rows,d.get('edits',[])):
        row.update(updates)
    return L.pair_summary(rows,d.get('percentile',90)/100)


def log_case(data):
    from measurement_plan.analyze import evaluate
    evaluated=evaluate(data)
    wins={w['window_id']:w for w in evaluated['windows']}
    op=wins['run']
    stop=next(r for r in evaluated['pairs'] if r['pair_id']=='stop' and r.get('component')=='B') if op['state']=='S2' and wins['post']['state']=='S1' else {}
    return dict(B=op['B_NG_W'],R=op['R_NGC_W'],available_B=op['candidate_B'],available_R=op['candidate_R'],
                approved=op['eligible_B'] or op['eligible_R'],seconds=op['valid_NG_s'],
                drift=len(evaluated['drift']),state=op['state'],status=wins['post']['state'],
                transition_Wh=stop.get('transition_Wh'),recorded=stop.get('observed_event'),cut=stop.get('cutB_W'),
                sensitivity_rows=len(evaluated['sensitivity']),intervals=len(evaluated['intervals']))


def fixture_ratio(scope='all', k=.8, reference=500, B=360, all_active=False):
    """Synthetic evidence for both sides of one ratio, never a calibration."""
    cards=['g0','g1','g2','g3']
    active=cards[:] if all_active else cards[:2]
    context=dict(host_id='synthetic',deployment_id='test',ratio_contract='arithmetic_v1',ratio_scope=scope)
    side=dict(context,gpu_ids=cards if scope=='all' else active,unit='W',duration_s=60,statistic='steady_mean')
    d=dict(context,window_id='point',installed=len(cards),active=len(active),physical_gpu_ids=cards,
           active_gpu_ids=active,ratio=k,ratio_definition='G_target_W/G_reference_W',ratio_matched=True,
           reference_W=reference,reference_window_id='anchor',reference_reading_key='synthetic/anchor',
           Bt=B,same_boundary=True,boundary='AC_input',
           numerator=dict(side,window_id='point'),
           denominator=dict(side,window_id='anchor',W=reference,measured=True,reading_key='synthetic/anchor'))
    if scope=='active' and not all_active:
        d.update(inactive_W=[30,40],inactive_gpu_ids=cards[2:],inactive_host_id='synthetic',inactive_window_id='point')
    return d


def fixture_log():
    """Two complete feeds, two boards, two packages. Intervals are one second, for arithmetic only."""
    import datetime
    def utc(i):
        return datetime.datetime.fromtimestamp(1700000000+i,datetime.timezone.utc).isoformat()
    context=dict(host_id='synthetic',session_id='s')
    host=dict(context,service_source='test',action_source='trace',count_unit='node',host_proof='manifest',topology_id='t',topology_source='lab',
              sync_proof='bench',policy='test',clock_log='lab',background_list='OS',independent_N='True',
              independent_domains='True',active_feeds='["a","b"]',installed_gpus='2',physical_gpu_ids='["a","b"]',
              installed_sockets='2',physical_socket_ids='["a","b"]')
    segments=[('pre0','S0',0,2,900,200,180),('pre','S1',2,4,940,220,200),('run','S2',4,6,1550,800,210),
              ('drain','transition',6,7,1000,250,200),('post','S1',7,9,960,230,199),
              ('post0','S0',9,11,910,210,180)]
    readings=[]; channels=[]
    for k,port in enumerate(['AC_input','board','package']):
        for device in 'ab':
            channel='NGC'[k]+'-'+device
            channels.append(dict(context,quantity='NGC'[k],channel_id=channel,physical_device_id=device,
                                 meter_kind='mean_end_W',verified='True',meter_boundary=port,native_unit='W',
                                 parent_domain='',derived_from='',mapping_proof='proof',clock_source='test',source_id='s',
                                 sample_ms='1000',refresh_ms='1000',offset_ms='0',max_gap_s='1',modulus_J='',max_W=''))
            for i in range(12):
                values=next(seg[4:] for seg in segments if seg[2]<max(1,i)<=seg[3])
                readings.append(dict(context,channel_id=channel,utc_time=utc(i),native_value=str(values[k]/2),
                                     quality_flag='ok',raw_locator='synthetic memory'))
    windows=[];logs=[]
    block=dict(context,block_id='b')
    for w,state,start,end,*_ in segments:
        shared=dict(block,run_id='run',window_id=w,deployment_id='d')
        windows.append(dict(shared,kind='transition' if w=='drain' else 'stable',expected_state=state,phase=w,action_id='z' if w=='drain' else '',
                            policy='test',topology_id='t',service_mode='online',plan_req_s='1' if w=='run' else '0',
                            start_utc=utc(start),end_utc=utc(end)))
        if w!='drain':
            active=str(state!='S0')
            requests='2' if w=='run' else '0'
            logs.append(dict(shared,utc_time=utc(start),end_utc=utc(end),event_source='test',quality_flag='ok',
                             request_count=requests,completion_count=requests,new_accepts=requests,rejection_count='0',
                             failed='0',in_flight='0',decoding='0',queued='0',engine_loaded=active,resident=active,
                             warm=active,ready=active,overlaps_call=str(w=='run'),stable='True',background_clean='True'))
    events=[dict(block,event_block='z',event_source='trace',run_id='run',deployment_id='d',
                 from_window='run',to_window='post',quality_flag='ok',milestone=k,utc_time=utc(t))
            for k,t in [('stop_send',6),('last_completion',6.9),('empty_ready',7)]]
    pairs=[dict(block,pair_id='stop',from_window='run',to_window='post',shared_baseline_id='post',
                run_id='run',event_source='trace',deployment_id='d',
                contrast='stop',transition_ids='drain',event_block='z')]
    return dict(hosts=[host],channels=channels,readings=readings,windows=windows,measurement_log=logs,
                pairs=pairs,milestones=events)


def field_checks(add):
    def row(title,edit=None,**expected):
        d=fixture_log()
        if edit:
            edit(d)
        add(title,{'field_log':d},**expected)
    row('合成实测导入全链路',B=750,R=540,available_B=True,available_R=True,approved=False,seconds=2,
        drift=6,state='S2',status='S1',transition_Wh=1000/3600,recorded=True,cut=20,
        sensitivity_rows=48,intervals=11)
    row('拓扑缺一路封装',lambda d:d['channels'][-1].update(verified='False'),available_B=True,available_R=False,B=750,R=None)
    row('封装物理别名',lambda d:d['channels'][-1].update(physical_device_id='a'),B=750,R=None)
    row('仅保留一条供电路',lambda d:d['channels'][1].update(verified='False'),B=None,available_B=False)
    row('缺一路未参与卡',lambda d:d['channels'][3].update(verified='False'),B=None)
    row('整机为拼合值',lambda d:d['hosts'][0].update(independent_N='False'),error='ValueError')
    row('时区缺失',lambda d:d['windows'][0].update(start_utc='2026-01-01T10:00:00'),error='ValueError')
    row('服务日志时段不完整',lambda d:d['measurement_log'][2].update(end_utc=d['measurement_log'][2]['utc_time']),
        state='unconfirmed',available_B=False)
    row('排空后仍有在途',lambda d:d['measurement_log'][3].update(in_flight='3'),status='unconfirmed')
    row('无最后完成标记保留端点差',lambda d:d['milestones'].pop(1),recorded=False,cut=20,transition_Wh=None)
    row('异常时段不补零',lambda d:d['readings'][5].update(quality_flag='missing'),seconds=1,available_B=False)
    row('同端点不同配对名',lambda d:d['pairs'].append({**d['pairs'][0],'pair_id':'stop2'}),error='ValueError')
    row('重复登记同窗',lambda d:d['windows'].append({**d['windows'][0],'window_id':'dup'}),error='ValueError')


def run_case(d):
    if 'field_log' in d:
        return log_case(d['field_log'])
    if 'q' in d:
        return L.difference_quantile(d)
    if 'N_W' in d:
        if 'seconds' in d:
            return I.interval_means(d)
        return L.decompose(synthetic_context(d))
    if 'valid_NGC_s' in d:
        return dict(pass_NGC=I.fraction(d['valid_NGC_s'],d['window_s'],d['min_coverage']))
    if 'counter_J' in d:
        a=d['counter_J']
        return dict(integrate_across_reset=all(I.counter_step(x,y,1,status=d['status']) is not None for x,y in zip(a,a[1:])))
    if any(k in d for k in ('Gt','G_all_W','G_active_group_W','ratio')):
        if 'G_active_group_W' in d:
            # A single verified active group and exactly the given inactive cards.
            d={'installed':1+len(d['inactive_W']),'active':1,**d}
        return L.account(d)
    if 'before' in d:
        return L.change(d['before'],d['after'])
    if 'arrivals' in d:
        return dict(S1_confirmed=L.state(d)=='S1',state=L.state(d))
    if 'start_mean' in d:
        return L.endpoint(d)
    if 'pair_id' in d:
        return pair_rows(d)
    if 'feature' in d:
        return dict(accepted=L.feature_allowed(d))
    if 'regime' in d:
        # When omitted the kit assumes disjoint independently identified raw windows.
        return dict(valid_split=L.valid_split({'train_parent':['tr'],'test_parent':['te'],**d}))
    if 'G_observed' in d:
        return L.conditional_error(d)
    if 'C' in d:
        return L.operator_identity(d)
    if 'eC_W' in d:
        return L.mse_terms(d)
    if 'provenance' in d:
        return L.scenario(d)
    if 'demands' in d:
        return L.score_support(d)
    if 'demand_ids' in d:
        return count_targets(d)
    if 'stages' in d:
        return lifecycle(d)
    if 'topology' in d:
        return dict(resolved=L.resolve_topology(d['host'],d['domain'],d['ids'],d['inventory'],d['topology']))
    if 'pieces' in d:
        return I.align(d['pieces'],0,d['duration'])[0]
    if 'readings' in d:
        return dict(segments=I.segments(**d))
    if 'windows' in d:
        if 'drift_key' in d:
            return I.drift(*d['windows'],d['drift_key'])
        return I.paired(*d['windows'],d.get('component','B'))
    if 'nodes' in d and set(d).issubset({'nodes','installed','active'}):
        return dict(accepted=L.valid_config(d))
    if any(k in d for k in ('fleet','racks','nodes')):
        return L.scale(d)
    raise RuntimeError('unmapped input: '+str(d.keys()))


def additional():
    tests=[]
    def add(test,d,**expected):
        tests.append(dict(case_id='A%03d'%(len(tests)+1),test=test,inputs=d,expected=expected))
    common=dict(N_W=1600,gpu_installed=4,gpu_active=2,gpu_W=[250,250,50,50],cpu_W=[110,90],sockets=2)
    for msg, change in [
        ('柜级分摊',dict(count_unit='rack')),('子项拼合总表',dict(independent_N=False)),('不同步',dict(synced=False)),
        ('不同有效区间',dict(mask_G='M2')),('不同主机拼接',dict(G_host=2)),('重复计入板卡与虚拟分区',dict(full_gpu_domain=False)),
        ('统计量为分位数',dict(statistic='p95')),('统计量为中位数',dict(statistic='median')),
        ('未知物理板卡',dict(physical_gpu_ids=['a','b','c','?'])),('同给全组与逐卡',dict(G_W=600)),
        ('未验证整机供电路',dict(feeds_installed=None)),('负板卡功率',dict(gpu_W=[1,2,3,-1]))]:
        add(msg,{**common,**change},B_W=None,R_W=None)
    for msg,change in [
        ('CPU与GPU共用域',dict(separate_domains=False)),('CPU包含核心子域',dict(scope='packages_plus_core')),
        ('第三路缺失',dict(sockets=3)),('CPU交集不同',dict(mask_C='M2')),('CPU缺少物理映射',dict(physical_cpu_ids=None)),
        ('套接字前导零别名',dict(physical_cpu_ids=[1,'01']))]:
        add(msg,{**common,**change},B_W=1000,R_W=None)
    add('负余项不截零',{**common,'N_W':790},B_W=190,R_raw_W=-10,R_W=None,flag_negative=True)
    add('功率已聚合一次',{**common,'gpu_W':None,'G_W':600},G_W=600,R_W=800)
    add('独立DRAM缺证明',{**common,'DRAM_separate_W':80,'separate_DRAM':False},R_W=800,R_without_DRAM_W=None)
    top=dict(host='A',domain='package',proof='inventory',aliases={'socket1':1,'socket-1':1})
    base=dict(host='A',domain='package',ids=['socket1','socket-1'],inventory=[1,2],topology=top)
    add('同一路的不同名称',base,resolved=None)
    good={**top,'aliases':{'socket1':1,'socket-1':2}}
    add('相似名称且证实两路',{**base,'topology':good},resolved=[1,2])
    add('拓扑跨机复用',{**base,'topology':good,'host':'B'},resolved=None)
    add('拓扑跨域复用',{**base,'topology':good,'domain':'GPU'},resolved=None)
    add('直接路径',dict(Gt=800,Bt=750),Nt=1550)
    add('分项路径',dict(Gt=800,Ct=210,Rt=540),Nt=1550)
    add('整机基准路径',dict(Nb=900,Gb=200,Gt=800,dB=50),Nt=1550)
    add('非卡基准路径',dict(Bb=700,Gt=800,dC=30,dR=20),Nt=1550)
    add('有符号负增量',dict(Bb=700,Gt=800,dC=-30,dR=-20),Nt=1450)
    add('完全相容的比值参考',fixture_ratio(reference=1000,B=750),Nt=1550)
    for msg,d in [
        ('冲突的绝对值',dict(Bt=750,Ct=210,Rt=540)),('同时提交基准与绝对值',dict(Bt=750,Bb=700,dB=50)),
        ('重复的增量',dict(Bb=700,dC=30,dR=20,dB=50)),('缺R增量',dict(Bb=700,dC=30)),
        ('缺基准',dict(dB=50)),('负基准差',dict(Nb=80,Gb=100,dB=50)),('基准不闭合',dict(Bb=700,Cb=200,Rb=300,dB=50)),
        ('相对与绝对重复',dict(Bt=750,ratio=.8,reference_W=1000)),('范围不一致',dict(Bt=750,same_boundary=False))]:
        add(msg,dict(Gt=800,**d),Nt=None,accepted=False)
    add('未参与卡少报',dict(G_active_group_W=400,inactive_W=[50],active=2,installed=4,Bt=750),Nt=None)
    add('相对参考未核实',dict(ratio=.8,reference_W=1000,Bt=750),Nt=None)
    add('相同偏差抵消',dict(nodes=1000,before_bias_W=10,after_bias_W=10),cut_bias_kW=0)
    add('无单机功率',dict(nodes=100,power_each=None),accepted=False,subtotal_kW=None)
    for d in [dict(nodes=-1),dict(nodes=True),dict(nodes=1.1),dict(nodes=0,hours=-1),dict(nodes=1,racks=2),
              dict(nodes=10,shared_B_W=1,power_each=2),dict(fleet=10,active_nodes=11,shared_B_W=100)]:
        add('非法规模或重复基载',d,accepted=False)
    add('三小时电量',dict(nodes=100,power_each=100,hours=3),subtotal_kW=10,energy_MWh=.03)
    ready=dict(ready=True,warm=True,arrivals=0,waiting=0,inflight=0,decoding=0,background_clean=True,events_complete=True,
               stable=True,resident=True,engine_loaded=True,overlaps_call=False,service_mode='online')
    add('服务就绪',ready,S1_confirmed=True)
    for change in [dict(inflight=1),dict(ready=False),dict(service_mode='offline_batch'),dict(overlaps_call=True),dict(events_complete=False)]:
        add('待机条件不齐',{**ready,**change},S1_confirmed=False)
    add('确认裸空闲',{**ready,'engine_loaded':False,'resident':False,'ready':False},state='S0')
    for msg,d in [('工作量含实测吞吐',dict(regime='K',feature='completed_tok_s_measured')),
                  ('CPU预测含预测GPU',dict(regime='P',feature='G_pred_W',component='C')),
                  ('CPU预测含实测GPU',dict(regime='K',feature='G_W',component='C')),
                  ('余项训练含目标功率',dict(regime='P',feature='N_W',component='R'))]:
        add(msg,d,accepted=False)
    add('计划请求率合法',dict(regime='P',feature='plan_req_s'),accepted=True)
    add('异名重复来源',dict(regime='P',held_level='family',train_family=['z'],test_family=['z']),valid_split=False)
    add('跨折共用基准',dict(regime='K',train_baseline=['x'],test_baseline=['x'],test_start=20,calibration_end=10),valid_split=False)
    add('独立历史标定',dict(regime='K',calibration_end=100,test_start=100),valid_split=True)
    add('分项训练窗不同',dict(x=[0,1,2],C=[10,10,50],R=[100,80,60],test_x=3,train_C=[0,1]),same_support=False,equal_predictions=False)
    add('相同权重与固定正则化',dict(x=[0,1,2],C=[10,10,50],R=[100,80,60],test_x=3,weights=[1,3,5],ridge=.5),equal_predictions=True)
    add('选择性拒答',dict(demands=['a','b','c','d'],direct=['a','b','d'],split=['a','b']),common=2,direct_coverage=.75,split_coverage=.5,ignored=1)
    for data in [dict(pair_id=['a'],abs_error_W=[3]),dict(ids=['x','x']),dict(scan=['s','s2']),
                 dict(abs_error_W=[2,3]),dict(edits=[dict(truth_W=1,prediction_W=2)]*2)]:
        add('配对缺端重复或矛盾',{**dict(pair_id=['a','a'],abs_error_W=[2,2]),**data},error='ValueError')
    life=dict(record='test',stages=['approved_local','approved_planning','revoked_planning','revoked'])
    add('分级授权及撤销',life,local_available=[True,True,True,False],transferred_available=[False,True,False,False])
    add('修改数值后授权过期',dict(record='test',stages=['approved_local','edit']),local_available=[True,False])
    for upd in [dict(request={'gpu_sku':'unknown'}),dict(request={'sockets':1}),dict(edits={'verified_NG':False}),
                dict(edits={'provenance':'vendor_estimate'}),dict(edits={'component':'R','verified_C':False})]:
        add('证据不足或未知配置不自动回退',{**life,**upd},transferred_available=[False]*4)
    add('交集不足，不能按首末重合',dict(pieces={'N':[[[0,20,100,100],[30,100,100,100]]],
                'G':[[[0,80,40,40],[90,100,40,40]]]},duration=100),valid_NG_s=80,pass_NG=False)
    add('局部截边梯形积分',dict(pieces={'N':[[[-5,15,120,200]]],'G':[[[0,10,20,20]]]},duration=10),
        valid_NG_s=10,B_NG_W=140,B_NGC_W=None)
    add('正确回绕',dict(readings=[[0,990,'ok'],[1,10,'single_wrap']],kind='counter_J',max_gap_s=1,modulus=1000,max_W=100),segments=[[0,1,20,20]])
    add('多次回绕不确定',dict(readings=[[0,990,'ok'],[1,10,'single_wrap']],kind='counter_J',max_gap_s=1,modulus=1000,max_W=1001),segments=[])
    add('缺口不得填平',dict(readings=[[0,200,'ok'],[10,220,'ok']],kind='instant_W',max_gap_s=1),segments=[])
    add('重复时戳',dict(readings=[[1,200,'ok'],[1,220,'ok']],kind='instant_W',max_gap_s=1),error='ValueError')
    w=dict(host_id='a',session_id='session',topology_id='t',policy='p',boundary='AC',deployment_id='d',state='S1',
           window_id='w1',start_s=0,end_s=10,pass_NG=True,negative_NG=False,B_NG_W=600,N_NG_W=800,G_NG_W=200)
    x={**w,'state':'S2','start_s':20,'end_s':30,'window_id':'w2','B_NG_W':610,'N_NG_W':910,'G_NG_W':300}
    y={**w,'start_s':40,'end_s':50,'window_id':'w3','B_NG_W':630,'N_NG_W':830}
    add('基线漂移与反转',dict(windows=[w,x,y],drift_key='B_NG_W'),drift_W=30,sign_flip=True,interpolated_delta_W=-5)
    add('对照符号和闭合',dict(windows=[w,x]),deltaB_W=10,cutB_W=-10,gap_B_W=0)
    for q in [dict(host_id='b'),dict(session_id='second'),dict(deployment_id='d2'),dict(window_id='w1'),
              dict(start_s=9),dict(policy='p2'),dict(pass_NG=False)]:
        add('拒绝不兼容端点',dict(windows=[w,{**x,**q}]),error='ValueError')
    field_checks(add)
    return tests


def matches(a,b):
    if L.number(b):
        return L.number(a) and math.isclose(a,b,rel_tol=0,abs_tol=1e-9)
    if isinstance(b,list):
        return isinstance(a,(list,tuple)) and len(a)==len(b) and all(matches(x,y) for x,y in zip(a,b))
    return type(a)==type(b) and a==b


class Ledger(unittest.TestCase):
    def test_accounting(self):
        supplied=json.loads((ROOT/'examples/acceptance.json').read_text('utf-8-sig'))['cases']
        self.assertEqual(len(supplied),42)
        result=[]
        dumps=lambda o:json.dumps(o,ensure_ascii=False,sort_keys=True,allow_nan=False,separators=(',',':'))
        for origin, cases in [('kit',supplied),('extension',additional())]:
            for case in cases:
                x,expected=case['inputs'],case['expected']
                try:
                    actual=run_case(x)
                except ValueError as exc:
                    actual=dict(error=type(exc).__name__,reason=str(exc))
                ok=all(k in actual and matches(actual[k],v) for k,v in expected.items())
                result.append(dict(case_id=case['case_id'],origin=origin,test=case['test'],inputs=dumps(x),
                                   expected=dumps(expected),actual=dumps(actual),passed=ok,atol=1e-9))
                with self.subTest(case=case['case_id']):
                    self.assertTrue(ok,(expected,actual))
        self.assertEqual(len(result),len({r['case_id'] for r in result}))
        with (ROOT/'tests/ledger_results.csv').open('w',encoding='utf-8-sig',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=list(result[0]),lineterminator='\n')
            writer.writeheader()
            writer.writerows(result)


if __name__=='__main__':
    unittest.main()
