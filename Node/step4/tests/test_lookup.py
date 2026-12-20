"""Isolated lookup injection and withdrawal. Only the receipt in tests/ is written."""
import sys,subprocess,json
from pathlib import Path
R=Path(__file__).resolve().parents[1];sys.path[:0]=[str(R),str(R/'tests')]
from test_ledger import record,finish
import lookup as api
def main():
    rows=[]
    cases=api.read('examples/planning_cases.csv')
    assert len(cases)==len(set(q['case_id']for q in cases))==18
    plan={r['case_id']:r for r in cases}
    def add(k,q,expected,db=None):
        record(rows,k,q,expected,lambda d:api.query(d,db=db)[0])
    for q in cases:
        k=q['case_id'];w=dict(case_id=k,value_W=None,accepted=False,reported_W=None,scenario_W=None)
        if k=='P04':w.update(scenario_W=128.2)
        if k=='P09':w.update(reported_W=0,reported_node_delta_W=47)
        if k=='P10':w.update(reported_W=28,reported_node_delta_W=76)
        add(k,q,w)
    base=dict(record_id='IJAVA_0',mode='P',target='C0')
    no=dict(accepted=False,value_W=None,scenario_W=None,reported_W=None)
    add('source',base,dict(accepted=True,value_W=20.85,subtotal_kW=.02085))
    add('sku_without_host',dict(cpu_model='Xeon E5-2630 v4',mode='P',target='C0',sockets=2),no)
    for k,v in [('sockets',1),('policy','eco'),('gpu_installed',4),('mode','K'),('tdp_per_socket_W',8.5),('tdp_per_socket_W',850),('nodes',-1),('nodes',True),('nodes',2),('nodes',1.2),('target','C1'),('unit','rack'),('unit','kW'),('to_state','S1'),('cpu_model','Xeon E5-2630 v3'),('actual_cpu_W',20.85)]:
        add('wrong_'+k+str(v),dict(base,**{k:v}),no)
    for k,v in [('sockets',1),('gpu_installed',8),('policy','performance'),('platform','普通服务器'),('allow_scenario',False)]:
        add('NLR_'+k,dict(plan['P04'],**{k:v}),no)
    for k,v in [('gpu_active',1),('model','Qwen'),('gpu_installed',8),('policy','eco'),('rate_after_req_s',.8),('deployment','BF16 TP1'),('rate_before_req_s',0),('to_state','S1')]:
        add('BW_'+k,dict(plan['P09'],**{k:v}),no)
    add('reverse',dict(plan['P10'],rate_before_req_s=8,rate_after_req_s=4),dict(reported_W=-28,accepted=False))
    add('scale',dict(plan['P04'],nodes=600,fleet_nodes=1000),dict(scenario_kW=76.92,accepted=False))
    mock=dict(host_id='test-only',cpu_model='unit',sockets=2,policy='eco',target='C0',source_id='fixture',power_W=80,scope_ok=True,state_ok=True,meter_ok=True,record_id='mock-1',tdp_per_socket_W=2000)
    q=dict(mode='P',host_id='test-only',target='C0',cpu_model='unit')
    add('before',q,no)
    add('inject',q,dict(accepted=True,value_W=80),[mock])
    for flag in ['scope_ok','state_ok','meter_ok']:add('withdraw_'+flag,q,no,[dict(mock,**{flag:False})])
    add('wrong_decimal',dict(q,tdp_per_socket_W=200.0),no,[mock])
    add('same_decimal',dict(q,tdp_per_socket_W=2000.0),dict(accepted=True,value_W=80),[mock])
    db=[mock,dict(mock,policy='speed',record_id='mock-2',power_W=110)]
    record(rows,'policies',q,[80,110],lambda d:[r['value_W']for r in api.query(d,db)])
    add('speed_only',dict(q,policy='speed'),dict(accepted=True,value_W=110),db)
    add('withdraw_all',q,no,[])
    add('production',q,no)
    invalid=dict(no,status='非法输入',subtotal_kW=None,nodes=None)
    for j,s in enumerate(('0_1','',None,'   ','1,0','０１','1e-500','1e400','NaN','1W',False,[1])):
        add('bad_nodes_'+str(j),dict(base,nodes=s),invalid)
    add('omitted_nodes',base,dict(accepted=True,nodes=1,value_W=20.85))
    add('valid_decimal_nodes',dict(base,nodes='1.0'),dict(accepted=True,nodes=1,value_W=20.85))
    add('dormant',dict(base,nodes=0),dict(no,nodes=0,subtotal_kW=0))
    add('unknown_K',dict(base,host_id='unknown',mode='K',reference_window='NA'),no)
    add('zero_tdp',dict(base,tdp_per_socket_W=0),invalid)
    add('conflict_fleet',dict(base,nodes=1,fleet_nodes=0),invalid)
    add('conflict_gpu',dict(plan['P04'],gpu_active=5),invalid)
    add('conflict_state',dict(plan['P04'],rate_after_req_s=1),invalid)
    add('conflict_rate',dict(plan['P09'],rate_after_req_s=4),invalid)
    add('bad_rate',dict(plan['P09'],rate_after_req_s='0_8'),invalid)
    record(rows,'json_cli',base,dict(accepted=True,value_W=20.85),lambda d:json.loads(subprocess.check_output([sys.executable,'-B','-X','utf8','lookup.py','--json',json.dumps(d)],cwd=R))[0])
    batch=json.loads(subprocess.check_output([sys.executable,'-B','-X','utf8','lookup.py','--input','examples/planning_cases.csv'],cwd=R))
    saved=api.read('results/planning_answers.csv')
    assert len(saved)==len(batch)==18
    for a,b in zip(saved,batch,strict=True):
        assert a=={k:str(x)if x is not None else ''for k,x in b.items()} and a['next_field']
    finish('lookup_results.csv',rows)
if __name__=='__main__':main()
