"""R5. Keep full-population candidates separate from earlier-fold validation."""
from guard import P,O,B,sha,rows,table,save
import csv,math
def main():
 original=P/'registry/candidates.csv'
 assert sha(original)==sha(B/'registry/candidates.csv')
 raw=rows(original)
 # Re-index published single-model job scores, without estimating or fitting.
 prior=[r for r in rows(P/'results/job_scores.csv') if (r['scheme'],r['comparison'],r['period'],r['scale_s'],r['native_scored'])==('prior','single','q15','900','1')]
 assert all(r['branch']=='direct' for r in prior)
 valid={(a['business'],a['policy']):a for a in rows(O/'results/metrics.csv') if a['period']=='q15' and a['scheme']=='prior' and a['view']=='native'}
 role={'C0':'业务未报且组成可比时的默认粗估，原作业数权重为 21/46 与 25/46','C1':'已知业务默认常值','C2N':'仅同业务同规模显式敏感性分析','C3P300':'合并业务分段，仅显式对照','C3B300':'按业务分段'}
 fb={'C0':'组成或平台不适用时停用','C1':'未报业务且构成可比时用 C0','C2N':'未报规模用 C1，未报业务用 C0，明确越界未知','C3P300':'无可信锚点用 C0','C3B300':'无可信锚点用 C1，业务未报用 C0'}
 out=[];idx=[]
 for a in raw:
  m=a['model'];b=a['business'];z=a['nodes'];ref=a['params_id'];p=a['parameter']
  C=[r for r in prior if r['method']==m and (b=='pooled' or r['business']==b) and (not z or z==r['nodes'])]
  assert len(C)==len(set(r['run_id'] for r in C))
  assert int(a['jobs'])==len(set(a['used'].split('|'))) and a['use_stage']=='candidate'
  def avg(k):return math.fsum(float(r[k]) for r in C)/len(C) if C else None
  n=sum(int(r['windows']) for r in C)
  if m in ('C1','C3B300'):
   v=valid[b,m];assert int(v['jobs'])==len(C) and int(v['windows'])==n and abs(avg('MAE_W')-float(v['MAE_job_W']))<1e-9
  desc=role.get(m,'仅原切点敏感性存档，接口未开放')
  if m=='C3B300':desc+='，可信锚点可显式试算' if b=='LoRA' else '，扩散仅作反例对照'
  scope='本批在运四卡单业务，LoRA 总规模 2/4/8/16，SD 1/2/4/8/16。'
  if m.startswith('C3'):scope+='已知起点，左闭右开，不跨日重启。'
  if z:scope+='仅限明确 '+z+' 台。'
  if not C:scope+='本档先结束历史无直接验证。'
  out.append(dict(model=m,application=desc,platform=a['platform'],cpu_scope=a['cpu_scope'],business=b,value=a['value'],unit=a['unit'],support_jobs=a['jobs'],
   limits=scope+'物理机只计一次，不加空闲或重复非 GPU 项。',fallback=fb.get(m,'不开启该切点'),
   error_basis='prior 直接命中，合格完整刻钟，作业内有效秒加权后作业等权，W/节点，按整套参数计，不作单段误差',
   source='registry/candidates.csv',params_id=ref,parameter=p,nodes=z,split_s=a['split_s'],host_codes=a['hosts'],verified_jobs=len(C),
   verified_windows=n,MAE_job_W=avg('MAE_W'),MAPE_job_pct=avg('MAPE_pct'),bias_job_W=avg('bias_W'),identical_parameter=1,
   validation_source='4ff520d results/job_scores.csv',input_sha256=a['input_sha256']))
  for r in C:idx.append(dict(params_id=ref,parameter=p,run_id=r['run_id'],fold=r['fold'],used_params_id=r['params_id'],method=m,nodes=r['nodes'],business=r['business'],windows=r['windows'],MAE_W=r['MAE_W'],bias_W=r['bias_W'],MAPE_pct=r['MAPE_pct']))
 assert len(out)==len(set((z['params_id'],z['parameter']) for z in out))==30
 table(O/'registry/applicability.csv',out);table(O/'registry/validation_jobs.csv',idx)
 save(O/'audit/library.json',dict(rows=len(out),parameter_pairs=len(set(a['params_id'] for a in out)),source_sha256=sha(original),current_sha256=sha(B/'registry/candidates.csv'),job_scores_source_sha256=sha(P/'results/job_scores.csv'),source_version='4ff520dc2678f5a2dce241a8a04adb097919bd44',refit=False))
 print('30 parameter rows unchanged, validation links',len(idx))
if __name__=='__main__':main()
