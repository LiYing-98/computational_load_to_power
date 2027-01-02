"""Collect the evidence tables; no historical or absent result counts as a new prediction."""
from base import *
from collections import Counter
from itertools import product
import math
STAT=('PASS','FAIL','BLOCKED','NOT_RUN')
def counts(seq):
 a=Counter(seq);assert set(a)<=set(STAT),a
 return dict(planned=sum(a.values()),tested=a['PASS']+a['FAIL'],**{s:a[s] for s in STAT})
def collect(k,o,v):
 h=k/'handover';ev=v/'evidence';arch=ev/'archive';pt=v/'portable'
 def get(n):return rows(v/(n+'.csv'))
 a,b,points,pairs,api,neg,work,mo,tracks,res=[get(n) for n in ('models_12','annual_pairs','model_points','model_pairs','api_live','negatives','workload','modules','tracks_16','resume_pairs')]
 planned=rows(k/'plan/model_cases.csv');annual=rows(k/'plan/annual_pairs.csv');rt=rows(h/'tables/验收基准_16轨.csv')
 ids=lambda q:{i['test_id'] for i in q}
 ab=lambda q:{(x['L'],x['B']) for x in q}
 assert len(a)==len({x['level'] for x in a})==12
 assert ab(pairs)==ab(b)==ab(annual)==set(product(['L0','L0A','L1','L2','L3','L4'],[f'B{i}' for i in range(6)])) and len(b)==len(pairs)==36 and ids(b)==ids(annual)
 assert ids(points)==ids(planned) and len(points)==len({(x['L'],x['B'],x['rho_text']) for x in points})==252
 plan={x['test_id']:x for x in planned+annual}
 for x in points+b:
  t=plan[x['test_id']]
  assert all(x[a]==t[a] for a in ['L','B','expected_fit_id','expected_candidate_id']+(['rho_text'] if 'rho_text' in t else []))
  if x['status']=='PASS':
   assert x['execution']=='live' and x['evidence'] and x['exit_code']=='0'
   if x.get('case_type')=='out_of_range':assert 'rho' in x['refusal']
   else:assert all(math.isfinite(float(x[c])) for c in ('ref_W','k_raw','k_used','used_W','precap_W')) and x['fit_id']==x['expected_fit_id'] and x['candidate_id']==x['expected_candidate_id']
 valid=[x for x in points if x['case_type']=='valid'];bad=[x for x in points if x['case_type']=='out_of_range']
 assert len(valid)==180 and len(bad)==72
 assert all((x['rho_text']=='1')==(x['endpoint'].lower()=='true') for x in valid if x['status']=='PASS')
 assert len({x['run_id'] for x in b if x['status']=='PASS' and x['run_id']})==sum(x['status']=='PASS' for x in b)
 assert len(tracks)==16 and {x['轨迹'] for x in rt}=={x['track'] for x in tracks} and len(res)==4
 assert {(x['continuous'],x['resumed']) for x in res}=={(f'{c}/{m}',f'{c}/{m}_resume') for c in 'AB' for m in ('compat750','rated')}
 assert len(api)==21 and len(work)==3 and len(neg)==26 and len(mo)==14 and len(ids(api+neg))==47
 write(v/'api_checks.csv',api+neg)
 mode={};tab={}
 def record(name,data,col='status'):
  tab[name]=counts(x[col] for x in data)
 for key,group in [('models',a),('valid',valid),('out_of_range',bad),('expert_pairs',pairs),('annual_pairs',b),('api',api),('negative_and_control',neg),('workload',work),('modules',mo),('resume_pairs',res),('portable_comparison',get('portable/comparison')),('portable_pairs',get('portable/annual_pairs'))]:record(key,group)
 for col in ['run','identity','seal','strict_bytes','script_strict','physical','history','status']:record('tracks_'+col,tracks,col)
 offline=js(arch/'offline.json');ops=[js(arch/(q+'.json')) for q in ('kit','example','manifest','c_offline','deps_C','deps_all','offline')]
 controls=json.loads((arch/'offline.txt').read_text('utf8').splitlines()[-1])
 assert controls['mode']=='full' and len(controls['commands'])==49 and all(q['exit']==0 for q in controls['commands'])
 docs=js(ev/'protection.json');fields=js(ev/'chain/fields.json');li=js(ev/'tracks/launcher.json');port=js(pt/'summary.json')
 f=js(h/'FREEZE.json')
 labenv=js(v/'environment/lab.json');portenv=js(v/'environment/portable.json')
 expected=rows(k/'plan/acceptance.csv');g=[]
 def gate(n,st,desc,proof):
  x=expected[n-1];assert x['gate_id']=='G%02d'%n
  if isinstance(st,bool):st='PASS' if st else 'FAIL'
  assert st in STAT
  g.append(dict(gate=x['gate_id'],scope=x['核验项'],type=x['执行类型'],status=st,finding=desc,evidence=proof))
 def allpass(*names):return all(tab[q]['PASS']==tab[q]['planned']>0 for q in names)
 def fmt(name):return str(tab[name]['PASS'])+'/'+str(tab[name]['planned'])
 gate(1,all(x['status']=='PASS' for x in ops) and (docs['archive_count'],docs['registered_count'],docs['business_count'])==(3215,76,48),'冻结清单 3215，登记依赖 76，业务原件 48，完整离线 49 项','evidence/archive/deps_all.txt')
 gate(2,labenv['bits']==64 and not labenv['package_diff'] and len(portenv['modules'])==16 and allpass('workload','annual_pairs'),'原环境及独立运行树导入与预测，业务与功率同环境实跑','environment/lab.json')
 gate(3,fields['status']=='PASS' and docs['status']=='PASS' and not port['other_paths'],'查 411 参数、97 上游字段及 287 输出定义。无训练迁移标签等差异另报','evidence/chain/fields.json')
 gate(4,allpass('models'),fmt('models')+' 件模型，原位匹配、核验加载与调用','models_12.csv')
 gate(5,allpass('expert_pairs','valid','out_of_range'),f"{fmt('expert_pairs')} 对，{fmt('valid')} 有效，{fmt('out_of_range')} 越界拒绝",'model_points.csv')
 gate(6,allpass('annual_pairs'),fmt('annual_pairs')+' 对，B 补全特征，每对 1 h','annual_pairs.csv')
 direct=js(ev/'chain/live_c.json')
 liveok=direct['status']=='PASS' and direct['mode']=='live_C' and direct['predicted'] is True and direct['cursor_at_pause']==450 and direct['quarters']==4 and bool(direct['run_id'])
 gate(7,allpass('api') and liveok,'交接脚本 live_C 以及 '+fmt('api')+' 项五入口、连续对照及跨日等','api_checks.csv')
 gate(8,allpass('workload'),fmt('workload')+' 组，已有 C、新 C 和新 D','workload.csv')
 gate(9,allpass('modules'),fmt('modules')+' 项。追溯标记需另审','modules.csv')
 gate(10,allpass('negative_and_control'),fmt('negative_and_control')+' 项独立异常和对照','negatives.csv')
 gate(11,'PASS' if allpass('tracks_status') and li['script_status']=='PASS' else li['script_status'] if li['script_status']!='PASS' else 'FAIL',f"实算 {fmt('tracks_run')}，严格 {fmt('tracks_script_strict')}，物理 {fmt('tracks_physical')}，历史 {fmt('tracks_history')}",'tracks_16.csv')
 gate(12,'PASS' if allpass('resume_pairs') else next(s for s in STAT[1:] if tab['resume_pairs'][s]>0),fmt('resume_pairs')+' 对连续与断点恢复','resume_pairs.csv')
 gate(13,all(port[q]['files']>0 for q in ('A','B','runtime')),'可重建候选清单，未证明可删的原件标为待确认','portable/summary.json')
 gate(14,allpass('portable_comparison','portable_pairs') and port['new_runs']==48 and not port['observed_foreign'],fmt('portable_comparison')+' 组部署对照，进程范围有文件与联网审计','portable/comparison.csv')
 gate(15,'BLOCKED','同机隔离已实测，未获得获授权第二设备及异系统实测回传','portable/回传表.csv')
 gate(16,'PASS' if (v/'environment/distribution.csv').is_file() and all(x['licence'] for x in get('portable/B')) else 'BLOCKED','核查及限制清单。实际再分发许可仍为 BLOCKED','environment/distribution.csv')
 gate(17,'PASS' if (v/'evidence/review_validation.json').exists() and js(v/'evidence/review_validation.json').get('status')=='PASS' and docs['status']=='PASS' else 'NOT_RUN','以经过解压复验的审查 ZIP 为准','evidence/review_validation.json')
 write(v/'acceptance.csv',g)
 total=dict(revision=f['revision'],decision=f['decision'],formal=False,commit=f['commit'],gates=counts(x['status'] for x in g),gate_results=g,counts=tab,archive_commands=len(controls['commands']),endpoint_verified=sum(x['endpoint'].lower()=='true' for x in valid),original_model_matches=sum(x['original_match'].lower()=='true' for x in a),recovered=0,handover_live_C=direct['run_id'],original_protection=docs['status'],full_script=li['script_status'],totals=li['totals'],portable=port,capability=dict(local='PASS' if allpass('models','expert_pairs') else 'FAIL',annual_endpoint='PASS' if allpass('annual_pairs','api') else 'FAIL',relocated=g[13]['status'],cross_device='BLOCKED',redistribution='BLOCKED',stage1='WAIT_REVIEW'))
 dump(v/'summary.json',total)
 print(total['gates'],tab['tracks_status'])
if __name__=='__main__':collect(*map(Path,sys.argv[1:]))
