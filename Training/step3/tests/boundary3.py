"""P08. Offline tests of observation boundaries, shapes, wave integrals and prefix locking.
Only files under OUT/audit are written. Run from Training/step3 with
python -B tests/boundary3.py --repo ../.. --out .
"""
import os,sys,math,csv,json,argparse
from pathlib import Path
from types import SimpleNamespace as NS
from collections import defaultdict
for key in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[key]='1'
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import numpy as np
import traces as tr
import curves as cv
import diagnostics as dg

SEED=20261225
rows=[]
notes=[]
def check(case,metric,ref,val,unit='个',tol=0,way='独立构造真值',source='SYNTH',n=1,task='P08'):
    a,b=float(ref),float(val)
    d=b-a
    ok=math.isfinite(d) and abs(d)<=tol
    rows.append(dict(task=task,source=source,key=case,metric=metric,
        domain='合成隔离' if source=='SYNTH' else '替换试验，仅内存',
        unit=unit,weight='单项' if n==1 else f'集合 {n} 项',
        method=way,reference=a,computed=b,delta=d,tolerance=tol,
        basis='布尔与计数精确' if tol==0 else '双精度分段求差累计及端点浮差',
        verdict='PASS' if ok else 'FAIL',evidence='audit/boundary_notes.md'))
    if not ok:print('FAIL',case,metric,a,b,d,flush=True)

def signal(t,p,s01=False):
    t=np.array(t,float);p=np.broadcast_to(p,len(t))
    return dict(source='S01' if s01 else 'X04',run_id='SYNTH_082'),[(t,np.repeat((p/4.)[:,None],4,axis=1),True)]

def extracted(x):
    state=tr.getlow(x,'main')
    groups=tr.packs(x,state)
    items=defaultdict(list)
    fn=cv.fit(x,state,groups,lambda key,**kw:items[key].append(kw))
    return state,groups,items,fn

def contrast():
    t=np.arange(0.,1801.)
    rng=np.random.default_rng(SEED)
    cases=[('constant',np.full_like(t,1900.)),('white',1900.+rng.normal(0,25,len(t))),('step',np.where(t<900,1600.,2400.))]
    for name,y in cases:
        x=tr.Trace(*signal(t,y))
        a,g,o,models=extracted(x)
        check(name,'无完整低谷链',0,len(g.chains))
        check(name,'不填方波及随机周期',0,len({'M2','M3','M2L'}&set(models)))
        check(name,'无虚构 T 或相位',0,sum(('T_s' in r or 'phi_s' in r) for r in o['parameters']))
        s=dg.spectrum(y[:-1],1.)
        case=tr.shape(x,g)['shape']
        if name=='constant':
            check(name,'恒值拒绝谱峰',1,s.get('reason')=='恒定')
            check(name,'常值电量守恒',1900.*1800,x.J[-1],'J',1e-7)
        else:
            check(name,'即使有谱峰仍不确诊周期',1,'peak_period_s' in s and 'M2' not in models)
        if name=='step':check(name,'检出阶段变化',1,case=='阶段变化')
        notes.append(f"| {name} | {case} | {s.get('peak_period_s','无')} | {len(g.chains)} |")
    u=np.arange(1200.)
    alias=np.sin(2*math.pi*.9*u)
    slow=-np.sin(2*math.pi*.1*u)
    check('alias','0.9 和 0.1 Hz 在 1 Hz 栅格不可辨',0,np.max(abs(alias-slow)),'相对幅值',2e-11,'三角恒等式')
    check('alias','等距采样表观周期',10,dg.spectrum(alias,1.)['peak_period_s'],'s',1e-7)
    check('grid','与采样同频的振荡坍缩为常量',1,dg.spectrum(np.cos(2*np.pi*u),1.).get('reason')=='恒定')
    waveform=30*np.sin(2*np.pi*u/40)+100*np.sin(2*np.pi*u/20)
    f=dg.spectrum(waveform,1.,40)
    check('harmonic','二倍频为最强谱峰',20,f['peak_period_s'],'s',1e-7)
    check('harmonic','自相关在真周期强于半周期',1,f['acf_base']>f['acf_half'])
    check('harmonic','直接比较整周期平移复现',0,np.max(abs(waveform[:-40]-waveform[40:])),'W',1e-8)
    # A below-threshold short pulse is intentionally missed by the 5 s rule.
    t=np.arange(0,901,.5)
    y=np.where((t>=335)&(t<=338),400.,2600.)
    x=tr.Trace(*signal(t,y,True))
    check('short','固定五秒未过门槛',0,len(tr.getlow(x,'main').i))
    a=tr.getlow(x,'local70')
    check('short','局部两倍间隔找到一谷',1,len(a.i))
    check('short','局部低态包含两侧半秒过渡',4,x.e[a.j[0]]-x.e[a.i[0]],'s',1e-9)
    y=np.where((t>=335)&(t<=342),1550.,2600.)
    x=tr.Trace(*signal(t,y,True))
    check('high_floor','谷底高于固定阈值仍可识别',1,len(tr.getlow(x,'local70').i))
    # First 4 valid low onsets define 3 adjacent periods; a terminal censored dip cannot be a fifth anchor.
    t=np.arange(0.,205.5,.5)
    y=np.full_like(t,2000.)
    for a in (20,60,100,140,198):
        y[(t>=a)&(t<=a+8)]=300.
    x=tr.Trace(*signal(t,y));r,g,o,m=extracted(x)
    check('end','末尾被裁观察谷仍保留记录',5,len(r.i))
    check('end','可计算相邻间隔',3,int(g.pairs.sum()))
    check('end','完整起点而非谷总数',4,len(g.s))
    check('end','不把首个低谷锚点当作高相位',28,m['M2'].p.phi,'s',1e-8)
    # A gap removes observed time and prevents adjacent dip pairing.
    t=np.arange(0.,901.)
    y=np.full_like(t,2600.)
    y[((t>=310)&(t<=320))|((t>=340)&(t<=350))|((t>=420)&(t<=450))]=500.
    keep=~(((t>326)&(t<332))|((t>430)&(t<436)))
    x=tr.Trace(*signal(t[keep],y[keep],True))
    r,g,o,m=extracted(x)
    check('gap','两处六秒缺测',888,x.sec,'s',1e-7)
    check('gap','低态断成两段',4,len(r.i))
    check('gap','相邻低谷不跨缺口成周期',0,int(g.pairs.sum()))
    check('gap','缺口无积分',0,x.sums(430,436)[1],'J',1e-7)
    check('gap','缺口前后实测线性积分',np.trapezoid(y,t)-6*(2600+500),x.J[-1],'J',1e-7)
    mn,q=cv.arrangement(x,'A',0)
    check('gap','整刻钟覆盖达标但不成套',1,q.sel['native'].sum())
    check('gap','分钟门槛剔除共同刻钟',0,q.sel['common'].sum())
    # Fractional coverage and single-bin calculations.
    for T,n in [(900,1),(899.98,0)]:
        points=np.unique(np.r_[np.arange(0,T),T])
        xx=tr.Trace(*signal(points,2570.))
        mm,qq=cv.arrangement(xx,'A',0)
        check(f'quarter{T}','严格整刻钟数',n,qq.sel['common'].sum())
        check(f'quarter{T}','共同分钟数',15*n,mm.sel['common'].sum())
        check(f'quarter{T}','尾部段数',1-n,qq.sel['tail'].sum())
    check('zero','零有效秒均值标缺失',1,np.isnan(tr.avg(0,0)))
    check('zero','空有效权重分位数标缺失',1,np.isnan(tr.wq(np.ones(2),np.zeros(2),.5)))
    one=cv.metrics(np.array([1715.]),np.array([1700.]),np.array([900.]))
    check('single','单箱绝对差',15,one['error_mae_W'],'W',1e-9)
    check('single','单箱幅差恒为零不验证变化',0,one['swing_error_W'],'W',1e-9)
    check('single','单箱电量含单位转换',15/4000,one['energy_bias_kWh'],'kWh',1e-12)
    mix=cv.metrics(np.array([100.,300.]),np.array([200.,250.]),np.array([5.,10.]))
    check('cancel','异号抵消',0,mix['energy_bias_kWh'],'kWh',1e-12)
    check('cancel','逐箱绝对差不抵消',1000/3.6e6,mix['abs_bin_kWh'],'kWh',1e-12)
    check('cancel','有效秒加权',1000/15,mix['error_mae_W'],'W',1e-9)
    # Clipped endpoints are interpolated, not assigned the mean of a whole interval.
    x=tr.Trace(*signal(np.arange(100.),1000.+np.arange(100.)*2.5))
    res=dg.stats(x,11.3,39.6,tr.getlow(x,'main'))
    check('cut','部分线性段内插',1000+2.5*25.45,res['actual_W'],'W',1e-8)
    for k in ('up','down','three'):
        check('cut',k+' 裁边闭合',0,res[k+'_J_error'],'J',1e-7)

def high_intervals(p,lo,hi):
    for k in range(math.floor((lo-p.phi)/p.T)-1,math.ceil((hi-p.phi)/p.T)+1):
        a=p.phi+k*p.T
        yield a,a+p.D*p.T
def direct(p,a,b,high=None):
    # Enumerate each high rectangle and its actual intersection. No modulo primitive.
    if b<=a:return 0.
    if high is None:high=high_intervals(p,a,b)
    hi=math.fsum(max(0,min(y,b)-max(x,a)) for x,y in high)
    return p.PH*hi+p.PL*(b-a-hi)
def square_check():
    edges=np.array([0.,.1,2.313,21.917,39.12,59.372,100.107,204.821,901.087])
    for phi in (-12.125,0.,16.4):
        for duty in (0.,.367,1.):
            p=NS(T=21.917,D=duty,phi=phi,PL=358.,PH=2320.)
            y=np.diff(cv.square(edges,p))
            ref=[direct(p,a,b) for a,b in zip(edges,edges[1:])]
            check('square','φ=%g D=%g 非整数周期及末端裁边'%(phi,duty),0,np.max(abs(y-ref)),'J',1e-6,'逐个矩形求交',n=len(y))

def artificial():
    t=np.arange(0.,7500.5,.5)
    power=np.full(len(t),2400.)
    for j,l in enumerate(range(80,7500,945)):
        pos=l
        for i,T in enumerate((20.5,22,19.5,23.5,22.5,21)):
            power[(t>=pos)&(t<=pos+6+(i+j)%4)]=320.+30*j
            pos+=T
    valid=~(((t>2510)&(t<2514))|((t>3913)&(t<3918)))
    return signal(t[valid],power[valid])

def draw_high(c,p,seed,horizon):
    # Two independent scalar streams, one for each side of the phase.
    pre=np.random.default_rng(seed);post=np.random.default_rng(seed+100)
    cur=p.phi;out=[]
    while cur>0:
        k=pre.integers(0,len(c.T));cur-=c.T[k]
        out.append((cur,cur+c.H[k]))
    cur=p.phi
    while cur<horizon:
        k=post.integers(0,len(c.T))
        out.append((cur,cur+c.H[k]));cur+=c.T[k]
    return out

def reference_m4(episodes,cut,a,b):
    base=episodes[0]['base_W']
    spans=[(r['start_s'],r['end_s'],r) for r in episodes]
    starts=np.array([u for u,v,r in spans])
    T=np.median(np.diff(starts));width=min(T,np.median([v-u for u,v,r in spans]))
    l=starts[-1]
    while l<cut:l+=T
    while l<b:
        spans.append((l,l+width,episodes[-1]))
        l+=T
    total=0;cursor=a
    for l,h,r in spans:
        u=max(l,a);v=min(h,b)
        if v<=u:continue
        total+=base*(u-cursor)
        m=NS(PL=r['PL_W'],PH=r['PH_W'],T=r['T_s'],D=r['D'],phi=r['phi_s']+l-r['start_s'])
        total+=direct(m,u,v)
        cursor=v
    return total+base*(b-cursor)

def stochastic():
    desc,data=artificial();x=tr.Trace(desc,data)
    b=tr.Trace(desc,data,x.end/2)
    r,q,o,models=extracted(b)
    check('changing','独立构造的密集段',4,len(q.chains))
    check('changing','每段六个谷对应五个周期',5,len(q.chains[0].T))
    check('changing','第一组时距变化',0,np.max(abs(q.chains[0].T-[20.5,22,19.5,23.5,22.5])),'s',1e-8)
    check('changing','第一组谷宽变化',0,np.max(abs(q.chains[0].L-[6,7,8,9,6])),'s',1e-8)
    check('changing','中位周期',22,models['M2'].p.T,'s',1e-9)
    check('changing','M4 与共享版本均存在',1,'M4share' in models and 'M4' in models)
    _,p,c,seed=models['M3'].F
    horizons=np.unique(np.r_[np.arange(0.,7500,170.375),2480,2508.25,2512,2514,3750.11,3915,7499.987,7500])
    gaps=[(2510.,2514.),(3913.,3918.)]
    def masked(fn):
        vals=[]
        for l,h in zip(horizons,horizons[1:]):
            val=fn(l,h)
            for a,z in gaps:
                if min(z,h)>max(a,l):
                    val-=fn(max(l,a),min(h,z))
            vals.append(val)
        return np.array(vals)
    for j in range(20):
        A=cv.drawn(c,p,seed+j,7500)[0]
        B=cv.drawn(c,p,seed+j,22000)[0]
        gamma=draw_high(c,p,seed+j,7500.)
        ref=masked(lambda a,z:direct(p,a,z,gamma))
        val=np.diff(cv.exposed(x,A)(horizons))
        check(f'M3-{j:02d}','按种子逐周期积分，含缺测与尾段',0,max(abs(ref-val)),'J',2e-6,
              '标量重抽同一行 T 和 tH，穷举高态交集',n=len(val))
        check(f'M3-{j:02d}','延长终点后原前缀不变',0,max(abs(B(horizons)-A(horizons))),'J',2e-6,
              '同种子不同生成长度',n=len(horizons))
    for key,z in models.items():
        if key=='M3':continue
        F=cv.exposed(x,z.F)
        val=np.diff(F(horizons))
        direct_sum=masked(lambda l,h:z.F(h)-z.F(l))
        check(key,'显式扣缺与掩码原函数',0,max(abs(direct_sum-val)),'J',2e-6,'独立列举两段缺失交集',n=len(val))
        if key.startswith('M4'):
            stage=[e for e in o['phase_rules'] if e['method']==key]
            check(key,'外层重复间隔',945,stage[-1]['outer_T'],'s',1e-8)
            ref=masked(lambda l,h:reference_m4(stage,b.end,l,h))
            check(key,'多阶段前后逐段与交叠积分一致',0,max(abs(ref-val)),'J',2e-6,'按输出分段参数独立枚举全部外层与内层矩形',n=len(val))
        elif z.p is not None:
            ref=masked(lambda l,h:direct(z.p,l,h))
            check(key,'四参固定相位交集积分一致',0,max(abs(ref-val)),'J',2e-6,'按参数枚举各高态与窗交叠',n=len(val))
    # Fewer than three outer intervals: keep the baseline throughout unseen time.
    short=tr.Trace(desc,data,2800.)
    *_,info,fns=extracted(short)
    bl=next(d['base_W'] for d in info['parameters'] if d['method']=='M4')
    check('M4','仅两个外间隔，后段回落主体',bl,(fns['M4'].F(7000)-fns['M4'].F(3000))/4000,'W',1e-8)

def bsignature(desc,streams):
    x=tr.Trace(desc,streams)
    cut=x.end*.5
    b=tr.Trace(desc,streams,cut)
    m,g,info,models=extracted(b)
    p=tr.getlow(x,'main')
    full=tr.packs(x,p)
    pred={};curve={};draw={};param=[]
    def add(table,**kw):
        if table in ('parameters','phase_rules') and kw['protocol']=='B':
            param.append(kw)
        if table=='windows' and kw['protocol']=='B':
            key=(kw['method'],kw['origin_s'],kw['scale_s'],kw['bin_start_s'],kw['bin_end_s'])
            curve[key]=kw['reconstructed_W']
        if table=='sim_windows' and '-B-' in kw['support_id']:
            draw[kw['support_id'],kw['start_s'],kw['seed']]=kw['reconstructed_W']
    cv.compare(x,p,full,b,m,g,add)
    # Direct comparison includes instants that do not coincide with any scoring bin.
    points=np.linspace(cut,x.end,81)
    for name,md in models.items():
        if name=='M3':
            _,z,c,seed=md.F
            for j in range(20):
                fn=cv.drawn(c,z,seed+j,x.end)[0]
                pred[name,j]=np.diff(fn(points))
        else:
            pred[name,0]=np.diff(md.F(points))
    param.extend([dict(threshold=m.th,interval=b.dt,min_width=m.floor,
                       shape=tr.shape(b,g),coverage=b.sec,end=b.end)])
    expr=json.dumps(param,sort_keys=True,default=lambda o:o.item())
    return NS(param=expr,nparam=len(param),pred=pred,curve=curve,draw=draw,mu=x.mu,cut=cut,methods=list(models),pre=b.end,start=x.test_start)

def mutation(desc,streams):
    a=bsignature(desc,streams)
    changed=[]
    for t,v,g in streams:
        z=v.copy()
        # Meter stream origins, cadence and missingness are fixed. Only post-cut positive readings change.
        if g:
            mask=t>a.cut
            z[mask]=62.+np.arange(np.sum(mask))[:,None]%17
        changed.append((t,z,g))
    other=dict(desc)
    if 'mean' in desc:other['mean']=-99999.
    if 'curve' in desc:
        other['curve']=desc['curve'].copy()
        idx=streams[0][0]>a.cut
        other['curve'][idx,1:]=changed[0][1][idx]
    b=bsignature(other,changed)
    src=desc['source'] if not desc['run_id'].startswith('SYNTH') else 'SYNTH'
    rid=desc['run_id']
    check(rid,'干预确实改变全窗均值',1,abs(a.mu-b.mu)>1,source=src,way='固定时标仅替换后半功率')
    check(rid,'切点两侧无跨界插值',1,a.pre<=a.cut<=a.start,source=src,way='逐流支持起止界')
    check(rid,'全部估参、阈值、阶段和形态一致',1,a.param==b.param,source=src,n=a.nparam,way='含无资格方案的规范化序列逐字比较')
    row=[]
    for key,unit,tol,z,y in [('同一前缀顺推量','J',1e-8,a.pred,b.pred),('评分箱重构值','W',1e-8,a.curve,b.curve),
                              ('逐种子模拟分箱','W',1e-8,a.draw,b.draw)]:
        check(rid,key+'索引一致',1,set(z)==set(y),source=src,n=len(z))
        if not z:
            row.append(0)
            continue
        err=np.max([np.max(np.abs(z[k]-y[k])) for k in z])
        check(rid,key,0,err,unit,tol,'固定分母和时间坐标，逐键最大绝对差',source=src,n=len(z))
        row.append(len(z))
    return f"| {rid} | {a.pre:.6f} / {a.cut:.6f} / {a.start:.6f} | {a.mu:.3f} / {b.mu:.3f} | {', '.join(a.methods)} | {' / '.join(map(str,row))} |"

def actual(root):
    out=[]
    examples=['N10742981','X04_083','X04_010']
    for d in tr.catalogue(root):
        if d['run_id'] not in examples:continue
        data=tr.rawdata(d,root)
        if d['run_id']=='X04_010':
            xx=tr.Trace(d,data);cut=xx.end/2
            b=tr.Trace(d,data,cut);m=tr.getlow(b,'main')
            post,_=cv.heldout(xx,m,lambda *a,**k:None)
            t=data[0][0];start=min(t[t>=cut]);mn,q=cv.arrangement(post,'B',0)
            first=np.flatnonzero(mn.after)[0]
            check('X04_010','首个切点后分钟按首个有据采样裁边',mn.h[first]-start,mn.w[first],'s',1e-7,
                  '导出点搜索，不把跨切点间隔当成有效',source='X04')
            check('X04_010','受切点影响的首个刻钟未通过成套门槛',0,q.sel['common'][np.flatnonzero(q.after)[0]],source='X04')
        out.append(mutation(d,data))
    check('real','实际样本替换数',len(examples),len(out),way='按键核对')
    return out

def threshold_and_gap():
    t=np.round(np.arange(0,700.01,.1),2)
    y=np.full_like(t,2600.)
    y[(t>=360)&(t<=372)]=500.
    # Remove 3 samples: the 0.4-s interval is invalid but shorter than the merge sensitivity bound.
    keep=~((t>366)&(t<366.4))
    x=tr.Trace(*signal(t[keep],y[keep],True))
    r=tr.getlow(x,'main')
    p=tr.packs(x,r)
    table=defaultdict(list)
    dg.measures(x,r,p,lambda table_id,**kw:table[table_id].append(kw),True)
    check('short_gap','严格分列两段',2,len(r.i))
    check('short_gap','短缺测不进入完整周期',0,int(p.pairs.sum()))
    check('short_gap','敏感性并为一段',1,table['detection'][0]['merged_n'])
    check('short_gap','合并不补秒',11.6,table['bridges'][0]['valid_s'],'s',1e-8)
    check('short_gap','合并不补能量',500*11.6/3.6e6,table['bridges'][0]['energy_kWh'],'kWh',1e-10)
    # A sampled return above the threshold must never be bridged.
    y[(t>=366)&(t<=366.4)]=2600.
    x=tr.Trace(*signal(t,y,True))
    r=tr.getlow(x,'main')
    p=tr.packs(x,r)
    tab=defaultdict(list)
    dg.measures(x,r,p,lambda k,**kw:tab[k].append(kw),True)
    check('short_gap','短高态不可合并',0,tab['detection'][0]['bridge_n'])
    # Use an isolated all-missing minute, not an all-invalid run.
    t=np.arange(0.,1801.)
    good=(t<=600)|(t>=660)
    x=tr.Trace(*signal(t[good],np.full(int(good.sum()),1600.)))
    mn,q=cv.arrangement(x,'A',0)
    check('zero','完整缺测分钟有效秒',0,mn.w[10],'s',1e-10)
    check('zero','无功率值且未计入任何分母',1,np.isnan(mn.actual[10]) and not any(mask[10] for mask in mn.sel.values()))
    # Resolution threshold: a five-second valley meets but a four-second valley fails.
    t=np.arange(0.,901.)
    y=np.where(((t>=330)&(t<=335))|((t>=390)&(t<=394)),200.,2800.)
    z=tr.Trace(*signal(t,y,True))
    r=tr.getlow(z,'main')
    check('threshold','恰好 5 秒纳入，4 秒不纳入',1,len(r.i))
    check('threshold','纳入谷起点',330,z.e[r.i[0]],'s',1e-9)

def write_outputs(out,mutations):
    audit=out/'audit'
    audit.mkdir(parents=True,exist_ok=True)
    with (audit/'check_boundary.csv').open('w',encoding='utf-8-sig',newline='') as fp:
        w=csv.DictWriter(fp,list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    bad=[r for r in rows if r['verdict']=='FAIL']
    summary=f"""# P08　边界、伪周期与后半替换检查

[逐项结果](check_boundary.csv)共 {len(rows)} 条，其中 {len(rows)-len(bad)} 条通过，{len(bad)} 条未通过。所有 SYNTH 记录与替换试验均排除在实测研究分母之外。测试调用生产模块的公开计算入口，另以独立构造、精确交集或干预前后的一致性为参照，不读阶段分析结果作真值。

## 负对照与边界

|独立信号|识别形态|最强候选谱峰时距（s）|合格低谷链|
|---|---|---:|---:|
{chr(10).join(notes)}

恒定、独立噪声和单阶跃每秒取样，运行跨度 1800 s。噪声服从均值 1900 W、标准差 25 W 的正态分布，随机种子 {SEED}。阶跃只切换一次。即便得到非空主谱峰，也不单凭谱峰认定周期。规则采样正好与振荡同频时，可见读数退化为恒定值。以 1 Hz 取正弦样本，0.9 Hz 的序列与反向 0.1 Hz 逐点相同，10 秒表观周期不能辨出真实频率。已知 40 秒基频叠加更强的二倍频，最强谱峰在 20 秒，自相关在 40 秒更强。

独立脉冲检查固定 5 秒边界、低谷仍高于 1400 W、短深谷及末端截断。长缺口按两个 6 秒段核时长及能量。短缺口在 0.1 秒采样中移去三个点，暴露 0.4 秒空隙，合并仅算敏感性，明确核对有效秒和电量。短暂真实回升不可合并。另查 899.98 秒与单个完整 900 秒箱、全缺分钟与零分母、异号误差、部分线性段裁边。单箱可核绝对差，不能验证时序变化。

## 独立积分

- 固定方波以 21.917 秒非整数周期、3 个起始相位和 3 个占空比逐个枚举高态区间，覆盖全低、全高、负相位、非整周期末尾，不调用待测的模运算积分公式求参照。
- 构造外间距 945 秒、每组 6 谷的变周期信号，谷宽 6 至 9 秒。4 组落在前半段，两处缺测分别跨前、后半测试窗。按同一随机种子逐个抽取完整周期行，向前与向后分别生成高态矩形，再与各窗求交，另行扣除两处缺失。M3 每条随机路径均与实际生成函数对比，20 次全部保留，生成终点从 7500 延长至 22000 秒再次核查原范围。种子基数 {SEED} 加测试键数字乘 1000，每次递增 1，向后流另加 100。
- M4 独立读取锁定的分段参数，显式铺开每个可见段及向后重复段，分别验证分组估计和共享估计。外层仅有两个间隔时检查后段回落主体。模型曲线的有效域积分另同原曲线逐段扣缺交叉核对。该检查验证积分与实现逻辑，不把人工构造的周期当作业务机理。

## 后半观测干预

|测试键|估参终点 / 评审切点 / 后段首个共同采样时标（s）|全窗均功率原值 / 干预后（W）|锁定可用表达|顺推路径 / 重构箱 / 逐模拟箱|
|---|---|---|---|---:|
{chr(10).join(mutations)}

替换仅在内存完成，作业原始文件不变。保持时间戳、缺测及估参片段，严格晚于切点的每卡 GPU 数值改为索引模 17 加 62 W。保留 CPU 覆盖掩码，不以该干预构造实测样本。另把可供查询的历史均值改成异常哨兵值。逐键比较 B 的全部方法资格、前半阈值、形态与分组参数、相同 81 个时点构成的 80 个积分段、正式比较入口返回的所有重构箱与逐条模拟箱。后半实测值和误差允许变化。X04_010 单独核查跨界线性段确已剔除。实际对照来自 Step1 缓存与 Step2 的 X04 导出，读取口径同本次主研究。

## 复现与容差

在 Training/step3 运行 `python -B tests/boundary3.py --repo ../.. --out .`。可将输出指向空目录。固定 Python、NumPy、Pandas 与 SciPy 版本后再作字节核验。计数与布尔要求完全相同。读数与时间的数值检查详见各行 tolerance，方波及分段能量差容许最多 2×10⁻⁶ J，用于累计双精度运算和端点相减的舍入，不代表传感器精度或工程容差。无可比分母则检查缺失标志，绝不以零功率代替。
"""
    (audit/'boundary_notes.md').write_text(summary,encoding='utf-8')
    print('boundary',len(rows),'failures',len(bad),flush=True)
    if bad:raise RuntimeError(bad[:2])

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--repo',type=Path,default=Path(__file__).resolve().parents[3])
    p.add_argument('--out',type=Path,default=Path(__file__).resolve().parents[1])
    a=p.parse_args()
    contrast()
    threshold_and_gap()
    square_check()
    stochastic()
    tests=[mutation(*artificial())]
    tests.extend(actual(a.repo.resolve()))
    write_outputs(a.out.resolve(),tests)
if __name__=='__main__':main()
