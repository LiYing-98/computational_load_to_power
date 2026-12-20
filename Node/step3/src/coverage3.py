from common3 import *
from b_evidence import by_reference,yes
from accounting import strict,STRICT_FACTS
def unique(a,k):return sorted(set(x[k]for x in a if x.get(k) and x[k]not in('未说明','unknown')))
def names(a,k='reference_id'):return ' '.join(unique(a,k))
def dim(a,k):return ' + '.join(unique(a,k))or'未明'
def build():
 a=read('parameters/whole.csv')
 t=read('scope/targets_v1.csv');seeds=read('scope/scope_v1.csv');sid={x['seed_id']:x for x in seeds}
 ev=read('evidence/seed_review.csv');b=read('parameters/non_gpu.csv')
 est=read('parameters/estimates.csv');steps=[];sums=[]
 joined=by_reference(a,b)
 validated={x['reference_id']:x for x in joined if x['can_derive_B']}
 def get(v,nums):
  return [r for r in v if r['reference_id']in nums]
 def make(tg,rd):
  s=tg['seed_id'];h=sid[s];kind=tg['target']
  base=[x for x in a if x['seed_id']==s and int(x['round'])<=rd]
  rs=[x for x in base if x['state']==tg['state']and x['value_kind']!='missing'and s!='CN04'and tg['boundary']in ('as_reported',x['N_port'])]
  elig=[x for x in rs if yes(x['can_use_Nb'])]
  arith=get([x for x in b if x['B_summary_W']],unique(rs,'reference_id'))if kind=='B_b'else[]
  formal=[]; alternatives=[]
  if kind=='B_b':
   # Retain only T4 hypotheses in this channel, even if erroneously labelled A.
   eligible_ids={x['reference_id']:x for x in rs}
   alternatives=[dict(x,grade='C' if x['value_kind']=='point'else'D') for x in est
       if x['seed_id']==s and x['target']=='B_b' and x.get('B_method')=='T4'
       and x['reference_id'] in eligible_ids and x.get('state')==tg['state']
       and x.get('boundary')==eligible_ids[x['reference_id']]['N_port']
       and x.get('unit')=='W/node' and x['value_kind'] in ('point','bound','interval')
       and (x['value_kind']!='point' or yes(eligible_ids[x['reference_id']]['can_use_Nb'])) and rd>=2]
   seen=set()
   for key in sorted(eligible_ids):
    if key not in validated or not yes(eligible_ids[key]['can_use_Nb']):continue
    proof=validated[key]
    repeat=tuple(str(proof.get(f,'')) for f in ('family','physical_config','state','N_port','statistic','window','B_b_W'))
    if repeat in seen:continue
    seen.add(repeat)
    formal.append(dict(proof,grade='A',reference_type='同步推导',evidence_type=proof['B_method']+' 同机同窗差额'))
   elig=rs=formal or alternatives
  if kind=='N0':rs=elig=[x for x in base if yes(x['can_use_N0']) and not yes(x['estimate']) and x['N_port']==tg['boundary'] and strict(dict(x,**{f:yes(x.get(f))for f in STRICT_FACTS}))]
  vals=[x for x in rs if x['value_kind']=='point'and x in elig];ran=[x for x in rs if x['value_kind']=='interval'];lim=[x for x in rs if x['value_kind']=='bound']
  best=vals or ran or lim
  vk='point'if vals else'interval'if ran else'bound'if lim else'missing'
  grade=min([x['grade']for x in vals]or['D'])
  why=dict(B_b='同机同态全卡与整机有效窗缺证',N0='逐卡S0、后台、策略与交流全路缺证',S1='服务就绪零请求且同状态全路输入缺证',N_b='未核到同配置原报整机点值')[kind]
  if s=='CN04':why='仅有计算柜情景，未闭合全超节点'
  if arith:why+='，另有T3'
  if vk=='bound':why='仅条件约束，缺中心'
  if vk=='point':why='仅供体假设，未验证'if grade=='C'else'仅可用于列明配置、状态和测点'
  if formal:why='正式同步差额，限逐项匹配的参考状态和测点'
  elif kind=='B_b' and vk=='missing':
   rejected=[i['B_gap']for i in joined if i['reference_id'] in eligible_ids and i['B_method'] in ('T1','T2') and i['B_gap']]
   if rejected:why=' / '.join(sorted(set(rejected)))
  sel=get(base,unique(best,'reference_id'))or base
  tech=h['accelerator_hint']
  cl='国产'if h['domestic_accelerator']=='国产方向'else'AMD'if re.search('AMD|MI[23]',tech)else'Intel'if 'Gaudi'in tech else'NVIDIA'if re.search('NVIDIA|Grace Blackwell|L4|[HABLV][1234689][0-9]|Tesla|T4|GB[23]',tech)or s in ('CN12','GL36')else'未定或多型'
  return dict(**tg,round=rd,region=s[:2],accelerator_class=cl,priority=h['priority'],cards=dim(sel,'cards'),board=dim(sel,'board'),cooling=dim(sel,'cooling'),reported_port=dim(sel,'N_port'),level='L3 机型方向',search_status='已检索'if rd else'历史映射',grade=grade,value_kind=vk,point=bool(vals),original_point=any(x.get('reference_type')in('证书','试验')for x in vals),same_condition=grade=='A',reliable_B=bool(formal),formal_B_W=formal[0]['B_b_W']if len(formal)==1 else '',formal_ids=names(formal),formal_methods=names(formal,'B_method'),can_connect_gpu=any(i['can_connect_gpu']for i in formal),connectable_ids=names([i for i in formal if i['can_connect_gpu']]),conditional_ids=names(alternatives,'parameter_id'),AB_point=grade in ('A','B'),ABC_point=grade in ('A','B','C'),only_interval=vk=='interval',only_bound=vk=='bound',missing=vk=='missing',reference_ids=names(best),parameter_ids=names(best,'parameter_id'),T3_explain=names(arith),evidence_type=dim(best,'evidence_type'),note=why,next_field={'N0':'同态全卡无上下文及全路电表记录','S1':'服务进程就绪和请求日志与AC对时','B_b':'整机、全卡共同有效采样窗与计量域','N_b':h['search_hint']}[kind])
 def stats(v,tag,cat='all',val='all'):
  assert len(set(x['target_id']for x in v))==len(v)
  for (q,),z in groups(v,'target').items():
   d=dict(pool=tag,split=cat,category=val,target=q,n=len(z),searched=sum(x['search_status']=='已检索'for x in z))
   for col in 'original_point same_condition reliable_B AB_point ABC_point only_interval only_bound missing'.split():
    d[col]=sum(x[col]for x in z)
    d[col+'_pct']=round(d[col]*100/len(z),3)
   assert d['ABC_point']+d['only_interval']+d['only_bound']+d['missing']==len(z)
   d.update(T3_explain=sum(bool(x['T3_explain'])for x in z),search_pct=100*d['searched']/len(z))
   sums.append(d)
 for rd in range(4):
  rows=[make(x,rd)for x in t]
  stats(rows,'round'+str(rd))
  for x in rows:
   if x['value_kind']!='missing':steps.append(dict(round=rd,target_id=x['target_id'],value_kind=x['value_kind'],refs=x['reference_ids'],grade=x['grade']))
 server=[x for x in rows if x['scope']=='server']
 stats(server,'servers')
 for f in ('region','scope','priority','accelerator_class','cards','board','cooling','reported_port','level'):
  for (v,),items in groups(rows,f).items():stats(items,'frozen',f,v)
 out('parameters/coverage.csv',rows);out('parameters/coverage_summary.csv',sums)
 out('parameters/gaps.csv',[x for x in rows if x['grade']in ('C','D')]);out('scope/rounds.csv',steps)
 out('scope/seed_results.csv',[dict(**r,original_scope=r['scope_hint'],classification='保留检索方向，按目标口径判定；CN04计算柜不得覆盖整超节点'if r['seed_id']=='CN04'else'保留原分层，未核实装不变更',evidence_refs=names([x for x in a if x['seed_id']==r['seed_id']]),Nb_kind=next(x['value_kind'] for x in rows if x['seed_id']==r['seed_id']and x['target']=='N_b'))for r in ev])
 out('parameters/planning.csv',[dict(**x,default_method='M0厂商情景'if x['reference_type']=='厂商工具'else'M0原条件'if yes(x['can_use_Nb'])else'只用边界'if x['value_kind']in ('bound','interval')else'不返回',usage='用原端口与原配置，运行增量需补全卡和CPU。多分支互斥')for x in a])
 # Separate physical extension denominator from observation counts. F07 repeats Perlmutter. F13 uses F09.
 fresh=[x for x in a if x['round']!='0']
 ext=[x for x in fresh if not x['seed_id'] and x['physical_config']not in unique([j for j in a if j['round']=='0'],'physical_config')]
 extra=[]
 for (cfg,),v in groups(ext,'physical_config').items():
  z=[x for x in v if x['value_kind']=='point'and yes(x['can_use_Nb'])]
  extra.append(dict(config=cfg,refs=names(v),scope=v[0]['scope'],family=names(v,'family'),Nb_point=bool(z),type=dim(v,'reference_type'),bound_only=not z and any(x['value_kind']=='bound'for x in v),N0=any(yes(x['can_use_N0']) and not yes(x['estimate']) and strict(x) for x in v),B_reliable=any(x['reference_id']in validated for x in v),B_T3=any(x['B_method']=='T3' for x in v),model_only=any(x['state']=='static_model'for x in v),B_C=any(x['reference_id']in unique(v,'reference_id')and x['target']=='B_b'and x['grade']=='C'for x in est)))
 out('scope/extension_counts.csv',extra)
 inc=[];families=set();clusters=set()
 for rd in (0,1,2,3):
  v=[x for x in a if x['round']==str(rd)]
  p=[x for x in v if x['reference_type']=='试验'and x['value_kind']=='point']
  f=set(unique(p,'family'));c=set(unique(p,'independence_cluster'))
  inc.append(dict(round=rd,trial_points=len(p),point_experiment_families_new=len(f-families),new_families=' '.join(sorted(f-families)),conservative_clusters_new=len(c-clusters),clusters_new=' '.join(sorted(c-clusters)),vendor_rows=sum(x['reference_type']=='厂商工具'for x in v),cert_rows=sum(x['reference_type']=='证书'for x in v),other_derived=sum(x['reference_type']=='估算'for x in v),note='按证据渠道归轮，非下载时钟。原报试验含约数和特殊统计，非独立验证真值'))
  families|=f;clusters|=c
 out('scope/increments.csv',inc)
 out('audit/shared.csv',[x for x in rows if x['scope']!='server'])
 print([(x['pool'],x['target'],x['n'],x['ABC_point'],x['only_bound'])for x in sums if x['pool']in ('round3','servers')]);print(len(extra),Counter((x['scope'],x['type'],x['Nb_point'])for x in extra))
if __name__=='__main__':build()
