"""Traceability checks against original Step2 and its revision; no primary Step3 functions imported."""
from pathlib import Path
import argparse, csv, math, statistics as st
from collections import defaultdict,Counter
p=argparse.ArgumentParser()
p.add_argument('--repo',type=Path,default=Path(__file__).resolve().parents[3])
p.add_argument('--out',type=Path,default=Path(__file__).resolve().parents[1])
a=p.parse_args()
base=a.repo.resolve()/'Training/step2'
O=a.out.resolve()
snapshot={}
def csvrows(path):
    stamp=path.stat()
    snapshot[path]=(stamp.st_size,stamp.st_mtime_ns)
    with path.open(encoding='utf-8-sig',newline='') as stream:
        for r in csv.DictReader(stream):yield r
def old(path):return csvrows(base/(path+'.csv'))
def new(path):return csvrows(O/'results'/(path+'.csv'))
def one(rs,*fields):
    out={}
    for r in rs:
        k=tuple(r[f] for f in fields) if fields else r['run_id']
        if k in out:raise ValueError(k)
        out[k]=r
    return out
def group(rs):
    bag=defaultdict(list)
    for r in rs:bag[r['run_id']].append(r)
    return bag
def f(r,k):return float(r[k])
def lo(r):return f(r,'start_s')
def hi(r):return f(r,'end_s')
def length(r):return hi(r)-lo(r)
def over(a,b,c,d):return max(0.,min(b,d)-max(a,c))
def err(xs):return max(map(abs,xs),default=0.)
def med(items):return st.median(items) if items else None
def bool1(x):return x in ('True','1')
def join(ids):return '|'.join(map(str,ids))
rows=[]
tim='允许相对秒重写的末位差及浮点减法'
wat='原表约12位有效数，累计积分及短尾相减留微瓦级余量'
def check(k,m,ref,got,method,target,u='项',task='P03',suf='',tol=None):
    if ref is None and got in (None,''):return
    rk=run[k]
    if tol is None:tol={'s':2e-6,'W':1e-5,'kWh':1e-8,'比例':1e-8}.get(u,0)
    d=float(got)-float(ref) if ref not in ('',None) and got not in ('',None) else None
    rows.append(dict(task=task,source=rk['source'],key=k+('/'+suf if suf else ''),metric=m,domain=rk['domain'],unit=u,weight='逐作业，窗内按有效秒' if u in ('W','kWh') else '同一运行键',
                    method=method,reference=ref,computed=got,delta=format(d,'.12g') if d is not None else '',tolerance=tol,
                    basis={'s':tim,'W':wat,'kWh':'累计能量舍入，0.036 J','比例':'无量纲舍入'}.get(u,'数量、键集合严格一致'),
                    verdict='PASS' if d is not None and abs(d)<=tol else 'FAIL',evidence='results/'+target+'.csv'))
run=one(new('runs'))
s01=one(r for r in old('nlr/jobs') if r['window_kind']=='full')
x04=one(old('extension/quality'))
assert not (set(s01)&set(x04)) and set(run)==set(s01)|set(x04)
main=set(s01)|{k for k,r in x04.items() if r['quality']=='PASS_MAIN'}
d=group(new('dips'))
dets=one(new('detection'),'run_id','rule')
groups=group(new('groups'))
outer=group(new('outer'))
states=one(new('states'),'run_id','scope')
edges=group(new('edges'))
nlr=group(old('nlr/dips'))
xlow=group(old('extension/dips'))
masks=group(r for r in old('nlr/mask') if r['valid']=='True')
supports=group(new('support'))
rev_events=group(r for r in old('revision/results/z12/events') if r['join']=='gap050')
kept={}
crossth=[]
for k in sorted(run):
    is_s=k in s01
    h=s01[k] if is_s else x04[k]
    end=f(h,'span_s')
    check(k,'原质量层',1,int(run[k]['quality']==h.get('quality','full')),'nlr/jobs.full 或 extension/quality','runs',task='P00')
    for field,u in [('valid_s','s'),('span_s','s'),('mean_W','W')]:
        check(k,field,h[field],run[k][field],'nlr/jobs.full 或 extension/quality','runs',u,'P00')
    if is_s:
        assert int(run[k]['cards'])==int(h['n'])*4
        check(k,'整组电量',h['group_kWh'],run[k]['group_kWh'],'同作业原始组域','runs','kWh','P00')
        check(k,'实际支持块数',len(masks[k]),len(supports[k]),'nlr/mask 有效行','support',task='P00')
        for fn,what in [(lo,'起'),(hi,'止')]:
            check(k,'支持边界最大差'+what,0,err(fn(r)-fn(z) for r,z in zip(masks[k],supports[k])),'逐连续块对齐 nlr/mask','support','s','P00')
    for rule,tag in ([('fixed','main'),('relative','relative')] if is_s else [('export','main')]):
        q=dets[k,tag]
        dips=[r for r in nlr[k] if r['rule_id']==rule] if is_s else xlow[k]
        floor=5 if is_s else max(5.,2*f(h,'median_dt_s'))
        long=sorted([r for r in dips if (f(r,'duration_s')>=5 if is_s else bool1(r['kept']))],key=lo)
        where='nlr/dips '+rule if is_s else 'extension/dips.kept'
        check(k,'最低谷宽',floor,q['minimum_s'],where,'detection','s',suf=tag)
        check(k,'长谷数',len(long),q['count'],where,'detection',suf=tag)
        check(k,'长谷累计',sum(length(r) for r in long),q['duration_s'],where,'detection','s',suf=tag)
        if dips:check(k,'不限宽累计',sum(length(r) for r in dips),q['all_low_s'],where,'detection','s',suf=tag)
        if is_s and dips:
            z=[r for r in rev_events[k] if r['rule']==rule]
            check(k,'缺测合并守恒',sum(f(r,'valid_s') for r in z),q['merged_all_s'],'revision/z12 gap050 全部有效秒','detection','s',suf=tag)
            check(k,'合并后长谷',sum(f(r,'valid_s')>=5-1e-8 for r in z),q['merged_n'],'revision/z12 gap050 按有效秒','detection',suf=tag)
        if tag=='main':kept[k]=long
    long=kept[k]
    alt=sorted(d[k],key=lo)
    check(k,'长谷数明细',len(long),len(alt),'按起点顺序与历史逐谷核对','dips')
    if long:
        for field in ('start_s','end_s','duration_s','mean_W','threshold_W'):
            check(k,'长谷最大绝对差 '+field,0,err(f(r,field)-f(y,field) for r,y in zip(long,alt)),'逐谷对照历史，含截断','dips',field[-1])
        check(k,'长谷截断不一致',0,sum(bool1(r['censored'])!=bool1(y['truncated']) for r,y in zip(long,alt)),'对照原 censored','dips')
    body=[]
    for r in long:
        if not is_s:
            if not bool1(r['censored']):body.append((lo(r),hi(r)))
        else:
            left,right=max(300.,lo(r)),min(end-60,hi(r))
            if right-left>=5:body.append((left,right))
    check(k,'主体长谷数',len(body),dets[k,'main']['body_dips'],'原谷与主体相交，导出剔除截断','detection')
    if is_s:crossth.append((k,len(long),int(dets[k,'relative']['count'])))
    for limit in ([60,120,180] if is_s else [max(600.,10*f(h,'median_dt_s'))]):
        clusters=[]
        for z in body:
            if not clusters or z[0]-clusters[-1][-1][0]>limit:clusters.append([])
            clusters[-1].append(z)
        g=sorted([r for r in groups[k] if abs(f(r,'limit_s')-limit)<1e-6],key=lo)
        o,=[r for r in outer[k] if abs(f(r,'limit_s')-limit)<1e-6]
        label='limit='+str(limit)
        check(k,'主体分组数',len(clusters),len(g),'相邻起点断组','groups',suf=label)
        check(k,'多谷组数',sum(len(z)>1 for z in clusters),o['dense'],'从原谷起点重分组','outer',suf=label)
        if not clusters:continue
        check(k,'组内谷数误配',0,sum(len(z)!=int(rr['n']) for z,rr in zip(clusters,g)),'按时序配对分组','groups',suf=label)
        check(k,'组起止最大差',0,err(max(abs(lo(rr)-z[0][0]),abs(hi(rr)-z[-1][1])) for z,rr in zip(clusters,g)),'按时序配对分组','groups','s',suf=label)
        for m,(z,rr) in enumerate(zip(clusters,g)):
            if len(z)>1:
                qlab=label+'/group'+str(m)
                check(k,'组内间隔中位',med(b[0]-a[0] for a,b in zip(z,z[1:])),rr['median_gap_s'],'含跨缺口的相邻起点','groups','s',suf=qlab)
                check(k,'组内谷宽中位',med(v-u for u,v in z),rr['median_width_s'],'按历史主体谷重算','groups','s',suf=qlab)
    if k in main:
        for e in edges[k]:
            windows=[]
            if e['omit'] in ('head','both'):windows.append((0,min(300,end)))
            if e['omit'] in ('tail','both'):windows.append((max(300,end-60),end))
            seconds=math.fsum(over(max(a,f(e,'start_s')),min(b,f(e,'end_s')),lo(r),hi(r)) for r in long for a,b in windows)
            check(k,'首尾谷的交内秒数',seconds,e['overlap_s'],'原长谷与首尾及计量段三重求交','edges','s','P06',e['omit']+'/'+e['scope'])
            if e['scope']=='all':
                check(k,'替换全程电量偏差',f(e,'replacement_W')*f(h,'valid_s')/3.6e6-f(e,'observed_kWh'),e['error_kWh'],'替换后全窗电量应为其余时段均值乘全窗有效秒','edges','kWh','P06',e['omit'])

# Historical bins: compare actuals and predictions at both clocks, and score each representation separately.
names={'M0':'whole','H3':'position','Hdip':'dips'}
rev=one(old('revision/results/z35/runs'),'run_id','scale_s')
bins=defaultdict(dict)
for path in ('nlr/bins','extension/bins'):
    for r in old(path):
        k=r['run_id']
        if k not in main:continue
        b=bins[k,r['origin_s'],r['scale_s']]
        if k in s01:
            t=f(r,'bin_start_s')
            z=b.setdefault(t,dict(actual_W=r['actual_W'],valid_s=r['valid_s'],end_s=r['bin_end_s'],common=r['common'],raw_kWh=r['actual_kWh']))
            z[r['representation']+'_W']=r['reconstructed_W']
        else:
            b[lo(r)]={**r,'raw_kWh':r['energy_kWh']}
obs=defaultdict(dict)
for r in new('observed'):
    if r['protocol']=='A':
        b=obs[r['run_id'],r['origin_s'],r['scale_s']]
        assert lo(r) not in b
        b[lo(r)]=r
assert set(obs)==set(bins)
pred=defaultdict(dict)
for r in new('windows'):
    if r['protocol']!='A' or r['method'] not in names:continue
    pos=r['run_id'],r['origin_s'],r['scale_s'],r['method']
    t=f(r,'bin_start_s')
    assert t not in pred[pos]
    pred[pos][t]=f(r,'reconstructed_W')
scored=one((r for r in new('scores') if r['protocol']=='A' and r['method'] in names and r['scenario']=='common'),'run_id','scale_s','method')
count=Counter()
for (k,origin,scale),ref in sorted(bins.items()):
    src=run[k]['source']
    key=(k,origin,scale)
    o=obs[key]
    suffix='scale='+scale+'/origin='+origin
    test=lambda m,rf,got,u:check(k,m,rf,got,'Step2 同源原分箱，含尾箱','observed',u,'P06',suffix)
    count[src,origin,scale]+=len(o)
    test('原分箱锚点对称差',0,len(set(o)^set(ref)),'条')
    test('分箱终时最大绝对差',0,err(hi(o[t])-hi(ref[t]) for t in o),'s')
    test('分箱有效秒最大绝对差',0,err(f(o[t],'valid_s')-f(ref[t],'valid_s') for t in o),'s')
    test('分箱实测均值最大绝对差',0,err(f(o[t],'actual_W')-f(ref[t],'actual_W') for t in o if f(ref[t],'valid_s')>1e-7),'W')
    test('分箱累计实测电量',sum(f(q,'raw_kWh') for q in ref.values() if q['raw_kWh']),sum(f(q,'actual_W')*f(q,'valid_s') for q in o.values() if q['actual_W'])/3.6e6,'kWh')
    common=[t for t,r in ref.items() if bool1(r['common'])]
    if origin=='0':
        test('共同分箱键差',0,len(set(common)^{t for t,r in o.items() if 'common' in r['used'].split('|')}),'条')
    for method,legacy in names.items():
        pre=pred[k,origin,scale,method]
        check(k,method+' 旧方案逐箱重构最大绝对差',0,err(v-f(ref[t],legacy+'_W') for t,v in pre.items()),'原分箱重构列逐键对齐含尾箱','windows','W','P06',suffix)
        if origin!='0':continue
        test(method+' 共同箱遗漏',0,len(set(common)-set(pre)),'条')
        h=rev[k,scale]
        actual=scored[k,scale,method]
        tag=suffix+'/'+method
        mm=lambda m,r,g,u:check(k,m,r,g,'与 Z03 修订共同支持同作业同尺度对照','scores',u,'P06',tag)
        mm('共同箱数',h['bins'],actual['n_bins'],'箱')
        mm('共同箱有效时长',h['valid_s'],actual['valid_s'],'s')
        mm('实测对照 MAE',h[legacy+'_W'],actual['error_mae_W'],'W')
        mm('逐箱绝对电量和',h[legacy+'_abs_kWh'],actual['abs_bin_kWh'],'kWh')
        mm('峰值偏差',h[legacy+'_peak_bias_W'],actual['peak_bias_W'],'W')
        w=math.fsum(f(ref[t],'valid_s') for t in common)
        diff=math.fsum(abs(pre[t]*f(ref[t],'valid_s')-f(ref[t],'raw_kWh')*3.6e6) for t in common)
        check(k,'从历史箱电量核 MAE',diff/w,actual['error_mae_W'],'Step2 原始 kWh 与新方案同键重构 W × 秒逐箱作差','scores','W','P06',tag)

# N10742981: exactly nine onset intervals, no state slices inferred from a coarser display.
k='N10742981'
local=[r for r in kept[k] if lo(r)>=1190 and hi(r)<=1390]
anchor=[lo(r) for r in local]
delta=[b-a for a,b in zip(anchor,anchor[1:])]
first,last=anchor[0],anchor[-1]
original=[r for r in old('nlr/intervals') if r['run_id']==k and r['rule_id']=='fixed' and hi(r)>first and lo(r)<last]
assert all(lo(r)>=first and hi(r)<=last for r in original)
z=states[k,'nine']
def nine(m,reference,computed,u='s'):
    check(k,m,reference,computed,'nlr/intervals 固定状态，第1至第10个谷起点间逐段求和','states',u,suf='nine')
nine('首锚',first,z['start_s'])
nine('末锚',last,z['end_s'])
from_seconds={}
from_joules={}
for key,lab in [('low','deep'),('high','high'),('trans','transition')]:
    pieces=[r for r in original if r['label']==lab]
    seconds=math.fsum(length(r) for r in pieces)
    energy=math.fsum(f(r,'energy_kWh')*3600000 for r in pieces)
    from_seconds[key]=seconds
    from_joules[key]=energy
    nine(lab+' 秒数',seconds,z[key+'_s'])
    nine(lab+' 功率',energy/seconds,z[key+'_W'],'W')
    nine(lab+' 电量',energy/3.6e6,z[key+'_kWh'],'kWh')
covered=sum(from_seconds.values())
J=sum(from_joules.values())
bias=(from_joules['high']/from_seconds['high']*from_seconds['trans']-from_joules['trans'])/covered
nine('有效秒',covered,z['valid_s'])
nine('缺测秒',last-first-covered,z['gap_s'])
nine('平均 W',J/covered,z['actual_W'],'W')
nine('忽略过渡后高估',bias,f(z,'naive_W')-f(z,'actual_W'),'W')
for target,omit in [('not_low','low'),('not_high','high')]:
    nine('重算 '+target,(J-from_joules[omit])/(covered-from_seconds[omit]),z[target+'_W'],'W')
ev=[r for r in new('cycles') if r['run_id']==k and first<=lo(r)<last and r['rule']=='main']
check(k,'谷间隔数',len(delta),len(ev),'原谷起点差分，不以间隔数作完整循环数','cycles','个',suf='nine')
check(k,'起点间隔中位',med(delta),med([f(r,'raw_delta_s') for r in ev]),'原谷起点差分，与 raw_delta_s 核对','cycles','s',suf='nine')
nine('独立缺口交集',sum(over(first,last,lo(r),hi(r)) for r in masks[k]),covered)
strict=[]
for ix,(r,v) in enumerate(zip(local,local[1:])):
    l,h=lo(r),lo(v)
    continuous=any(lo(w)<=l and hi(w)>=h for w in masks[k])
    has_high=any(w['label']=='high' and over(l,h,lo(w),hi(w))>0 for w in original)
    keep=(not bool1(r['censored']) and not bool1(v['censored']) and continuous and has_high and 4*f(run[k],'sample_median_s')<=h-l<=60)
    strict.append(keep)
    check(k,'严格连续间隔',int(keep),int(bool1(ev[ix]['complete'])),'据原有效掩码和三态重判，要求有高段和无截断','cycles','个',suf='nine/'+str(ix+1))
cycles_ok=sum(strict)
def denserun(ident):
    t=f(s01[ident],'span_s')
    starts=[max(300.,lo(v)) for v in kept[ident] if min(t-60,hi(v))-max(300.,lo(v))>=5]
    onset=[a for i,(a,b) in enumerate(zip(starts,starts[1:])) if b-a<=60 and (not i or a-starts[i-1]>60)]
    found=next(w for w in outer[ident] if f(w,'limit_s')==60)
    rep=[float(a) for a in found['starts_s'].split('|') if a]
    check(ident,'多谷组起点误差',0,err(a-b for a,b in zip(onset,rep)),'原长谷中前间隔大于60、后间隔不大于60的起点','outer','s',suf='limit=60')
    assert len(onset)==len(rep)
    return onset
focus=denserun(k)
contrast=denserun('N10742992')
nominal=[bins[k,'0','60'][t] for t in (1200,1260,1320)]
bin_mean=sum(f(r,'raw_kWh')*3.6e6 for r in nominal)/sum(f(r,'valid_s') for r in nominal)
check(k,'三分钟有效秒加权均值',bin_mean,states[k,'bins']['actual_W'],'原分箱电量除以有效秒','states','W',suf='bins')
def examples(ex):
    g=kept[ex]
    q=[r for r in g if not bool1(r['censored'])]
    L=[length(r) for r in q]
    T=[lo(b)-lo(a) for a,b in zip(q,q[1:])]
    fn=lambda q:f'{st.median(q):.3f}' if q else '—'
    return f'| {ex} | {len(g)} | {len(q)} | {fn(T)} | {fn(L)} |'
case_lines='\n'.join(examples(ex) for ex in ('X04_083','X04_025','X04_036','X04_057','X04_069','X04_143'))
rank=max(crossth,key=lambda t:abs(t[1]-t[2]))
def maxdel(metric):
    return max((abs(float(r['delta'])) for r in rows if r['metric']==metric and r['delta']!=''),default=0)
for path,(size,ns) in snapshot.items():
    assert (path.stat().st_size,path.stat().st_mtime_ns)==(size,ns),f'Input changed: {path.name}'
errors=[r for r in rows if r['verdict']!='PASS']
print('Historical checks',len(rows),'discrepancies',len(errors),Counter(r['metric'] for r in errors).most_common(10))
if errors:
    print(*errors[:3],sep='\n')
    for m in sorted(set(r['metric'] for r in errors)):
        print(m,maxdel(m))
    raise ValueError('resolve historical differences before acceptance')
(O/'audit').mkdir(exist_ok=True,parents=True)
with (O/'audit/check_history.csv').open('w',encoding='utf-8-sig',newline='') as fp:
    w=csv.DictWriter(fp,list(rows[0]),lineterminator='\n')
    w.writeheader()
    w.writerows(rows)
report=f"""# 历史证据独立对照

以同作业、同测点、同窗为键。[逐项检查](check_history.csv)共 {len(rows)} 条，全部在容差内。使用原 Step2 独立保留的状态段、低谷、有效时间、分箱及修订 Z03 明细。此路径检查跨版本实现与计量闭合，不把同一原件重复记成外部验证。复算程序 [historical3.py](../tests/historical3.py) 不导入本阶段主计算模块。

## 长谷与分组

S01 {len(s01)} 次、X04 {len(x04)} 份（包括受限层）分别有 {sum(len(kept[k]) for k in s01)}、{sum(len(kept[k]) for k in x04)} 个主规则长谷，含截断。S01 以旧 nlr/dips 的 fixed、relative 分别核长谷数及持续，另用修订 z12 的 gap050 核合并后有效秒。X04 只采用原 extension/dips 的 kept 标志复算。逐谷核主规则起止、持续、功率及截断。原起点与复算最大偏差 {maxdel('长谷最大绝对差 start_s'):.3g} s。S01 有 {sum(b!=c for a,b,c in crossth)} 次因切换固定与相对规则而改变长谷数，变化较大的 {rank[0]} 为 {rank[1]} 与 {rank[2]} 个。按主体切片分别以 60、120、180 s 断组，逐组复核起止、谷数、起点间隔与谷宽。首尾谷检查与原长谷求交，另核全程替换能量差。

| 探索性导出 | 原长谷数 | 去截断数 | 相邻起点差中位 s | 谷宽中位 s |
|---|---:|---:|---:|---:|
{case_lines}

表中间隔取去截断的剩余谷，包含可能跨组的邻项。时间分辨率限压缩四卡导出，不用这些差反推保存或训练事件。

## N10742981 的过渡段

在 1190 至 1390 s 有 {len(local)} 个整谷。相邻起点 {len(delta)} 对，中位 {med(delta):.6f} s，谷宽中位 {med([length(r) for r in local]):.6f} s，逐谷均值的中位数 {med([f(r,'mean_W') for r in local]):.3f} W。以同组、可分辨且连续的严格规则核出 {cycles_ok} 个完整周期。首末起点间 {last-first:.6f} s，含缺测 {last-first-covered:.6f} s。过渡合计 {from_seconds['trans']:.6f} s，均值 {from_joules['trans']/from_seconds['trans']:.3f} W。若把过渡秒套用高态功率，均值由 {J/covered:.3f} 抬到 {J/covered+bias:.3f} W。合并后重新计算两态功率则均值闭合。1200 至 1380 s 三个实测分钟箱按有效秒得到 {bin_mean:.3f} W，与九间隔范围不同。

按 60 s 断组，作业 N10742981 的密集组自 {('、'.join(f'{v/60:.3f}' for v in focus))} 分钟开始，只有两个外间隔。另一规模 N10742992 仅有 {len(contrast)} 个密集组，起点相隔 {(contrast[1]-contrast[0])/60:.3f} 分钟。外层重复时间没有跨规模保持的充分支持。

## 分箱与旧方案

仅在 {len(main)} 个主层对象的 A 层复核。0 及 30 s 两个起点、60 及 900 s 两个尺度，共核 {sum(count.values())} 个分箱记录，含尾箱，涵盖同一观测的不同切法，不相加为独立样本或电量。原实测箱最大绝对差 {maxdel('分箱实测均值最大绝对差'):.3g} W。逐键复核 H3、Hdip、M0 及原位置、长谷回填与全程常值列。主起点共同支持上的 {len(scored)} 个作业×尺度×方法与修订 Z03 对照，MAE 最大绝对差 {maxdel('实测对照 MAE'):.3g} W。亦逐箱用旧 kWh 和新重构 W 独立复算 MAE。H3 与 Hdip 仅为同窗历史对照。

时标容差 2 微秒，瓦数容差 1e−5 W，累计电量容差 1e−8 kWh，分别覆盖时间串化、分箱尾部差分和累计舍入。计数与集合要求完全一致。这些是数值复算精度，不划定工程容差。
"""
(O/'audit/history_notes.md').write_text(report,encoding='utf-8',newline='\n')
