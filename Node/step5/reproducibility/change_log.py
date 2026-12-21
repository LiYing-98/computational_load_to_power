"""Describe migration using the immutable public baseline, never opening external inputs."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from common5 import *
old=R/'.runtime/revision5/baseline'
def create():
 oldrows={x['row_id']:x for x in read(old/'results/step6_interface.csv')}
 newrows={x['row_id']:x for x in read('results/step6_interface.csv')}
 assert oldrows.keys()==newrows.keys()
 result=[]
 def add(task,path,key,field,before,after,why,impact,cmd):
  result.append(dict(task=task,path=path,key=key,field=field,old=before,new=after,basis=why,impact=impact,reproduce='python -B -X utf8 '+cmd))
 for key,a in oldrows.items():
  b=newrows[key]
  if key=='model_F10' or (a['source_id']=='S02' and a['value_type']=='reference_link'):fields='family_id record_keys host_id deployment_id boundary model dependencies';task='A2';why='parameters/base.csv#F10 或实际双卡窗口';effect='回连物理身份或估算来源'
  elif a['source_id']=='O5P' and a['row_type']=='window':fields='formula intensity_ref intensity_formula';task='A2';why='表 VI 的 W 已经折算';effect='消除二次换算风险，估值不变'
  elif a['source_id']=='S02'and a['row_type']=='contrast':fields='signed_delta_W forward_cut_W reverse_delta_W reverse_cut_W cut_W';task='A1';why='a→b 原差 D，回降削减 D';effect='原始配对与端点不变，旧 cut_W 迁移'
  else:continue
  for f in fields.split():
   if a.get(f)!=b.get(f):add(task,'results/step6_interface.csv',key,f,a.get(f),b.get(f),why,effect,'src/bridge5.py')
 for file in ['evidence/bw_pairs.csv','parameters/bw_nonadjacent.csv','evidence/pairs.csv']:
  base={x['pair_id']:x for x in read(old/file)}
  for row in read(file):
   k=row['pair_id']
   if row.get('reverse_cutB_W'):
    for field in ('reverse_cutB_W','reverse_cutR_W','event_direction'):
     add('A1',file,k,field,base[k].get(field),row[field],'Blackwell 表 III 端点','原向 cut 保留','run.py --replay')
 for row in read('revision/orfeo/mask/comparison.csv'):
  if float(row['delta_valid_NGC_s']):
   for k in ('valid_NGC_s','N_NGC_W','G_NGC_W','C_NGC_W','B_NGC_W','R_NGC_W'):
    add('C2a','orfeo/windows.csv',row['window_id'],k,row['old_'+k],row['new_'+k],'撤下 Sum 主掩码约束','全部键及正午隔离另见 revision/orfeo/mask/comparison.csv','src/orfeo5.py')
 for line in [
 ('A1','results/scale.csv','10×2','绝对分量','N/B/R','N/G/C/B/R','同窗 N,G,C','增加40条等比例情景','src/bridge5.py'),
 ('B1','src/admission5.py','P/K','授权','部分入口漏审','同一证据、签批范围、完整映射','tests/approval.csv','同条件四入口一致','-m unittest discover -s tests -p test_admission5.py'),
 ('B1','validation/target_map.csv','5502','主机与标定','无补充绑定','有证据才补，缺失保留','scope/targets_v1.csv','原分母和正式覆盖不变','src/combine5.py'),
 ('B2','src/account5r.py','物理卡组','ratio','仅匹配标记','核实契约、时段、实卡、分母','tests/account/gpu.csv','杜绝漏卡或重复计量','-m unittest discover -s tests -p test_account5r.py'),
 ('B3','measurement_plan/analyze.py','停发、卸载、调档','动作','错误跨链连接','审核事件后赋标记','tests/account/actions.csv','证据不足时不出时延或过渡电量','-m unittest discover -s tests -p test_account5r.py'),
 ('C1','revision/blackwell/calibration.csv','2×5','标定点','首档为主','五档逐一留出','表 III','分部署收益只对 B 一致','src/papers5r.py'),
 ('C2a','revision/orfeo/mask/noon_support.csv','NG 早与 NGC 晚','跨正午共享时间键','21','0','先切分再插值','晚窗不再借用午前原始支撑','src/orfeo5.py'),
 ('C2b','revision/orfeo/routes/effects.csv','416 共同分钟','同窗均值 MAE','15.60925591','15.60925599','对照原表与重建表','先分割原始读数后为15.63264','src/route5r.py'),
 ('C3','revision/orfeo/rounding/differences.csv','5 个配置对照','ΔR 严格为正','仅相减假设 1','相减 1、Other 4','表 VI','两种取整假设并列','src/papers5r.py'),
 ('D','revision/tests/first_replay.json','全目录','稳定产物','258','309','逐文件 SHA-256','逐文件增量另见 file_changes.csv','run.py --replay')]:add(*line)
 out('revision/changes.csv',result)
 before=json.loads((R/'revision/tests/original/replay_current.json').read_bytes())
 after=json.loads((R/'revision/tests/first_fingerprints.json').read_bytes())
 diff=[dict(path=k,old_sha256=before.get(k),new_sha256=after.get(k),status='新增' if k not in before else '退出' if k not in after else '变化' if before[k]!=after[k] else '一致')for k in sorted(before.keys()|after.keys())]
 assert {r['path'] for r in diff if r['status']!='一致'}==set(json.loads((R/'revision/tests/first_replay.json').read_bytes())['diff'])
 out('revision/file_changes.csv',diff)
 print(len(result),Counter(x['status']for x in diff))
if __name__=='__main__':create()
