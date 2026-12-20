"""Display basis is separate from original units and evidence eligibility."""
UNITS={'one_channel':'W/通道','per_chip':'W/颗','all_packages':'W/台','node_proxy':'W/台','node_report':'W/台'}
# Only explicit transformations used by these source readers. Never infer a node from a bare number.
def classify(w,h):
 scope=w.get('CPU_scope','');port=w.get('CPU_port','')
 n=str(h.get('sockets_installed',''))
 if w.get('raw_unit')=='W/颗':return 'per_chip'
 if scope=='单一package通道':return 'node_proxy' if n=='1' else 'one_channel'
 if scope in ('双封装合计','双封装原报','双封装') and n=='2':return 'all_packages'
 if scope in ('单颗','实装单路') and n=='1':return 'all_packages'
 if scope in ('两颗，非 RAPL','package 0+1，排除汇总')and n=='2':return 'node_report'
 if scope in ('package-0 与 1，未核实实装数','顶层0+1','两个顶层通道，core 未加') or (scope=='按来源，不推定独立全包' and port=='RAPL 编号域' and w.get('source_id') in ('ML','TP')):return 'node_proxy'
 if scope=='原表CPU，插槽完整性待核'or (scope=='按来源，不推定独立全包' and port in ('perf RAPL','CPU RAPL')):return 'node_report'
 return 'unknown'
def dimension(w):
 raw=w.get('raw_unit')
 if raw in ('W','W/颗'):return 'W'
 if raw=='J integrated'and w.get('covered_s')and w.get('cpu_proxy_W')!='':return 'W'
 if raw=='kWh_net'and w.get('cpu_proxy_W')and '净J/生成总时长'in w.get('stat',''):return 'W'
 if raw=='Wh/1000 generated tokens'and w.get('cpu_est_W')and w.get('completed_tok_s'):return 'W'
 return ''
def unit_for(w):
 if dimension(w)!='W' or (w.get('raw_unit')=='W/颗'and w.get('meter_scope_key')!='per_chip'):return ''
 return UNITS.get(w.get('meter_scope_key'),'')
def annotate(w,h):
 w['meter_scope_key']=classify(w,h)
 w['display_unit']=unit_for(w)
 if not w['display_unit']:w['reason']=w.get('reason','')+'；单位或计量范围待核，不按全机展示'
 return w
def pair_boundary(a,b):
 if not unit_for(a)or not unit_for(b):return '','未知范围或缺少功率换算依据'
 for k in ('host_id','meter_scope_key','CPU_port'):
  if not a.get(k)or a[k]!=b.get(k):return '','主机、计量范围或测点不兼容'
 if unit_for(a)!=unit_for(b):return '','展示分母不同'
 return unit_for(b),''
def normalize_pair(p,a,b):
 u,why=pair_boundary(a,b)
 p.update(unit=u,from_unit=unit_for(a),to_unit=unit_for(b),boundary_gap=why)
 if why:
  p['valid_controls']=False
  p['reason']=p.get('reason','')+'；'+why
  for t in ('01','12','02','22'):
   p['can_dC'+t]=False;p['dC'+t+'_W']=''
  for typ in ('other','proxy','estimated','reported','scenario'):p[typ+'_delta_W']=''
 return p
