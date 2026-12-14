"""A/B publication figures. Counts and intervals from the frozen tables."""
from common import *
os.environ['MPLCONFIGDIR']=str(R/'.runtime/charttest')
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
plt.rcParams.update({'font.family':['Microsoft YaHei','DejaVu Sans'],'axes.unicode_minus':False,'font.size':10,'axes.spines.top':False,'axes.spines.right':False,'axes.edgecolor':'#cfd8de','text.color':'#152f48','axes.labelcolor':'#203346','xtick.color':'#355363','ytick.color':'#355363','svg.hashsalt':'CPU_step2'})
c=['#126687','#008775','#ba5221']
wfile=A/'window_power.parquet';d=pd.read_parquet(wfile)
m=d[d.is_primary&d.eligible_pair]
data=[m[m.family==f] for f in FAMS]
names=['在线定时','有限请求','离线批量']
ticks=[f'{s}  ·  {len(g):,}' for s,g in zip(names,data)]
index=[]
def panels(n=2,h=5.3):
    fig,axes=plt.subplots(1,n,figsize=(12,h),squeeze=False)
    fig.subplots_adjust(top=.74,bottom=.21,wspace=.31,left=.08,right=.97)
    for a in axes.flat:
        a.grid(axis='y',alpha=.2);a.set_axisbelow(True);a.tick_params(length=0,pad=6)
    return fig,axes[0]
def done(fig,key,title,sub,foot,src,axes,select='is_primary and eligible_pair',n=len(m),wt='run',bins='',kind='cohort',sess=3):
    folder=R/'figures'/('measurement' if key[0]=='A' else 'states');folder.mkdir(exist_ok=True)
    fig.text(.04,.91,title,size=17,weight='bold')
    fig.text(.04,.842,'NLR v2  /  Kestrel · 双路 EPYC 9554 平台资料  /  RAPL 顶层代理  /  '+sub,fontsize=10.3,color='#496070')
    fig.text(.04,.052,foot,color='#4d5a68',fontsize=9.5)
    paths=[folder/(key+'.'+ext) for ext in ['png','svg']]
    for p in paths:fig.savefig(p,dpi=225,metadata={'Date':None} if p.suffix=='.svg' else {})
    plt.close(fig)
    rel=lambda p:p.relative_to(R).as_posix()
    index.append(dict(figure_id=key,title=title,png=rel(paths[0]),svg=rel(paths[1]),script='scripts/charts_ab.py',script_sha256=sha(__file__),source=';'.join(map(rel,src)),source_sha256=';'.join(map(sha,src)),run_ids='see selection and source tables',selection=select,axes=axes,weighting=wt,n_runs=n,n_sessions=sess,n_bins=bins,case_type=kind,label_status='proxy_only'))
def dots(ax,k,scale=1,lab='',fmt='.2f'):
    rng=np.random.default_rng(20261214)
    for j,g in enumerate(data):
        y=g[k].values*scale
        ax.scatter(j+rng.uniform(-.25,.25,len(y)),y,alpha=.28,color=c[j],s=7)
        ax.plot([j-.29,j+.29],[np.median(y)]*2,color='#0e2636',lw=2)
        ax.text(j,.974,format(np.median(y),fmt),ha='center',va='top',transform=ax.get_xaxis_transform(),fontsize=11,weight='bold',color=c[j])
    ax.set_xticks(range(3),ticks,fontsize=9);ax.set_ylabel(lab);ax.margins(y=.22,x=.14)
sub='主窗 · 2,424 次运行等权 · 每种模式 1 个会话'
fig,(a,b)=panels()
dots(a,'cpu_W',lab='两个顶层通道之和 (W)')
dots(b,'socket_diff_W',lab='顶层通道 0 减通道 1 (W)')
b.axhline(0,color='#516a7e',lw=1,ls='--')
done(fig,'B01_levels','主窗平均功率集中，两个顶层通道有差异',sub,'散点为每次运行共同有效时长内的均值，横线和数字为中位数。在线定时取内部 180 s，另两组取执行窗。通道序号未核实为具体插槽。',[wfile],'mode vs CPU W and top0-top1 W')
fig,(a,b)=panels()
for j,k in enumerate(['cpu0_W','cpu1_W']):
    vals=[g[k] for g in data]
    a.boxplot(vals,positions=np.arange(3)+(j-.5)*.32,widths=.25,patch_artist=True,boxprops={'facecolor':c[j],'alpha':.75},medianprops={'color':'white'},flierprops={'markersize':2})
    a.plot([],color=c[j],lw=7,label=f'通道 {j}')
a.legend(frameon=False,ncol=2,loc='upper left')
a.set_xticks(range(3),ticks,fontsize=9);a.set_ylabel('原始顶层通道均值 (W)');a.margins(y=.18)
u=A/'upstream_reproduction.csv';up=pd.read_csv(u)
for j,f in enumerate(FAMS):
    inc=up[up.family==f].rebuilt_core_W
    b.scatter(np.full(len(inc),j)+np.random.default_rng(j).uniform(-.22,.22,len(inc)),inc,s=7,color=c[j],alpha=.3)
    b.text(j,.95,f'{inc.median():.3f} W',ha='center',transform=b.get_xaxis_transform(),weight='bold')
b.set_xticks(range(3),[f'{s} · {sum(up.family==f):,}' for f,s in zip(FAMS,names)])
b.set_ylabel('官方四列中两列 core 合计 (W，非线性轴)');b.set_yscale('symlog',linthresh=.05);b.margins(y=.19)
done(fig,'A02_domains','顶层双通道保留，core 仅用于核对上游求和','左侧 2,424 个有效主窗，右侧 2,426 份官方曲线 · 运行等权','右侧数字为按官方窗口和插值重算的 core 中位数。字段可能嵌套，即使增量很小也不加到代理量上。两侧窗口定义不同。',[wfile,u],'mode vs channel mean W and official core sum W','left paired primary, right all official',len(up))
fig,(a,b)=panels()
dots(a,'cpu_share',100,'CPU 代理 / (CPU 代理 + 4 卡功率) (%)')
dots(b,'cpu_gpu_ratio',100,'CPU 代理 / 4 卡功率 (%)')
done(fig,'B02_shares','CPU 代理在两项合计中的份额约为一成',sub,'按共同时间计算每窗的比值，横线和数字为运行中位数。NVML 按四块设备合计。未计入其余节点负荷，不能解释为整机份额。',[wfile],'mode vs P/(P+G) % and P/G %')
fig,(a,b)=panels()
con=B/'state_contrasts.csv';s=pd.read_csv(con).dropna(subset=['ref_W']).set_index('family')
for j,f in enumerate(['rate','finite']):
    r=s.loc[f]
    a.plot([0,1],[r.ref_W,r.active_mean_W],lw=2.5,marker='o',ms=8,color=c[j],label=names[j])
    for i,v in enumerate([r.ref_W,r.active_mean_W]):a.text(i,v+2,f'{v:.2f}',ha='center',color=c[j],weight='bold')
    b.errorbar(r.difference_W,j,xerr=[[r.difference_W-r.spread_p10_W],[r.spread_p90_W-r.difference_W]],fmt='o',color=c[j],capsize=5,lw=2)
    b.text(r.difference_W,j+.14,f'+{r.difference_W:.2f} W',ha='center',color=c[j],weight='bold')
a.set_xticks([0,1],['启动等待 · 各 1 窗','运行主窗 · 200 / 1,024 次']);a.set_ylim(206,251);a.set_xlim(-.25,1.25);a.set_ylabel('CPU 代理均值 (W)');a.legend(loc='lower right',frameon=False)
b.set_yticks([0,1],names[:2]);b.set_ylim(-.45,1.52);b.set_xlim(0,24);b.set_xlabel('主窗减该会话启动均值 (W)')
done(fig,'B03_events','两个在线作业的运行均值均高于各自启动等待期','启动等待与主窗 · 2 次启动，1,224 次运行等权','误差线为运行差值 P10–P90。启动等待包括服务加载，无法代表空闲。无同主机系统待机、加载后待机或压力实测，离线无启动标记。',[con],'state means and differences W','matched startup contrasts only',1224,sess=2)
fig,(a,)=panels(1,4.8)
hist=B/'historical_comparison.csv';v=pd.read_csv(hist).set_index('family').loc[['ML.ENERGY V3 historical',*FAMS]]
bars=a.barh([3,2,1,0],100*v.run_cv,color=['#718295',*c],height=.55)
a.set_yticks([3,2,1,0],['ML.ENERGY  ·  274',*ticks]);fig.subplots_adjust(left=.20)
a.bar_label(bars,fmt='%.2f%%',padding=5);a.set_xlim(0,4.4);a.set_xlabel('跨运行标准差 / 运行均值 (%)')
done(fig,'B04_history','两套代理量都呈窄幅分布，覆盖条件不同','ML.ENERGY V3 稳态 274 次与 NLR 推理主窗 2,424 次 · 运行等权','历史域为编号 0+2，NLR 为顶层 0+1。主机、协议、模型和并发分布均不同。仅并列展示各自 CV，不能换算瓦数或比较计量精度。',[hist],'source vs run CV %','all historical proxy and eligible primary',2698,sess='3 NLR, unknown historical')
fig,(a,b)=panels()
qfile=A/'channel_quality.csv';q=pd.read_csv(qfile).drop_duplicates(['family','stream'])
for j,f in enumerate(FAMS):
    y=q[q.family==f]
    for k,r in enumerate(y.itertuples()):
        a.plot([1000*r.dt_p10_s,1000*r.dt_p99_s],[j*2+k]*2,color=c[j],lw=2)
        a.scatter(r.dt_p50_s*1000,j*2+k,color=c[j],s=35)
a.set_yticks(range(6),[s+' · '+d for s in names for d in ['CPU','GPU']]);a.set_xlabel('采样间隔 (ms)   P10 — 中位数 — P99');a.invert_yaxis()
for j,g in enumerate(data):
    y=np.sort(100*g.coverage);b.step(y,np.arange(1,len(y)+1)/len(y),where='post',color=c[j],label=ticks[j])
b.set_ylabel('累计运行比例');b.set_xlabel('主窗共同覆盖率 (%)');b.legend(frameon=False,loc='upper left')
fig.subplots_adjust(left=.125)
done(fig,'A03_clock','传感器轮询间隔约 100 ms，少量区间缺测',sub,'左侧为每会话实际间隔的分位数。超过中位间隔三倍的区间单独标记。右侧只计算真实共同支持，无插值补洞。',[wfile,qfile],'ms percentiles and ECDF of joint coverage %','all session logs and paired primary',bins=int(q.rows.sum()))
fig,(a,b)=panels()
covfile=B/'state_coverage.csv';cov=pd.read_csv(covfile)
for j,f in enumerate(FAMS):
    g=data[j]
    count=sum(pd.read_parquet(A/'run_master.parquet',columns=['family']).family==f)
    a.plot(range(3),[count,len(g),int(g.coverage_100.sum())],color=c[j],marker='o',label=names[j])
    for i,vv in enumerate([count,len(g),int(g.coverage_100.sum())]):a.text(i,vv+33,str(vv),ha='center',color=c[j])
a.set_xticks(range(3),['有调用记录','主窗覆盖 ≥95%','主窗覆盖 100%']);a.set_ylim(0,1400);a.set_ylabel('运行数');a.legend(ncol=3,frameon=False,loc='center',fontsize=9)
keys=['startup','steady_candidate','inference_active','system_idle','loaded_idle','cpu_stress','drain']
table=cov.pivot(index='state',columns='family',values='n_windows').loc[keys,list(FAMS)].values
b.imshow(np.log1p(table),cmap='Blues',aspect='auto')
for ix,val in np.ndenumerate(table):b.text(ix[1],ix[0],str(val) if val else '—',ha='center',va='center',color='white' if val>=100 else '#193954')
b.grid(False);b.set_xticks(range(3),names);b.set_yticks(range(len(keys)),['启动等待','候选稳态','执行窗','系统空闲','加载后空闲','压力','排空'])
done(fig,'A01_coverage','三份会话日志覆盖 2,426 次推理调用','三台主机 · 左为运行数，右为独立事件或主窗数','有限请求有两次缺少 vLLM 结果，仅保留外层记录。横线代表缺少独立状态证据，不能填成零功率。启动在会话内只计一次。',[wfile,covfile,A/'run_master.parquet'],'run counts, state by mode window counts','all invocations, primary, startup',2426,'counts')
for name in ['states','measurement']:
    csv(pd.DataFrame([r for r in index if name+'/' in r['png']]),R/'figures'/name/'figure_index.csv')
print(len(index),'charts')
