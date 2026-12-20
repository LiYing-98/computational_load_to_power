"""Regenerate protocol blanks and audit locked demand denominators. No hardware access."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from common4 import *
d=R/'measurement_plan'
file='scope/targets_v1.csv'
assert sha(file)==json.loads((R/'scope/lock.json').read_text(encoding='utf8'))['files'][file]
v=read(file)
assert len({r['target_id'] for r in v})==len(v)==728
server=[r for r in v if r['applicability']=='server']
assert len(server)==659
stats=[];detail=[]
def tag(x):return x['target_id'].split('_')[0]
def add(k,name,ids=None,targets=None,rows=server):
 a=[r for r in rows if (ids is None or tag(r)in ids.split())and(targets is None or r['target']in targets.split())]
 groups=sorted({tag(r)for r in a})
 stats.append(dict(rank=k,topic=name,demand_groups=len(groups),target_rows=len(a),new_measurements=0,groups=' '.join(groups)))
 detail.extend(dict(rank=k,topic=name,target_id=r['target_id'],applicability=r['applicability'])for r in a)
add('D','全部',rows=v)
add('D','服务器')
add('D','另列',rows=[r for r in v if r['applicability']=='separate'])
add('D','涉及就绪',targets='C1 dC01 dC12')
add('D','涉及运行',targets='C2 dC12 dC02 dC22')
add('1','首机单部署','D098')
add('1a','同卡型同CPU在线单服务规划线索','D097 D098 D102')
add('2','同平台多实例','D103')
add('3','同平台离线','D104')
add('4','同族历史边界回查','D090 D091 D092')
add('5','卡数部署对照','D067 D068')
add('6','国产四路与规划实装待核','D002 D101')
add('7','缺完整硬件的高价值规划','D095 D096 D100')
out(d/'affected.csv',stats);out(d/'target_links.csv',detail)
for k,extra in [('measurement_log','block_id service_id queue_counter_path offered_requests failed_requests rejected_requests canceled_requests input_tokens output_tokens event_clock_uncertainty_ms policy_changes alarm_code'),('hosts','session_id boot_id topology_path package_mapping_path firmware_version cstate_policy bios_hash driver_hash power_limit_W clock_sync_log calibration_ref'),('socket_readings','host_id session_id monotonic_ns wall_time_utc max_energy_range_uj resolution_uj counter_source counter_epoch socket_map_id read_latency_ms raw_file_hash'),('windows','planned_prompt_tokens planned_output_tokens planned_rate_req_s prompt_set_hash duration_plan_s cache_policy offered_requests rejected_requests errors timeout_count queue_start queue_end temp_start_C temp_end_C cooling_s event_log_path'),('pairs','before_id after_id elapsed_to_empty_s trend_W sensitivity_W')]:
 fields=list(dict.fromkeys(header(k)+extra.split()))
 dst=d/(k+'.csv')
 if not dst.exists():out(dst,[],fields)
 with dst.open(encoding='utf-8-sig')as h:assert next(csv.reader(h))==fields
schedule=[]
for i,order in enumerate(['234','342','423'],1):
 for j,k in enumerate(order,1):
  for t,step in enumerate(('0','1',k,'5','6'),1):
   schedule.append(dict(planned_round=i,block=f'R{i}B{j}',order=t,experiment='E'+step,level={'2':'low','3':'mid','4':'high'}.get(step,''),stable_s=300,relative_rate={'2':.2,'3':.5,'4':.8}.get(step,0)))
out(d/'schedule.csv',schedule)
print([(s['rank'],s['demand_groups'],s['target_rows'])for s in stats])
