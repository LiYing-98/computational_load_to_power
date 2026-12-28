"""Independent time-domain reference, re-creating the two synthetic M0 schedules."""
from rvlib import *
import copy
a=paths();b=a.work/'base';out=a.out/'results';examples=a.out/'examples'
fr={r['configuration']:r for r in rows(b/'parameters/frozen.csv')}
templates={(r['representative'],int(r['start_s'])):D(r['level_W4'])for r in rows(b/'parameters/templates.csv')}
plan=load(b/'examples/calendar/shift_1800.json')
assert len(plan['jobs'])==2 and all(x['configuration']=='SD-02'and x['gpu_mode']=='blocks' and x['age_s']==0 and x['cpu_mode']=='C1'and x['scenario']['model']=='M0' and x['scenario']['Rp_W']==200 for x in plan['jobs'])
assert len({x['host'] for x in plan['deployments']})==4 and all(sorted(d['active'])==[0,1,2,3] for d in plan['deployments'])
for j in plan['jobs']:
    assert sum(d['job']==j['job'] and d['start_s']==j['start_s']and d['end_s']==j['end_s']for d in plan['deployments'])==2
lo,hi,cap=[plan[n]for n in ('start_s','end_s','budget_W')]
times=sorted(set([lo,hi]+[i for j in plan['jobs']for i in range(j['start_s'],j['end_s']+1,300)]))
all_events=[];limits=[];checks=[];trace=[]
for rp in (200,220):
    x=copy.deepcopy(plan)
    for j in x['jobs']:j['scenario']['Rp_W']=rp
    dump(examples/f'shift_{rp}.json',x)
    events=[]
    for l,r in zip(times,times[1:]):
        jobpowers=[];n=0
        for j in x['jobs']:
            if not j['start_s']<=l<j['end_s']:
                jobpowers.append(D(0));continue
            age=l-j['start_s'];z=fr[j['configuration']];m=int(z['job_nodes']);n+=m
            jobpowers.append(m*(templates[j['representative'],age//300*300]+D(z['Cp_W'])+rp))
        power=sum(jobpowers)
        events.append(dict(Rp_W=rp,start_s=l,end_s=r,hosts=n,A_W=jobpowers[0],B_W=jobpowers[1],N_W=power,
            K_W=power-rp*n,over=power>cap,over_s=(r-l)if power>cap else 0,N_kWh=power*(r-l)/3600000))
    all_events.extend(events)
save(out/'shift_events.csv',all_events)
# Also create a three-block limit reference from raw W4. No comparison uses historical clipped labels.
example=load(a.kit/'cases/G13.json');j,=example['jobs'];fee=j['scenario'];assert fee['model']=='M1'
limit=D(j['gpu_limit']['configured_W']);cp=D(fr[j['configuration']]['Cp_W'])
blocks=[]
for i in (0,300,600):
    raw=templates[j['representative'],i];used=min(raw,4*limit)
    def node(g):return cp+D(fee['a_W'])+(1+D(str(fee['b'])))*g
    blocks.append(dict(job=j['job'],rep=j['representative'],start_s=i,end_s=i+300,limit_W=limit,raw_W4=raw,used_W4=used,
        raw_card_W=raw/4,used_card_W=used/4,raw_N_W=node(raw),used_N_W=node(used),delta_G_kWh=(used-raw)/12000,delta_N_kWh=(node(used)-node(raw))/12000))
save(out/'cap_blocks.csv',blocks)
# Observation and event graphs precede numerical interpretation.
import matplotlib as mpl
mpl.use('Agg')
from matplotlib import pyplot as plt,font_manager as fm
import warnings
font=next(x for x in ['Microsoft YaHei','Noto Sans CJK SC','PingFang SC','SimHei','Source Han Sans CN']if x in {i.name for i in fm.fontManager.ttflist})
mpl.rcParams.update({'font.family':font,'axes.unicode_minus':False,'axes.spines.top':False,'axes.spines.right':False,'axes.spines.left':False,'axes.spines.bottom':False,'axes.axisbelow':True,'font.size':11,'text.color':'#132e49','xtick.major.size':0,'ytick.major.size':0})
navy,cyan,orange='#1d4670','#007b79','#c44926'
def submit(fig,n):
    (a.out/'figures').mkdir(exist_ok=True,parents=True)
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter('always')
        fig.savefig(a.out/'figures'/(n+'.png'),dpi=155);plt.close(fig)
        missing=[str(m.message) for m in w if 'Glyph' in str(m.message)]
        assert not missing,missing
        trace.append(dict(file=n+'.png',font=font,missing_glyph_warnings=len(missing)))
def decorate(fig,heading,subtitle,footer):
    fig.subplots_adjust(left=.09,right=.955,top=.735,bottom=.19,wspace=.26)
    fig.text(.065,.915,heading,size=18,weight='bold');fig.text(.065,.85,subtitle,color='#486073')
    fig.text(.065,.045,footer,size=9,color='#486073')
    for ax in fig.axes:ax.grid(axis='y',color='#dbe6ea')
fig,ax=plt.subplots(1,2,figsize=(13,5.6))
decorate(fig,'单卡限值  |  整个刻钟的均值掩盖了第三块','SD-01，单台四卡，N10742937 前三个 300 秒块。只对固定日程作条件截断。','来源  NLR 项目档案及 Step7 templates，按 W4 除四，取采用值后再乘四。G13 为合成配置，未实施硬件调功。')
for ix,z in enumerate(ax):
    for k,color,ls in [('raw',navy,'-'),('used',cyan,'--')]:
        q=[float(r[k+('_W4' if ix else '_card_W')])for r in blocks]
        z.stairs(q,[0,5,10,15],baseline=None,lw=3 if k=='raw'else 2,color=color,ls=ls,label='原预测' if k=='raw'else '显式限功')
    z.axhline(float(limit)*(4 if ix else 1),ls=':',color=orange,label='上限',lw=1.7)
    z.set_xticks([0,5,10,15]);z.set_xlabel('作业相对时间（分钟）');z.set_ylabel('四卡合计（W/台）' if ix else '平均单卡（W/卡）')
    z.legend(loc='lower right',frameon=False)
    z.set_ylim(450*(4 if ix else 1),665*(4 if ix else 1))
    z.text(12.5,q[2]-13*(4 if ix else 1),f'{q[2]:.0f}',color=cyan,ha='center',va='center')
submit(fig,'card_cap')
fig,ax=plt.subplots(1,2,figsize=(13,5.9))
decorate(fig,'错峰半小时  |  同一批作业的事件曲线与刻钟边界','两份双机 SD-02，每份 65 分钟，最多四台同时在运。右图放大两份作业重叠的时段。','来源  Step7 shift_1800 与 NLR 派生模板。固定作业相位，M0 仅改变每台差额 Rp。竖虚线为自然刻钟，时间从当地零点起。')
for i,z in enumerate(ax):
    for rp,color in [(200,navy),(220,cyan)]:
        ev=[r for r in all_events if r['Rp_W']==rp]
        z.stairs([float(r['N_W']/1000)for r in ev],[t/60 for t in times],baseline=None,color=color,lw=2,label=f'Rp = {rp} W/台')
    for t in range(lo,hi+1,900):z.axvline(t/60,color='#c5d4dc',ls='--',lw=.9,zorder=0)
    z.axhline(cap/1000,color=orange,ls=':',lw=2,label='11.5 kW 批限')
    z.set_xlim(*[(0,180),(31,69)][i]);z.set_ylim(*[(-.3,13),(9.1,12.25)][i])
    z.set_xlabel('当地时刻（分钟）');z.set_ylabel('整批条件 N（kW）')
ax[0].legend(frameon=False,loc='center right');submit(fig,'shift_detail')
cards=rows(out/'card_screen.csv')
fig,ax=plt.subplots(1,2,figsize=(13.4,5.8))
decorate(fig,'逐卡筛查  |  短时最大值和作业均值分开看','46 次作业，共 1,196 条作业与卡通道组合。每点一条记录，按短时最大值是否超过规格参考着色。','来源  NLR，Step1 nlr/windows.csv。按采样区间时间统计，未经限值裁剪。通道跨作业复用，700 W 参考线不代表实际执行上限。')
for z,k,label in zip(ax,['mean_W','p95_W'],['记录均值','记录 P95']):
    for flag,col in [('False',navy),('True',orange)]:
        pts=[(float(r[k]),float(r['max_W']))for r in cards if r['max_W_above700']==flag]
        z.scatter(*zip(*pts),s=12,c=col,alpha=.52,linewidths=0)
    z.axhline(700,color=orange,ls='--');z.axvline(700,color='#8fa6b6',ls=':')
    z.set_xlabel(label+'（W/卡）');z.set_ylabel('区间最大值（W/卡）')
submit(fig,'card_stats');save(a.out/'audit/new_graph_fonts.csv',trace)
# Primary exact event calculation. Independently check every legal start on a one-second prefix grid.
land=[]
for rp in [200,220]:
    events=[r for r in all_events if r['Rp_W']==rp]
    def energy(u):return sum(v['N_W']*max(0,min(v['end_s'],u+900)-max(v['start_s'],u))for v in events)
    prefix=[D(0)]
    for t in range(lo,hi):
        p=D(0)
        for j in plan['jobs']:
            if j['start_s']<=t<j['end_s']:
                count=sum(y['job']==j['job']and y['start_s']<=t<y['end_s'] for y in plan['deployments'])
                raw=templates[j['representative'],((t-j['start_s'])//300)*300]
                p+=count*(raw+D(fr[j['configuration']]['Cp_W'])+rp)
        prefix.append(prefix[-1]+p)
    e=sum(z['N_kWh']for z in events);d=sum(z['over_s']for z in events)
    assert abs(prefix[-1]/3600000-e)<D('1e-40')
    peak=max(z['N_W']for z in events)
    for z in events:
        if z['N_W']==peak:checks.append(dict(Rp_W=rp,scale='event',start_s=z['start_s'],end_s=z['end_s'],max_W=peak,fit=peak<=cap,event_over_s=d,plan_kWh=e,candidates=len(events),independent_W=max(prefix[i+1]-prefix[i]for i in range(hi-lo))))
    if rp==200:land.append(dict(id='shift_200_event_over_s',unit='s',n_jobs=2,value=d,evidence='results/shift_events.csv',key='Rp_W=200 SUM(over_s)'))
    for scale in ['fixed','sliding']:
        starts=range(lo,hi-899,900)if scale=='fixed'else sorted({j for i in times for j in [i,i-900]if lo<=j<=hi-900})
        v={k:energy(k)/900 for k in starts};h=max(v.values())
        alt=max((prefix[i+900]-prefix[i])/900 for i in range(0,hi-lo-899,900 if scale=='fixed'else 1))
        assert h==alt
        for u,pw in v.items():
            limits.append(dict(Rp_W=rp,scale=scale,start_s=u,end_s=u+900,avg_W=pw,limit_W=cap,fit=pw<=cap,is_peak=pw==h))
            if pw==h:checks.append(dict(Rp_W=rp,scale=scale,start_s=u,end_s=u+900,max_W=pw,fit=pw<=cap,event_over_s=d,plan_kWh=e,candidates=len(v),independent_W=alt))
        land.append(dict(id=f'shift_{rp}_{scale}',unit='W',n_jobs=2,value=h,evidence='results/shift_windows.csv',key=f'Rp_W={rp}, scale={scale} MAX(avg_W)'))
save(out/'shift_windows.csv',limits);save(out/'shift_peaks.csv',checks);save(a.out/'audit/shift_landmarks.csv',land)
print(*[(r['Rp_W'],r['scale'],r['start_s'],r['end_s'],round(r['max_W'],5),r['event_over_s'],round(r['plan_kWh'],5))for r in checks],sep='\n')
