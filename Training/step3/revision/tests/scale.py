"""Independent R03/R07 audit. Historical aggregate files suffice. No fits, no cache."""
import argparse,csv,math,statistics as st,sys,importlib.util
from pathlib import Path
from datetime import datetime
from collections import defaultdict
ap=argparse.ArgumentParser()
ap.add_argument('--repo',type=Path,default=Path('../../..'))
ap.add_argument('--out',type=Path,default=Path('.'))
a=ap.parse_args()
O=a.out.resolve();T=O/'results';C=T/'scale';R=a.repo.resolve()/'Training'
S=R/'step3/results'
def load(file):
    with file.open(encoding='utf-8-sig',newline='') as fp:return list(csv.DictReader(fp))
def idx(file):
    rec=load(file)
    m={r['run_id']:r for r in rec}
    assert len(m)==len(rec)
    return m
def f(r,k):return float(r[k])
audit=[]
def check(key,name,value,target,doc,unit='项',eps=0,basis=None):
    delta=value-target
    if basis is None:basis='原表约12位有效数，容纳线性积分、单位变换与导出舍入' if eps else '逐键精确'
    def fmt(v):return format(v,'.12g')
    audit.append(['SC%03d'%(len(audit)+1),task,key,name,basis,fmt(value),fmt(target),unit,fmt(eps),fmt(delta),'PASS' if abs(delta)<=eps else 'FAIL',doc])
def worst(key,name,values,doc,unit='W',eps=1e-5):
    k,v=max(values.items(),key=lambda item:abs(item[1]))
    check(key+' '+str(k),name+'，最大绝对差（'+str(len(values))+'项）',abs(v),0,doc,unit,eps)
def eq(key,name,truth,doc):check(key,name,int(truth),1,doc,'布尔')
task='R03'
old=idx(S/'runs.csv');runs=idx(T/'jobs.csv')
edge={(r['run_id'],r['omit']):r for r in load(S/'edges.csv') if r['scope']=='all'}
obs=defaultdict(list)
for r in load(S/'observed.csv'):
    if r['protocol']=='A':obs[r['run_id']].append(r)
main=[k for k in old if old[k]['quality']!='PASS_LIMITED']
s01=[k for k in old if old[k]['source']=='S01']
levels=load(C/'levels.csv')
origin='results/jobs.csv';lvl='results/scale/levels.csv'
eq('297 份登记','作业键完整且唯一',runs.keys()==old.keys(),origin)
eq('有效主层','168×3 条记录',len(levels)==3*len(main)==504 and {(r['run_id'],r['scope']) for r in levels}=={(k,z) for k in main for z in ('full','head','both')},lvl)
check('未知量','误填作业量、达标用时、占用时间、加速指标',sum(bool(r[q]) for r in runs.values() for q in ('work_qty','goal_time_s','train_s','resource_s','scaling_metrics')),0,origin)
check('X04 受限','仅留覆盖统计',sum(1 for k in runs if k not in main and not runs[k]['per_card_body_W']),129,origin)
check('LoRA 全局批量','按微批×累积×数据并行度核对不等个数',sum(int(r['batch'])!=int(r['microbatch'])*int(r['accum'])*int(r['dp']) for r in runs.values() if r['task']=='LoRA'),0,origin)
bylvl={(r['run_id'],r['scope']):r for r in levels}
for z in ('full','head','both'):
    dif=defaultdict(dict)
    for k in main:
        o=old[k];r=bylvl[k,z];n=int(o['cards'])/4
        v=f(o,'valid_s') if z=='full' else f(edge[k,z],'valid_s')-f(edge[k,z],'overlap_s')
        p=f(o,'mean_W') if z=='full' else f(edge[k,z],'replacement_W')
        dif['单卡'][k]=f(r,'per_card_W')-p/4
        dif['整组'][k]=f(r,'group_W')-n*p
        dif['全窗峰值留存'][k]=f(r,'group_peak_W')-n*f(o,'peak_W')
        dif['秒'][k]=f(r,'valid_s')-v
        dif['跨度不缩短'][k]=f(r,'span_s')-f(o,'span_s')
        dif['有效电量'][k]=f(r,'group_kWh')-p*v*n/3600000
        if z=='full':
            y=[b for b in obs[k] if b['scale_s']=='60' and b['origin_s']=='0' and f(b,'valid_s')>0]
            energy=math.fsum(f(b,'actual_W')*f(b,'valid_s') for b in y)*n/3600000
            dif['未筛分钟及尾箱合计'][k]=f(r,'group_kWh')-energy
    for label,x in dif.items():
        unit,eps=('kWh',1e-7) if label in ('有效电量','未筛分钟及尾箱合计') else ('s',1e-6) if label in ('秒','跨度不缩短') else ('W',1e-5)
        worst(z,label,x,lvl,unit,eps)
check('稳定 N10742982','去两端单卡功率',f(edge['N10742982','both'],'replacement_W')/4,f(runs['N10742982'],'per_card_body_W'),origin,'W',1e-5)
check('异例 N10742981','去两端单卡功率',f(edge['N10742981','both'],'replacement_W')/4,f(runs['N10742981'],'per_card_body_W'),origin,'W',1e-5)
contrasts=load(C/'contrasts.csv')
worst('规模分解','分组整组电量比重建',{r['task']+' '+r['from_cards']+'/'+r['to_cards']:f(r,'reconstructed_ratio')-f(r,'mean_group_kWh_ratio') for r in contrasts},'results/scale/contrasts.csv','倍',1e-12)
task='R07'
strict=load(C/'strict.csv')
check('严格路线','直接与机理各两种目标',len(strict),4*len(main),'results/scale/strict.csv')
check('严格路线','宽松参照混入',sum(int(r['eligible']) for r in strict),0,'results/scale/strict.csv')
base=idx(R/'step1/nlr/runs.csv')
don=load(T/'donors.csv')
allowed=defaultdict(set)
for r in don:
    if r['allowed']=='1':allowed[r['target_id'],r['split'],r['scope']].add(r['donor_id'])
ref=load(C/'profile.csv')
profiles={(r['run_id'],r['split']):r for r in ref}
cross={(r['run_id'],r['split']):r for r in load(C/'cross.csv')}
expected={}
compare=defaultdict(dict)
count=0
def when(k,field):return datetime.fromisoformat(base[k][field])
for k in s01:
    for split in ('loo','prior'):
        valid=[j for j in s01 if j!=k and old[k]['task']==old[j]['task'] and old[k]['hardware']==old[j]['hardware'] and
               (split=='loo' or when(j,'local_end')<when(k,'local_start'))]
        same=[j for j in valid if old[j]['cards']==old[k]['cards']]
        other=[j for j in valid if j not in same]
        key=k,split
        c=cross[key]
        count+=int(set(same)!=allowed[k,split,'same'])+int(set(other)!=allowed[k,split,'other'])
        if other:
            p=st.mean(f(edge[j,'head'],'replacement_W')/4 for j in other)
            compare['跨档单卡'][key]=p-f(c,'cross_W_card')
            compare['跨档整组'][key]=p*int(old[k]['cards'])-f(c,'cross_group_W')
        x=profiles[key]
        count+=int(int(x['donor_n'])!=len(same)) + int(x['donor_ids']!='|'.join(sorted(same)))
        if not same:
            count+=int(bool(x['parameter_hash'] or x['C0_W'] or x['C1_W'] or x['e_Wh'] or x['d_s']))
            continue
        c0=st.mean(f(old[j],'mean_W') for j in same)
        c1=st.mean(f(edge[j,'head'],'replacement_W') for j in same)
        d=st.mean(f(edge[j,'head'],'overlap_s') for j in same)
        e=st.mean(1000*f(edge[j,'head'],'error_kWh') for j in same)
        expected[key]=c0,c1,d,e
        for q,t in [('C0_W',c0),('C1_W',c1),('d_s',d),('e_Wh',e),('ideal_first_W',c1-4*e),('initial_W',c1-3600*e/d)]:
            compare[q][key]=f(x,q)-t
check('S01','同档、跨档及空组的成员或参数冲突',count,0,'results/donors.csv')
check('S01','无同档前序保留缺项',sum(r['split']=='prior' and r['donor_n']=='0' for r in ref),sum((k,'prior') not in expected for k in s01),'results/scale/profile.csv')
eq('N10742981','最早记录无同档先结束参考',('N10742981','prior') not in expected and not profiles['N10742981','prior']['parameter_hash'],'results/scale/profile.csv')
for q,x in compare.items():
    unit,eps=('s',1e-6) if q=='d_s' else ('Wh',1e-6) if q=='e_Wh' else ('W',1e-5)
    worst('历史边界反算',q,x,'results/scale/cross.csv' if q.startswith('跨档') else 'results/scale/profile.csv',unit,eps)

score=load(C/'scores.csv')
ss={(r['run_id'],r['split'],r['method'],r['scope'],r['scale_s']):r for r in score}
history=load(S/'cost/scale_checks.csv')
doc='results/scale/scores.csv'
worst('历史同档 C0','主分钟与主刻钟实测复现',{(r['run_id'],r['scale_s']):f(r,'MAE_W')-f(ss[r['run_id'],'loo','C0','common',r['scale_s']],'mae_W') for r in history},doc)
check('无前序目标','三路均留缺项',sum(r['scope']=='missing' for r in score),3*sum((k,'prior') not in expected for k in s01),doc)
check('单箱','误报峰谷差与变化保留率',sum(r['bins']=='1' and bool(r['swing_ratio'] or r['est_swing_W'] or r['obs_swing_W']) for r in score),0,doc)
gaps=defaultdict(list)
for r in load(R/'step2/nlr/mask.csv'):
    if r['valid']=='False':gaps[r['run_id']].append((f(r,'start_s'),f(r,'end_s')))
calc=defaultdict(dict)
mismatch=0
for (k,split),(c0,c1,d,e) in expected.items():
    for q in ('60','900'):
        for u in ('common','native','cov99','shift30','tail'):
            b=[r for r in obs[k] if r['scale_s']==q and u in r['used'].split('|')]
            for method in ('C0','C1','C2'):
                ix=(k,split,method,u,q)
                if not b:
                    mismatch+=int(ix in ss)
                    continue
                w=ss[ix]
                mismatch+=int(int(w['bins'])!=len(b))
                dif=[]
                for r in b:
                    lo=f(r,'start_s');hi=min(f(r,'end_s'),d)
                    cut=max(0.,hi-lo)-math.fsum(max(0.,min(t,hi)-max(s,lo)) for s,t in gaps[k] if s<hi)
                    dif.append(((c0 if method=='C0' else c1)-f(r,'actual_W'))*f(r,'valid_s')-(3600*e*cut/d if method=='C2' else 0.))
                per=math.fsum(abs(v) for v in dif)
                calc['MAE'][ix]=per/math.fsum(f(r,'valid_s') for r in b)-f(w,'mae_W')
                calc['逐箱绝对差'][ix]=per/3600000-f(w,'abs_kWh')
                calc['有符号差'][ix]=math.fsum(dif)/3600000-f(w,'signed_kWh')
check('主箱与敏感性','缺失箱和箱数不合',mismatch,0,doc)
for q,x in calc.items():
    worst('由Step2缺口作减法',q,x,doc,'W' if q=='MAE' else 'kWh',1e-5 if q=='MAE' else 1e-7)
summary=load(C/'comparison.csv')
mismatch=0
delta={}
for j,r in enumerate(summary):
    use=[k for k in s01 if old[k]['task']==r['task'] and (old[k]['cards']==r['cards'] or r['cards']=='ALL')]
    available=[k for k in use if (k,r['split']) in expected]
    def line(k,method):return ss.get((k,r['split'],method,r['scope'],r['scale_s']))
    ok=[k for k in available if line(k,r['baseline']) and line(k,r['candidate'])]
    mismatch+=int(len(use)!=int(r['total']) or len(ok)!=int(r['common_n']) or len(available)!=int(r['with_reference']) or sum(int(line(k,r['candidate'])['bins']) for k in ok)!=int(r['bins']))
    if not ok:continue
    change=[f(line(k,r['baseline']),'mae_W')-f(line(k,r['candidate']),'mae_W') for k in ok]
    n=sum(v>1e-5 for v in change);m=sum(v< -1e-5 for v in change)
    mismatch+=int((n,len(ok)-n-m,m)!=(int(r['better']),int(r['tie']),int(r['worse'])))
    q1,_,q3=st.quantiles(change,n=4,method='inclusive') if len(change)>1 else [change[0]]*3
    delta[j]=max(abs(st.median(change)-f(r,'median_gain_W')),abs(q3-q1-f(r,'iqr_W')),abs(st.mean(change)-f(r,'mean_gain_W')))
check('配对支持','总数、可比、共同、箱、正平负不一致',mismatch,0,'results/scale/comparison.csv')
worst('表内行序','配对均值、中位数与 IQR',delta,'results/scale/comparison.csv','W',1e-8)
# Exercise the production curve generator only after the independent computations above.
spec=importlib.util.spec_from_file_location('tested_reference',Path(__file__).resolve().parents[1]/'src/scale.py')
app=importlib.util.module_from_spec(spec);spec.loader.exec_module(app)
plans={k:{q:runs[k][q] for q in ('task','hardware','active_cards','start','end')} for k in s01}
measurements={k:dict(runs[k]) for k in s01}
original,_,_=app.candidates(plans,measurements)
affected=bad=0
for k in s01:
    # Alter every scalar measured on the target, independent of the donor rows.
    replace=dict(measurements)
    replace[k]={q:v for q,v in measurements[k].items() if q in ('task','hardware','active_cards','start')}
    replace[k].update(per_card_headless_W=350.,per_card_full_W=325.,head_valley_s=180.,head_deficit_Wh4=10.,
                      span_s=908.,valid_s=903.,group_mean_W=500.,group_kWh=1.,group_peak_W=4900.,end='2050-01-01 00:00:00',rhythm='伪标签',mask='伪掩码')
    changed,_,_=app.candidates(plans,replace)
    for split in ('loo','prior'):
        p=original[k,split];t=changed[k,split]
        bad+=int(app.signature(p)!=profiles[k,split]['parameter_hash'])
        affected+=int(p!=t or changed[k,split,'other']!=original[k,split,'other'])
        if p and t:
            affected+=int(any(app.curve(p,m,s)!=app.curve(t,m,s) for m in ('C0','C1','C2') for s in (0,60,130,299,300,600,1200,20000)))
check('92 组 C 参数','生成签名不符',bad,0,'results/scale/profile.csv')
check('逐一替换 46 次目标测量','参数、同一时刻结果或跨档参考改变',affected,0,'tests/scale.py')
p=original['N10742795','loo']
def masked(s):
    state=dict(span_s=900.,valid_s=900.-s,group_mean_W=4000.,active_cards=8,head_valley_s=0.,per_card_headless_W=500.,task='LoRA')
    boxes=[dict(start_s=0.,end_s=900.,valid_s=900.-s,actual_W=2000.,used='common',origin_s=0,scale_s=900,tail='False')]
    arr=[];results=[]
    app.score_main('仅测试',state,p,'loo',boxes,[(s,900.)],[],arr,results)
    return next(r['mae_W'] for r in results if r['method']=='C2' and r['scope']=='common')
before=app.signature(p)
base_score=masked(0.)
new_score=masked(30.)
check('人工去掉首30秒','掩码仅改变评分，核投影后误差',new_score,abs((p['initial_W']*(p['d_s']-30)+p['C1_W']*(900-p['d_s']))/870-2000),'tests/scale.py','W',1e-8)
eq('人工去掉首30秒','评分改变且参数不变',before==app.signature(p) and abs(new_score-base_score)>1e-5,'tests/scale.py')
empty=dict(per_card_headless_W=400.,per_card_full_W=400.,head_deficit_Wh4=0.,head_valley_s=0.)
eq('人工无谷','已知无谷退回 C1',app.curve(app.profile([empty]),'C2',0)==1600.,'tests/scale.py')
try:
    app.profile([dict(empty,head_valley_s=None)])
except ValueError:
    missing=True
else:
    missing=False
eq('人工缺时长','未知量不得当零',missing,'tests/scale.py')
(O/'audit').mkdir(exist_ok=True)
with (O/'audit/check_scale.csv').open('w',encoding='utf-8-sig',newline='') as fp:
    w=csv.writer(fp,lineterminator='\n')
    w.writerow('test_id task object_key check basis recomputed expected units tolerance delta status evidence'.split())
    w.writerows(audit)
failed=[r for r in audit if r[-2]!='PASS']
print('R03/R07',len(audit),'failed',len(failed))
for r in failed:print(r)
if failed:sys.exit(1)
