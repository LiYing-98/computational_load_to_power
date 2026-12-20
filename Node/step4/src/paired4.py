"""Independent unit is the pair for changes and the endpoint for levels."""
from collections import defaultdict
import math,statistics as st
def joint_summary(rows):
 if not rows:raise ValueError('空的评价集')
 spec={(r['mode'],r['model_id']) for r in rows}
 if len(spec)!=1:raise ValueError('混合工况或模型')
 mode,method=spec.pop()
 blocks=defaultdict(list);seen=set();delta=[]
 for r in rows:
  w=r['window_id']
  if not w or w in seen:raise ValueError('重复或缺失端点 '+w)
  seen.add(w);blocks[r['pair']].append(r)
  if not math.isfinite(float(r['C2_abs_err_W']))or float(r['C2_abs_err_W'])<0:raise ValueError('无效窗口误差 '+w)
 for key,pp in blocks.items():
  if len(pp)!=2 or set(key.split('__'))!={r['window_id'] for r in pp}:raise ValueError('缺端或配对键冲突 '+key)
  if not pp[0]['scan']or pp[0]['scan']!=pp[1]['scan']:raise ValueError('扫描组冲突 '+key)
  for k in ('dC22_truth_W','dC22_pred_W','dC22_abs_err_W'):
   v=[float(r[k])for r in pp]
   if not all(map(math.isfinite,v))or not math.isclose(*v,abs_tol=1e-9,rel_tol=0):raise ValueError(k+' 两端冲突 '+key)
  for r in pp:
   d=float(r['dC22_abs_err_W'])
   if d<0 or not math.isclose(d,abs(float(r['dC22_truth_W'])-float(r['dC22_pred_W'])),abs_tol=2e-9,rel_tol=0):raise ValueError('误差与两端差值不一致 '+key)
  delta.append(float(pp[0]['dC22_abs_err_W']))
 delta.sort();pos=.9*(len(delta)-1);i=int(pos)
 q=delta[i]+(pos-i)*(delta[math.ceil(pos)]-delta[i])
 return dict(mode=mode,method=method,windows=len(rows),pairs=len(delta),hosts=1,C2_MAE_W=st.mean(float(x['C2_abs_err_W'])for x in rows),dC22_MAE_W=st.mean(delta),dC22_P90_W=q)
def model_rows(metrics):
 by=defaultdict(dict)
 for row in metrics:
  k=row['mode'];m=row['method']
  if m in by[k]:raise ValueError('重复汇总 '+k+m)
  by[k][m]=row
 for k,g in by.items():
  r={x:g['M0'][x]for x in ('mode','windows','pairs','hosts')}
  if any(g['M3'][x]!=r[x]for x in r):raise ValueError('两模型支持不一致')
  for field in ('C2_MAE_W','dC22_MAE_W','dC22_P90_W'):
   for m in ('M0','M3'):r[m+'_'+field]=g[m][field]
   r['M0_minus_M3_'+field]=float(g['M0'][field])-float(g['M3'][field])
  yield dict(r,scope='K 同会话留出，双顶层代理；M0减M3为正表示M3误差更低')
