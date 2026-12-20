from common5 import *
import fitz
D=R/'../step3/evidence'
def main():
 src=read('../step3/parameters/non_gpu.csv');whole={r['reference_id']:r for r in read('../step3/parameters/whole.csv')}
 old={k:v for k,v in groups(read('scope/groups.csv'),'step3_refs').items()}
 assert len(src)==len(whole)==67
 def verify(f,i,*words):
  doc=fitz.open(D/f,filetype='pdf');s=' '.join(doc[i-1].get_text().split())
  assert all(w in s for w in words),(f,words)
  return f+'#'+str(i),sha(D/f)
 a=verify('raw/N01',9,'385.6 52.3 74.4 55.8 53.3 52.2 53.0','359.73 52.80 75.06 55.00 55.00 57.00 53.00')
 z=json.loads((R/'inputs/web_search.json').read_bytes())['dgx']['indexed_check'];assert z['IPMI'] and z['samples']==1
 pages={
 'N01':a,'N02':a,'N03':verify('../.runtime/hwrev/N03.pdf',12,'314.693','50.255','46.967'),
 'N04':verify('raw/N04',86,'648 ± 20','287 ± 16','85% quantile'),
 'Z05':('SAGE indexed original §3.4 p9; recorded numbers only',sha('inputs/web_search.json')),
 'F03':verify('field/raw/OLCF.pdf',9,'≈ 90 W','620 W','≈ 35 W','accel[0-3]_power'),
 'F04':verify('field/raw/Sandia.pdf',39,'auxiliary power connector','30.72W'),
 'F14':verify('field/raw/LLNL.pdf',6,'Sierra 1,580 500 1,721','1,200 162')}
 verify('field/raw/Sandia.pdf',38,'250W while idle')
 raw={'N01':(385.6,sum([55.8,53.3,52.2,53]),52.3),'N02':(359.73,55+55+57+53,52.8),'N03':(314.693,50.255,46.967),'N04':(648,287,None),'Z05':(z['N_W'],z['G_W'],None),'F03':(620,4*90,35),'F04':(250,30.72,None),'F14':(500,162,None)}
 kind=['table_no_mask','table_no_mask','table_no_mask','incompatible_quantile','snapshot_only','nominal_approx','auxiliary_connector_only','shared_equivalent']
 hints=['Cray 节点侧，四卡分别求和，未披露有效时长','同研究第二节点，具名参考，非独立来源','墙端与四卡及原报 CPU，无联合掩码','85%分位后跨运行，另一个 SMI 口径 279 W 也不得再扣','IPMI 单快照，总卡只扣一次','四个物理模块各约90 W，8 GCD不得重复','30.72 W 只量 A100 辅助电源，缺插槽，250 W 见 p38','区域与分配口径，同表等效台']
 tools={r['reference_id']:r for r in read('../step3/evidence/cn3/huawei.csv')}
 results=[];base=[];hosts=[];sources=[];wins=[];chans=[];deploy=[]
 out('parameters/rack.csv',[t for t in tools.values()if t['reference_id']in ('HW15','HW16')])
 for x in src:
  k=x['reference_id'];v=whole[k];d={m:v[m]for m in 'reference_id model family scope unit state accelerator cards board cpu cpu_count dram_GB psu cooling policy N_b_W statistic estimate reference_type N_port lower_exclusive_W value_kind limitations url locator'.split()}
  rows=[r for (keys,),vv in old.items()for r in vv if k in keys.split()];assert rows
  d.update(group_ids=' '.join(r['group_id']for r in rows),class_id='tool' if k.startswith('HW')else 'shared' if v['unit']!='node' else 'integrated' if v['scope']=='integrated'else 'ordinary_or_unknown' if v['cards']in('0','')else 'accelerated',G_b_W=x['G_b_W'],C_b_W=x['C_b_W'],DRAM_W=x['DRAM_W'],B_reference_W=x['B_summary_W'],R_reference_W=x['R_summary_W'],scenario_B_W=x['model_only_B_W'],qualified_B=x['can_derive_B'],qualified_R=x['can_derive_B'] if x['R_b_W']else False,reason=x['limitations']or x['B_gap'],source_id='L5-'+k,upstream_source=x['source_id'])
  tool=tools.get(k,{})
  d.update(storage=tool.get('drive_label','')if tool.get('num_drive_per_node')or tool.get('ssd')else '',nic=tool.get('nic',''),chassis=tool.get('model','')if tool else '',dimm_count=tool.get('dimms',rows[0]['dimm_count']),source_locator='step3/parameters/non_gpu.csv#'+k,reference_kind='component_scenario'if x['model_only_B_W']else 'N_only'if v['N_b_W']else'gap_or_bound')
  if k in raw:
   n,g,c=raw[k];i=list(raw).index(k);b=round(n-g,6);r=round(b-c,6)if c!=None else None
   assert abs(g-float(x['G_b_W']))<1e-7 and n==float(x['N_b_W'])and c==num(x['C_b_W'])and b==num(x['B_summary_W'])and num(x['R_summary_W'])==r
   results.append(dict(reference_id=k,N_W=n,G_W=g,C_W=c,B_arithmetic_W=b,R_arithmetic_W=r,after_DRAM_W=round(r-float(x['DRAM_W']),6)if r and x['DRAM_W']else'',page=pages[k][0],hash=pages[k][1],original=x['url'],grade=kind[i],reason=hints[i],admits_node=False))
   d['reference_kind']=kind[i];d['reason']=hints[i]+'。'+d['reason']
  base.append(d);sid=d['source_id']
  sources.append(dict(source_id=sid,study_id=x['source_id'],family_id=v['family'],title=v['model'],url=v['url'],accessed='2026-12-20',locator=v['locator'],version='Step3 ref '+k,license='原站许可；仅提供核算值',data_level=d['reference_kind'],original_unit='W',input_sha256=pages.get(k,('',sha('../step3/parameters/non_gpu.csv')))[1],parent_ids=k,notes=d['reason']))
  if k not in raw:continue
  h='L5H-'+k;did='L5D-'+k
  hosts.append(dict(host_id=h,host_proof='nominal reference; not unique serial',family_id=v['family'],count_unit=v['unit'],platform=v['model'],gpu_sku=v['accelerator'],gpu_form=v['board'],installed_gpus=v['cards'],cpu_sku=v['cpu'],installed_sockets=v['cpu_count'],memory_GB=v['dram_GB'],psu=v['psu'],cpu_policy=v['policy'],cooling=v['cooling'],topology_source=v['locator']))
  deploy.append(dict(deployment_id=did,host_id=h,service_mode='reported_idle',evidence=v['locator']))
  chans.append(dict(channel_id=sid+'M',host_id=h,source_id=sid,quantity='published columns',native_unit='W',meter_kind=' / '.join(x[f]for f in ['N_port','G_port','CPU_port']),meter_boundary=v['scope'],verified=False,gap=d['reason']))
  wins.append(dict(window_id=sid,source_id=sid,family_id=v['family'],host_id=h,deployment_id=did,run_id=k,block_id=v['family'],state='reported_idle',channel_ids=sid+'M',evidence_grade=kind[i],eligible_B=False,eligible_R=False,exclusion=d['reason'],raw_locator=v['locator'],statistic=v['statistic'],boundary=v['N_port'],installed_gpus=v['cards'],N_W=n,G_W=g,C_W=c,B_arithmetic_W=b,R_arithmetic_W=r,DRAM_W=x['DRAM_W']))
 out('audit/idle_recheck.csv',results);out('parameters/base.csv',base)
 for (k,),g in groups(base,'class_id').items():out('parameters/base_'+k+'.csv',g)
 for k,arr in zip(['sources','hosts','deployments','channels','windows'],[sources,hosts,deploy,chans,wins]):out('evidence/base_'+k+'.csv',arr,header(k))
 for k in ('B','R'):
  if any(yes(i['qualified_'+k])for i in base):raise ValueError('Upstream authorizations changed; re-review source-specific grants')
 # Leave out reference and entire source. Strict L1, L2, L3 never impute unknowns.
 levels=[['accelerator','board','cards'],['cpu','cpu_count','dimm_count','dram_GB','storage','nic'],['model','chassis','psu','cooling','policy']]
 test=[];coverage=[];fields=[]
 for l in range(1,4):
  names=sum(levels[:l],[])
  for v in base:
   missing=[c for c in names if any(s in v.get(c,'')for s in ['未知','未说明','不明','待核','未核','选项']) or v.get(c,'').strip().lower()in ('','-','unknown','0','未知','未披露','不详','未说明','未核实')]
   if not re.search('PCIe|HGX|SXM|OAM|双GCD',v['board'])and 'board'not in missing:missing.append('board')
   match=[o for o in base if o['family']!=v['family'] and o['state']==v['state']and o['scope']==v['scope']and o['N_port']==v['N_port']and all(o.get(c)==v[c]for c in names)]if not missing else[]
   for q in 'BR':
    field=q+'_reference_W'
    refs=[o['reference_id']for o in match if o[field]];formal=[o for o in match if yes(o['qualified_'+q])]
    test.append(dict(depth=l,ref=v['reference_id'],class_id=v['class_id'],target=q,fields=' '.join(names),missing=' '.join(missing),complete=not missing,external_same_config=len(match),references=' '.join(refs),formal=len(formal),score_W=None,reason='缺字段'if missing else'无跨族同口径合格锚点'))
 for key,v in groups(test,'depth','target').items():
  coverage.append(dict(depth=key[0],target=key[1],n=len(v),complete=sum(t['complete']for t in v),external_match=sum(bool(t['external_same_config'])for t in v),transfer=sum(bool(t['formal'])for t in v),MAE_W=None))
 out('validation/inventory.csv',test);out('validation/inventory_summary.csv',coverage)
 out('validation/idle_contrast.csv',[dict(route=q,from_id=a,to_id=b,same_study=True,e1_W=raw[a][0]-raw[a][1]-(raw[a][2] if q=='R'else 0),e2_W=raw[b][0]-raw[b][1]-(raw[b][2]if q=='R'else 0),signed_error_W=round((raw[a][0]-raw[a][1])-(raw[b][0]-raw[b][1])-(raw[a][2]-raw[b][2]if q=='R'else 0),6),grade='X two table rows only',baseline='other named node')for a,b in [('N01','N02'),('N02','N01')]for q in 'BR'])
 print('inventory',coverage[:3])
if __name__=='__main__':main()
