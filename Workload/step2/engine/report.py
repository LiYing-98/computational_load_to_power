"""Build the Chinese audit report for the specified delivery, after validation."""
import sys
sys.dont_write_bytecode=True
from pathlib import Path
import csv,json
R=Path(__file__).resolve().parents[1]
def obj(p):
    return json.loads(p.read_text('utf-8-sig'))
def rows(p):
    with p.open(encoding='utf-8-sig',newline='') as f:
        yield from csv.DictReader(f)

def main():
    state=obj(R/'audit/run_status.json')
    assert state['status']=='passed'
    names=['A_baseline_2025','B_leap_2040']
    paths=[R/'results'/k for k in names]
    a,b=[obj(p/'summary.json') for p in paths]
    ta,tb=a['training'],b['training']
    ia,ib=a['inference']['G01'],b['inference']['G01']
    physical=[obj(R/'audit'/k/'physical_summary.json') for k in names]
    pairs=[('训练池容量（台时）','capacity_node_s',3600),('提交目标（台时）','target_node_s',3600),
      ('提交作业（项）','retained',1),('提交（台秒）','submitted_node_s',1),('提交（台时）','submitted_node_s',3600),
      ('实际提交偏差（台时）','target_deviation_node_s',3600),('接纳（项）','accepted_jobs',1),('接纳（台时）','accepted_node_s',3600),
      ('拒绝（项）','rejected_jobs',1),('期初剩余（台时）','start_left_node_s',3600),('年内执行（台时）','executed_node_s',3600),
      ('实际参与（卡时）','executed_gpu_s',3600),('期末剩余（台时）','end_left_node_s',3600),
      ('目标比例','target_fraction',0),('实际提交率','submitted_fraction',0),('接纳台时占容量','accepted_fraction',0),
      ('实际占用率','executed_fraction',0),('发生等待（项）','positive_wait_count',1),('等待超过 24 小时（项）','over_24h_count',1),
      ('平均等待（小时）','wait_mean_s',3600),('等待中位数（小时）','wait_median_s',3600),('等待 P95（小时）','wait_p95_s',3600),
      ('年末未启动（项）','unstarted_year_end',1),('年末在运（项）','closing_running_jobs',1),('与报告年相交（项）','active_job_count',1)]
    info=[('组年能力（实例小时）','capacity_instance_h',1),('抽周数','weeks',1),('首周裁切（小时）','cut_h',1),
      ('在线到达（实例小时）','online_arrivals_instance_h',1),('在线未服务（实例小时）','online_unserved_instance_h',1),
      ('在线平均需求比例','online_mean',0),('在线平均执行比例','online_exec_mean',0),('综合平均执行比例','exec_mean',0),
      ('在线峰值','online_peak',0),('综合峰值','exec_peak',0),('在线零需求（小时）','zero_demand_hours',1),
      ('在线正且低于 10%（小时）','low_demand_hours',1),('综合零执行（小时）','zero_exec_hours',1),
      ('综合正且低于 10%（小时）','low_exec_hours',1),('综合满载（小时）','full_hours',1),
      ('批量到达（实例小时）','batch_arrivals_instance_h',1),('批量完成（实例小时）','batch_executed_instance_h',1),
      ('窗末有积压（小时）','backlog_hours',1),('最大积压（实例小时）','max_queue_instance_h',1),
      ('按完成量加权等待（小时）','mean_wait_h',1),('最大等待（小时）','max_wait_h',1),
      ('批量超期（实例小时）','expired_instance_h',1),('年末结转（实例小时）','year_end_pending_instance_h',1)]
    def display(value,u):
        if u==0:return f'{value:.6%}'
        if u==1 and isinstance(value,int):return f'{value:,}'
        return f'{value/u:,.6f}'.rstrip('0').rstrip('.')
    def tab(spec,x,y):
        return '\n'.join(['|指标|A|B|','|---|---:|---:|']+['|'+label+'|'+display(x[k],u)+'|'+display(y[k],u)+'|' for label,k,u in spec])
    def evidence(p):
        return '\n'.join('|{suite}|{passed}|{failed}|[逐项](../audit/{evidence})|'.format(**row) for row in rows(p))
    txt=(R/'docs/report_source.md').read_text('utf8')
    repl={'TRAIN':tab(pairs,ta,tb),'INFER':tab(info,ia,ib),'ROWS':tab([(k,k,1) for k in sorted(physical[0]['rows'])],*[p['rows'] for p in physical]),
       'EVIDENCE':evidence(R/'audit/validation_summary.csv'),'TOTAL':state['passed'],'FILES':state['verified_files'],'FINISHED':state['end']}
    assert all(x['physical_ok'] for x in physical)
    for k,v in repl.items():txt=txt.replace('@@'+k+'@@',str(v))
    assert '@@' not in txt
    dest=R/'reports/final_research_report.md'
    dest.parent.mkdir(exist_ok=True)
    dest.write_text(txt,encoding='utf8',newline='\n')
    print(dest)
if __name__=='__main__':main()
