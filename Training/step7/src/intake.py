from study import *
f,o=args()
s3=f/'step3/revision/results';s6=f/'step6/exp_2'
def idx(p,match=lambda v:True):
    seq=[v for v in rows(p) if match(v)]
    r={i['run_id']:i for i in seq}
    assert len(seq)==len(r)==46;return r
r3=idx(s3/'jobs.csv',lambda v:v['source']=='S01')
r4=idx(f/'step4/results/jobs.csv',lambda v:v['source']=='S01')
r5=idx(f/'step5/results/jobs.csv')
r6=idx(s6/'results/runs.csv')
prior=idx(s6/'audit/prior_runs.csv')
strict=collections.defaultdict(list)
for v in rows(s3/'scale/strict.csv'):
    if v['run_id'] in r3:strict[v['run_id']].append(v)
profiles=idx(s3/'scale/profile.csv',lambda v:v['split']=='prior')
evidence=[]
for k,t in sorted(r3.items()):
    u,v,z=r4[k],r5[k],r6[k];c=z['configuration'];m=int(z['m'])
    assert c==t['task']+'-%02d'%m==v['planned_config']==prior[k]['configuration']
    assert z['terminal']==prior[k]['state'] and len(set(z['hosts'].split('|')))==m
    assert m*4==int(t['active_cards'])==int(u['active_cards'])==int(v['active_gpu_total'])
    assert v['platform']=='Kestrel_EPYC9554x2_H100x4' and v['cpu_scope']=='RAPL_top0+2_proxy'
    assert not any(t[i]for i in ('work_qty','successful_updates','quality_reached','throughput')) and t['independent_Q']=='False'
    assert abs(D(t['span_s'])-D(v['span_s']))<D('1e-6') and D(v['valid_s'])==D(z['valid_s'])
    evidence.append(dict(case_id=k,scope='S01_record',configuration=c,work='',unit=t['work_unit'],work_basis=t['match_class'],
          throughput='',rate_unit='',rate_basis='无提前独立速率',includes_overhead='',conditional_duration_s='',observed_span_s=v['span_s'],
          valid_s=z['valid_s'],completion_verified='unknown',status=z['terminal'],reason='无逐作业有效量与达标记录，不以观测跨度代替完工用时',
          model=t['model'],dataset=t['dataset'],task=t['task'],nodes=m,cards=m*4,batch=t['batch'],microbatch=t['microbatch'],
          dp=t['dp'],tp=t['tp'],pp=t['pp'],accum=t['accum'],precision=t['precision'],seq_or_resolution=t['seq_or_resolution'],
          successful_updates=t['successful_updates'],quality_target=t['quality_target'],eval_rule=t['eval_rule'],retry='attempt未核，重试与终止原因不明',
          resource_time_s=t['resource_s'],origin_local=u['start_local'],start_assumed_utc=z['start_utc'],readable_at=u['readable_at'],
          clock_basis='记录锚点，实际开工不明',asset='匿名代码，无资产有效期',hosts=z['hosts'],full_q=z['qual_q'],missing_s=z['missing_s'],
          strict_missing='|'.join(sorted(set(s['missing_config']for s in strict[k]))),profile_donors=profiles[k]['donor_n'],source='step3/revision/results/jobs + step4/results/jobs + step5/results/jobs + step6/exp_2/results/runs'))
assert collections.Counter(r['status']for r in evidence)=={'CANCELLED':11,'COMPLETED':35}
save(o/'results/workload.csv',evidence)
print('workload',len(evidence))
