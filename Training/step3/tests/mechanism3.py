"""Independent P01/P05 checks. Does not import the production extractor."""
import csv, argparse, statistics, hashlib, io, zipfile, math, json
from pathlib import Path
from datetime import datetime

p=argparse.ArgumentParser()
p.add_argument('--repo',type=Path,default=Path('../..'))
p.add_argument('--out',type=Path,default=Path('.'))
a=p.parse_args()
out=a.out.resolve()
T=a.repo.resolve()/'Training'
def read(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def res(k):return read(out/'results/mech'/f'{k}.csv')
def before(k):return read(T/'step2'/f'{k}.csv')
log=[]
def check(source,key,m,u,reference,obs,path,method,weight='单键',tol=1e-6,task='P05'):
    r,x=float(reference),float(obs)
    log.append(dict(task=task,source=source,key=key,metric=m,domain=dict(S01='GPU4/作业',X04='四卡导出元数据',X09='同表GPU合计',S15a='单板',META='来源与假设')[source],
                    unit=u,weight=weight,method=method,reference=reference,computed=obs,delta=x-r,tolerance=tol,
                    basis='离散项精确' if not tol else '浮点、CSV末位及累加余量；非工程允差',verdict='PASS' if abs(x-r)<=tol else 'FAIL',evidence='results/mech/'+path if '/' not in path else path))
old=read(T/'step1/nlr/paper_check.csv')
bridges=before('nlr/audit')
for r in res('s01_scale'):
    key=r['config_id'];c=next(z for z in old if z['config_id']==key)
    for k,t,u in [('raw_n','release_runs','次'),('G4_W','GPU4_job_mean_W','W'),('delta_span_paper_s','span_minus_paper_s','s'),('GPU_job_W','GPUall_job_mean_W','W')]:
        bridge=statistics.mean(float(z['linear_minus_old_W']) for z in bridges if z['config_id']==key)
        ref=float(c[k])+bridge*({'G4_W':1,'GPU_job_W':int(r['nodes'])}.get(k,0))
        check('S01',key,t,u,ref,r[t],'s01_scale.csv','Step1摘要加Step2 nlr/audit逐作业线性积分修正量','作业等权',0 if k=='raw_n' else 1e-5,'P01')
entries=res('x04_semantics')
cat=json.loads((T/'step2/.runtime/survey/X04_catalog').read_text(encoding='utf-8-sig'))
settings=before('survey/x04_runs')
for r in settings:
    rid=r['run_id']
    row=next(q for q in entries if q['run_id']==rid)
    c=next(t for t in cat if hashlib.sha256(t['run_id'].encode()).hexdigest()==r['source_run_sha256'])
    assert str(c['checkpoint_interval'])==row['bundle_ckpt']
    assert int(row['clocks'])==int(r['clock_count'])
    assert row['compact_compatible']=='True'
    assert r['quality_status']==row['quality']
for status in ['PASS_MAIN','PASS_LIMITED']:
    q=[r for r in entries if r['quality']==status]
    check('X04',status,'catalog_and_stage_points','点',sum(int(t['stage_points']) for t in settings if t['quality_status']==status),sum(int(r['stages']) for r in q),'x04_semantics.csv','按原目录键摘要逐行核对保存字段、时钟、质量和阶段点','逐导出',0,'P01')
    for tag in ['4','20','']:
        count=sum(1 for r in settings if r['quality_status']==status and r['checkpoint_interval'] in ([tag+'.0',tag] if tag else ['Not reported']))
        check('X04',status+'-'+(tag or '空'),'checkpoint_interval','条',count,sum(r['save']==tag for r in q),'x04_semantics.csv','用历史目录值与本次保存字段按层对照','逐导出',0,'P01')
points={r['run_id']:r for r in before('boards/points') if r['source_version_id']=='S15a'}
meas=res('s15a')
assert set(points)=={r['run_id'] for r in meas}
for r in meas:
    key=r['run_id'];q=points[key]
    for k,t,u in [('mean_W','mean_W','W'),('valid_s','valid_s','s'),('energy_kWh','energy_kWh','kWh'),('kept_1s','kept_seconds','箱')]:
        check('S15a',key,t,u,q[k],r[t],'s15a.csv','窗口能量/秒数复算与历史单次调用表比对',tol=0 if k=='kept_1s' else 1e-7)
    check('S15a',key,'iteration_s','s',float(q['seconds_per_unit'])*(128 if q['workload']=='W4' else 1),r['wall_s_per_loop'],'s15a.csv','按原工作单位恢复，W4每128图为一轮')
    check('S15a',key,'spread_W','W',float(q['p95_W'])-float(q['p05_W']),r['spread_W'],'s15a.csv','历史秒均分位差对照')
for x in res('s15a_loo'):
    target=points[x['run_id']]
    others=[float(r['mean_W']) for r in points.values() if r['phase']=='core' and r['config_id']==x['config_id'] and r['run_id']!=x['run_id']]
    assert len(others)==2
    check('S15a',x['run_id'],'LOO abs','W',abs((sum(others)-2*float(target['mean_W']))/2),x['abs_W'],'s15a_loo.csv','旧单次表按独立配置键留出本次','另两次等权')
for x in res('s15a_contrasts'):
    q=[r for r in points.values() if r['phase']=='core' and r['hardware_id']==x['hardware_id']]
    u=[sum(float(r['mean_W']) for r in q if r['workload']==x[k])/3 for k in ('first','second')]
    check('S15a',x['hardware_id']+x['first']+x['second'],'difference','W',u[1]-u[0],x['delta_W'],'s15a_contrasts.csv','逐任务合计独立复算','调用等权')
for x in res('w5_scale'):
    d=768;s=1024
    # Enumerate projected linear maps by shape. Forward and two gradients, independent of parameter count.
    linear_ops=sum(2*4*s*a*b for a,b in ([(d,d)]*4+[(d,d*4),(4*d,d)])*12+[(d,50257)])
    for kind,pairs in [('causal',sum(range(1,s+1))),('full',s*s)]:
        attention_pairs=2*12*4*12*2*64*pairs
        check('S15a',x['run_id'],kind+'_ops','FLOP',3*(linear_ops+attention_pairs),x[kind+'_FLOP'],'w5_scale.csv','按层投影和逐头位置对计乘加',tol=0)
old_runs=before('survey/x09_runs')
old_bins=[r for r in before('survey/x09_bins') if r['representation']=='whole' and r['origin_s']=='0' and r['is_tail']=='False' and r['kept']=='True']
for x in res('x09'):
    rid=x['run_id'];r=next(q for q in old_runs if q['run_id']==rid)
    assert r['status']==x['status']
    if x['status']!='ok':
        assert not x['total_GPU_W']
        continue
    check('X09',rid,'covered_energy','kWh',r['energy_kWh'],x['observed_kWh'],'x09.csv','历史原轨积分与本次原归档再积分')
    for scale in (60,900):
        w=[q for q in old_bins if q['window_id']==rid and q['scale_s']==str(scale)]
        check('X09',rid,'bins_'+str(scale),'箱',len(w),x[f'kept_{scale}s'],'x09.csv','与原始分箱层共同完整箱逐窗核计',tol=0)
        if not w:
            assert not x[f'M0_{scale}_MAE_W'];continue
        energy=sum(abs(float(z['actual_kWh'])-float(z['reconstructed_kWh'])) for z in w)*3600000
        mae=energy/sum(float(z['valid_s']) for z in w)
        check('X09',rid,'M0_MAE_'+str(scale),'W',mae,x[f'M0_{scale}_MAE_W'],'x09.csv','历史逐箱绝对电量和转W，对照本次线性分段原积分','箱有效秒',1e-5)
for r in res('x09_pairs'):
    if not r['B200_minus_H100_W']:continue
    a,b=[next(q for q in old_runs if q['run_id']==r[k]) for k in ('H100','B200')]
    check('X09',r['B200']+'−'+r['H100'],'delta','W',8*(float(b['mean_per_measured_GPU_W'])-float(a['mean_per_measured_GPU_W'])),r['B200_minus_H100_W'],'x09_pairs.csv','每测卡总均值乘8核对')
hyp=read(out/'results/hypotheses.csv')
check('META','hypotheses','falsifiable','条',len(hyp),len({x['hypothesis'] for x in hyp if x['falsifier'] and x['alternative'] and x['prerequisite']}),'results/hypotheses.csv','逐条反证与竞争解释完整性',tol=0,task='P01')
(out/'audit').mkdir(exist_ok=True,parents=True)
with (out/'audit/check_mech.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.DictWriter(f,list(log[0]));w.writeheader();w.writerows(log)
failed=[(r['source'],r['key'],r['metric'],r['delta']) for r in log if r['verdict']!='PASS']
print('mechanism checks',len(log),'failed',len(failed),failed[:5])
if failed:raise SystemExit(1)
