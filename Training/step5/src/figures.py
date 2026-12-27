"""Research plates for interpretation. All source IDs and axes are indexed."""
from plots import *
from statistics import median
def table(n):return pd.read_csv(O/(n+'.csv'))
J=table('results/jobs').set_index('run_id')
Win=table('results/windows');mask=table('results/meter/masks');mask=mask[mask['mask']=='joint']
All='|'.join(J.index);index=read(O/'figures/atlas_index.csv')
def emit(fig,label,ids,period,unit,scope,source,notes,exception='',src='S01'):
    dest=finish(fig,label)
    index.append(item(label,dest,ids if isinstance(ids,str) else '|'.join(ids),period,scope,unit,source,notes,exception,src))
def ttl(ax,label):ax.set_title(label,loc='left',fontsize=11.7,fontweight='bold',color=ink,pad=10)
def legend(fig,items,y=.84):
    fig.legend([Line2D([0],[0],color=c,lw=3) for c,s in items],[s for c,s in items],loc='center',ncol=len(items),
               bbox_to_anchor=(.5,y),fontsize=10.3,columnspacing=2)
def obs():
    choices=table('results/shape/selection').set_index('test')
    fig=plt.figure(figsize=(15,10.1))
    header(fig,'逐作业读图后的四类代表记录','预先声明的筛选只决定展示案例。每列保留该作业真实时长，短竖线标出区间内的计量缺口。','形态    /    B01')
    legend(fig,[(teal,'CPU 代理 · 分钟'),(blue,'四卡 GPU · 分钟'),(amber,'同通道刻钟均值')],.855)
    ids=[]
    for i,(k,label) in enumerate([('stable_q','刻钟最稳定'),('largest_step3','三分钟台阶最明显'),('opposite','相邻刻钟反向变化最强'),('omit_head','省略启动对首窗影响最大')]):
        z=choices.loc[k];j=z.run_id;ids.append(j);l=.082+.476*(i%2);y=.542-.39*(i//2)
        a=fig.add_axes([l,y+.112,.39,.137]);b=fig.add_axes([l,y,.39,.089],sharex=a)
        ttl(a,f'{label}    {j}  ·  {int(z.nodes)} 台')
        u=Win[Win.run_id==j];end=J.loc[j].span_s/60
        for ax,col,nm,c,lim in [(a,'cpu_W','CPU (W)',teal,(110,325)),(b,'gpu4_W','GPU (W)',blue,(0,3000))]:
            style(ax);ax.set(xlim=(0,end),ylim=lim,ylabel=nm)
            gaps(ax,mask[mask.run_id==j],end);stair(ax,u[u.scale_s==60],col,c,1.1);stair(ax,u[u.scale_s==900],col,amber,2.15)
        a.tick_params(labelbottom=False);b.set_xlabel('共同起点后分钟')
        if i==1:a.axvline(z.at_s/60,lw=1.3,color=red,ls='--')
        if i==2:
            for ax in [a,b]:ax.axvspan(0,30,color='#F5DFB6',alpha=.38,lw=0)
        if i==3:a.axvspan(0,5,color='#F5DFB6',alpha=.38,lw=0)
    footer(fig,'单位均为每节点 W。筛选分母依次为至少两刻钟的 43 次作业、46 次作业、196 对反向变化与 46 次作业。台阶和峰谷未赋予应用事件含义。',.049)
    emit(fig,'B01',ids,'0 to span','W','node means','results/windows.csv, results/shape/selection.csv, results/meter/masks.csv','稳定与大幅台阶并存','短作业不可据此判稳')
def hot():
    h=table('results/meter/host_windows');h=h[(h.scale_s==60)&(h.eligible==1)].merge(table('figures/host_key'),on='host_id')
    L=table('results/shape/hot_minutes');hot=L[L.above360]
    j='N10742981';d=h[h.run_id==j];cols={'H24':red}
    fig=plt.figure(figsize=(14.7,8.4));header(fig,'四台服务器同步运行，功率抬升集中在一台','扩散训练 N10742981，每台部署四卡。上、下轨共享时间轴。右侧统计全样本中超过 360 W 的逐机分钟。','主机    /    B02')
    a=fig.add_axes([.09,.525,.50,.27]);b=fig.add_axes([.09,.19,.50,.25],sharex=a)
    for ax,c,nm in [(a,'cpu_W','CPU 代理 (W)'),(b,'gpu4_W','四卡 GPU (W)')]:
        ax.set(xlim=(0,J.loc[j].span_s/60),ylabel=nm);style(ax)
        for alias,g in sorted(d.groupby('alias'),key=lambda p:p[0]=='H24'):
            stair(ax,g,c,cols.get(alias,'#4E879E'),1.72 if alias=='H24' else 1.15,.93 if alias=='H24' else .66)
    a.set_ylim(178,575);b.set_ylim(0,2850);a.tick_params(labelbottom=False)
    b.set_xlabel('共同起点后分钟')
    ttl(a,'红色为 H24，蓝色为其余三台')
    a.text(.985,.90,'每次上升均有其他主机作同窗对照',transform=a.transAxes,ha='right',color='#445F72',fontsize=9.4)
    c=fig.add_axes([.714,.26,.235,.535]);style(c,'x')
    m=hot.groupby(['alias','run_id']).size()
    c.barh(range(len(m)),m,color=[red if x[0]=='H24' else blue for x in m.index],height=.56)
    for i,v in enumerate(m):c.text(v+.19,i,str(v),va='center',fontsize=11,weight='bold')
    c.set(yticks=range(len(m)),yticklabels=[k+' · '+n for k,n in m.index],xlim=(0,max(m)+1.2),xlabel='逐机完整分钟数')
    c.invert_yaxis();ttl(c,'24 个高位分钟的分布')
    footer(fig,'全样本 17,027 个逐机分钟。阈值改为 300 或 400 W，仍只涉及 H08、H24。筛选线仅用来查异常，无法单独判定硬件故障或后台混部。',.062)
    emit(fig,'B02',sorted(hot.run_id.unique()),'0 to span, 60','W, count','real host means, matched support','results/meter/host_windows.csv, results/shape/hot_minutes.csv, figures/host_key.csv','检查两代号','其他代号仍保留')
def phase():
    D=table('results/shape/phase_profile');Q=table('results/shape/phase_jobs')
    fig=plt.figure(figsize=(14.2,8.1));header(fig,'分钟波动能重复，刻钟影响随节点数变化','首 300 秒后按每次观测的候选滞后折叠，各相位至少三轮。左、中的细线各代表一次作业，右图为均值化该结构的影响。','重复形态    /    B03')
    for i,n in enumerate((1,2)):
        a=fig.add_axes([.077+i*.316,.229,.253,.54]);sel=D[(D.nodes==n)&(D.eligible==True)];style(a)
        a.axhline(0,color=grey,lw=.85);a.set(xlabel='相位分钟',ylim=(-10,26),xlim=(0,max(sel.lag_min)))
        if i==0:a.set_ylabel('相位均值减主体均值 (W/节点)')
        for j,d in sel.groupby('run_id'):a.plot(d.phase_min,d.amplitude_W,color=[teal,blue][i],alpha=.72,lw=1.22)
        ttl(a,f'{n} 台  ·  {sel.run_id.nunique()} 次  ·  '+('候选周期 82–83 分钟' if i==0 else '候选周期 42 分钟'))
    a=fig.add_axes([.72,.229,.224,.54]);style(a,'x')
    for i,z in enumerate(Q.itertuples()):
        c=teal if z.nodes==1 else blue
        a.plot([z.q_abs_change_W,z.q_max_change_W],[i,i],lw=1.45,color=c);a.scatter(z.q_abs_change_W,i,color=c,s=30)
        a.scatter(z.q_max_change_W,i,edgecolor=c,facecolor='white',s=30)
    a.set(yticks=range(len(Q)),yticklabels=Q.run_id,xlim=(0,6.05),xlabel='刻钟绝对变化 (W/节点)');a.invert_yaxis()
    ttl(a,'实心为加权平均，空心为最大值')
    footer(fig,'完整刻钟按有效秒加权。相位均值回归同一作业的主体均值后，有效期净电量守恒。候选周期来自事后检索，不能用作事前输入。',.065)
    emit(fig,'B03',list(Q.run_id),'300 to last complete minute','W/node','1–2 node SD','results/shape/phase_profile.csv, results/shape/phase_jobs.csv','两机长节律对刻钟影响更大','未提供应用阶段标记')
def scales():
    A=table('results/factors/grids');A=A[A.nodes!='all'].copy();A['n']=A.nodes.astype(int)
    fig=plt.figure(figsize=(14,7.7));header(fig,'同样是每机四卡，扩容和业务差异要分开看','左图的纵线覆盖同档作业均值的最小值到最大值。右图将每次作业的节点均值乘物理节点数再作组内平均。','对照    /    B04')
    legend(fig,[(teal,'Llama-2 70B LoRA · 21 次'),(blue,'Stable Diffusion v2 · 25 次')],.834)
    for i in range(2):
        ax=fig.add_axes([.09+i*.47,.205,.382,.53]);style(ax)
        for b,c,dx in [('LoRA',teal,-.09),('SD',blue,.09)]:
            d=A[A.business==b].sort_values('n');x=np.log2(d.n.values)+dx
            if i==0:
                ax.vlines(x,d.minimum_W,d.maximum_W,color=c,lw=1.8)
                ax.scatter(x,d.mean_W,color=c,s=60,zorder=3,edgecolors='white',linewidth=.7)
                for a,p,t in zip(x,d.maximum_W,d.jobs):ax.text(a,p+1.5,str(int(t)),ha='center',color=c,fontsize=9.3)
            else:ax.bar(x+(2*dx),d.group_mean_kW,width=.48,color=c)
        ax.set(xticks=range(5),xticklabels=[str(2**k) for k in range(5)],xlabel='参与物理节点数',ylabel=['CPU 代理 (W/节点)','CPU 代理合计 (kW/作业)'][i])
        ttl(ax,['每节点均值和组内极差，标注为作业数','同作业内各节点的同步合计'][i])
        if i==0:ax.set_ylim(222,280)
    footer(fig,'单节点只有扩散训练。业务、模型、卸载与数据流同时变化。扩容对照不能推出同机只使用部分卡的效应，也不能比较等工作量的完工时间。',.053)
    emit(fig,'B04',All,'full valid','W/node, kW/job','business × node count','results/jobs.csv, results/factors/grids.csv','均值与合计分开','1 机无 LoRA')
def linked():
    P=table('results/factors/quarter_pairs')
    fig=plt.figure(figsize=(14.5,7.75));header(fig,'GPU 功率差距大，CPU 功率差距也大吗？','同业务、同规模、同相对刻钟的 685 对作业窗口。每点使用两次作业各自的有效时间，同一作业可出现多次。','功率关联    /    B05')
    A=fig.add_axes([.092,.21,.445,.56]);style(A)
    for b,c in [('SD',blue),('LoRA',teal)]:
        d=P[P.business==b]
        A.scatter(abs(d.gpu4_diff_W),abs(d.cpu_diff_W),s=14,color=c,alpha=.45,edgecolor='none')
    A.set(xlabel='每节点四卡 GPU 绝对差 (W)',ylabel='每节点 CPU 代理绝对差 (W)')
    A.axvspan(0,50,color=grey,alpha=.13,lw=0);ttl(A,'蓝色为扩散训练，绿色为 LoRA')
    B=fig.add_axes([.651,.21,.296,.56]);style(B)
    for i,(k,j,t) in enumerate([('N10742993','N10742994',900),('N10742983','N10742988',0)]):
        r=P[(P.left==k)&(P.right==j)&(P.start_s==t)].iloc[0]
        x=abs(r.gpu4_diff_W);y=abs(r.cpu_diff_W)
        A.scatter(x,y,s=115,facecolors='none',edgecolors=red,lw=1.4);A.annotate(str(i+1),(x,y),xytext=(6,6),textcoords='offset points',color=red,weight='bold')
        for pos,(w,c) in enumerate([(x,blue),(y,teal)]):
            B.bar(i+(pos-.5)*.30,w,color=c,width=.27)
            B.text(i+(pos-.5)*.30,w+6,f'{w:.2f}',color=c,ha='center',fontsize=10.6,weight='bold')
    B.set(xticks=[0,1],xticklabels=['1   993、994\n第 2 刻钟','2   983、988\n第 1 刻钟'],ylim=(0,375),ylabel='绝对差 (W)')
    ttl(B,'两组反例，蓝为四卡，绿为 CPU')
    footer(fig,'作业编号省略共同前缀 N10742。554 对四卡绝对差不超过 50 W，右图第 2 组是其中 CPU 差最大的案例。四卡功率仅用作事后诊断。',.057)
    emit(fig,'B05',All,'same relative 900','W','mean node','results/factors/quarter_pairs.csv','两方向反例','非独立配对，禁作估计输入')
def examples():
    P=table('results/predictions');summ=table('results/gains');pair=table('results/pairs')
    Z=summ[(summ.scheme=='prior')&(summ.period=='q15')&(summ.axis=='all')&(summ.support_set=='native')].set_index('comparison')
    decisions=[('C0','C1','增加业务信息'),('C1','C3B300','按业务另估首 5 分钟'),('C1','C2N','增加作业节点数'),('C0','C3P300','业务未知，另估首 5 分钟')]
    plotted=[]
    for i,(a,b,title) in enumerate(decisions):
        n=f'C0{i+1}';key=a+'-vs-'+b;v=Z.loc[key]
        fig=plt.figure(figsize=(14.7,7.8))
        header(fig,title+'，哪些作业改善或退化最多','严格先结束，同一批有直接历史的 '+str(v.paired_jobs)+' 次作业。偏差为预测减观测。上图为节点均摊代理，下图沿用相同的完整刻钟。','配对复核    /    '+n)
        legend(fig,[(ink,'观测'),(blue,a),(amber,b)],.844)
        ids=[]
        for col,j in enumerate([v.best_job,v.worst_job]):
            data=P[(P.run_id==j)&(P.scheme=='prior')&(P.scale_s==900)]
            z=pair[(pair.run_id==j)&(pair.scheme=='prior')&(pair.period=='q15')&(pair.support_set=='native')&(pair.comparison==key)].iloc[0]
            ids.append(j);u=J.loc[j];t=.08+.476*col
            up=fig.add_axes([t,.474,.395,.241]);low=fig.add_axes([t,.174,.395,.205],sharex=up)
            ttl(up,f'{j}   ·   {u.business}  {u.hosts*4} 卡      MAE  {z.A_W:.2f} → {z.B_W:.2f} W')
            for ax in [up,low]:style(ax)
            for ix,m,c in [(0,a,blue),(1,b,amber)]:
                d=data[data.method==m].sort_values('start_s').copy()
                xpos=np.arange(len(d))
                if ix==0:up.stairs(d.observed_W.to_numpy(),np.arange(len(d)+1),color=ink,lw=2.55,baseline=None)
                up.stairs(d.predicted_W.to_numpy(),np.arange(len(d)+1),color=c,lw=2.05,baseline=None)
                low.bar(xpos+.5+(ix-.5)*.32,d.error_W,width=.315,color=c)
            up.set(ylabel='功率 (W/节点)',ylim=(215,281),xlim=(0,len(d)));up.tick_params(labelbottom=False)
            low.axhline(0,color=ink,lw=.85);low.set(ylabel='偏差 (W/节点)',ylim=(-30,30),xlabel='共同观测起点后分钟')
            ticks=np.arange(0,len(d)+1,max(1,int(np.ceil(len(d)/9))))
            low.set_xticks(ticks,labels=[str(15*u) for u in ticks])
            plotted.append(dict(figure_id=n,comparison=key,extreme='best' if not col else 'worst',run_id=j,quarters=len(d),gain_W=z.gain_W,
                                input_A=a,input_B=b,support='native',scheme='prior',reference='results/pairs.csv'))
        footer(fig,f'左图改善 {v.best_gain_W:.2f} W，右图退化 {-v.worst_gain_W:.2f} W。共同比较中改善 {int(v.wins)} 次、持平 {int(v.ties)} 次、退化 {int(v.losses)} 次。仅一个完整刻钟时不推断后续阶段。',.052)
        emit(fig,n,ids,'0 through last complete 900','W/node','prior native, same eligible windows','results/pairs.csv, results/predictions.csv, figures/examples.csv',title+'，最佳与最不利',v.worst_job)
    put('figures/examples.csv',plotted)
def outcome():
    P=table('results/gains')
    data=P[(P.period=='q15')&(P.support_set=='native')&(P.axis=='all')]
    fig=plt.figure(figsize=(15,8.25))
    header(fig,'问清业务最有用，细分节点规模的收益不稳定','每点为同批作业中简单方案的 MAE 减扩展方案的 MAE，正值代表改善。括号标记共同作业数，各列分母独立。','输入收益    /    C05')
    order=['prior','prior_disjoint','leave','disjoint','size','prior_size']
    lab=['先结束','先结束且无重合','整组留一','主机无重合','留出整档','先结束且留档']
    for i,(cmp,title) in enumerate([('C0-vs-C1','增加业务'),('C1-vs-C3B300','增加 5 分钟首段'),('C1-vs-C2N','增加作业节点数')]):
        X=data[data.comparison==cmp].set_index('scheme')
        a=fig.add_axes([.135+.284*i,.193,.246,.559])
        ttl(a,title);style(a,'x');a.axvline(0,color=ink,lw=1.05)
        for t,x in enumerate(order):
            r=X.loc[x]
            if not r.paired_jobs:a.text(.28,t,'无同档支持',color=grey,va='center',fontsize=10);continue
            v=r.gain_W;c=teal if v>=0 else red
            a.plot([0,v],[t,t],color=c,lw=3.2)
            a.scatter(v,t,marker='o',color=c,s=44,zorder=3)
            a.text(max(0,v)+.27,t,f'{v:+.2f}  ({int(r.paired_jobs)})',color=c,fontsize=10.5,va='center')
        a.set(xlim=(-1.7,8.95),ylim=(5.5,-.5),yticks=range(6),yticklabels=lab if i==0 else ['']*6,
            xlabel='刻钟 MAE 改善 (W/节点)',xticks=[0,2,4,6,8])
    footer(fig,'每次作业内按有效秒加权，跨作业等权。先结束不保证当时能读到记录。主机隔离以源代号为准。节点档指作业所占的物理服务器数。',.061)
    emit(fig,'C05',All,'native 900','W/node','paired job macro','results/gains.csv, results/pairs.csv','比较增加字段的收益和范围','留档后无同档历史')
    fig=plt.figure(figsize=(14,7.7));header(fig,'是否分段，取决于业务和计划时域','对比业务常值与 5 分钟首段修正。只用严格先结束的同业务记录。点在零线右侧表示误差减小。','启动敏感性    /    C06')
    A=table('results/sensitivity/anchors');A=A[(A.scheme=='prior')&(A.model=='C3B300')].set_index(['business','period'])
    for i,(label,desc,c) in enumerate([('LoRA','Llama-2 70B LoRA',teal),('SD','Stable Diffusion v2',blue)]):
        ax=fig.add_axes([.142+.426*i,.20,.368,.55]);ttl(ax,desc);style(ax,'x');ax.axvline(0,color=ink,lw=.9)
        for yy,p in enumerate(['first','later','q15','minute','hour','full']):
            v=A.loc[(label,p)];x=v.gain_W
            if v.common==0:ax.text(.2,yy,'无支持',va='center',color=grey);continue
            ax.plot([0,x],[yy,yy],lw=4,color=c if x>0 else red)
            ax.scatter(x,yy,s=43,color=c if x>0 else red,zorder=4)
            ax.text(max(0,x)+.16,yy,f'{x:+.2f}  ({int(v.common)})',color=c if x>0 else red,va='center',fontsize=10.2)
        ax.set(yticks=range(6),yticklabels=['首个刻钟','后续刻钟','全部刻钟','完整分钟','完整小时','全程均值'] if not i else ['']*6,ylim=(5.5,-.5),
          xlim=(-2,max(A.gain_W)+2.35),xlabel='MAE 改善 (W/节点)')
    footer(fig,'括号为共同作业数。首段从采集共同起点计，尚未证实等于应用开工。完整小时只覆盖较长作业，不能用该子集代表全体。',.059)
    emit(fig,'C06',All,'first 900, later, 60, 900, 3600, full','W/node','prior native','results/sensitivity/anchors.csv','不同业务的首段收益','优先查首段对齐')
def tolerance():
    G=table('results/gains');G=G[(G.scheme=='prior')&(G.period=='q15')&(G.support_set=='native')&(G.axis=='all')].set_index('comparison')
    fig=plt.figure(figsize=(14.6,8.1))
    header(fig,'容限会改变方案的选择','纵轴为作业刻钟 MAE 不超过所示容限的比例。只比较直接命中同一批作业的两种候选。各容限仅供情景比较。','容限    /    C07')
    legend(fig,[(blue,'简单候选'),(amber,'扩展候选')],.833)
    for i,k in enumerate(['C0-vs-C1','C1-vs-C3B300','C1-vs-C2N']):
        r=G.loc[k];ax=fig.add_axes([.082+i*.308,.217,.25,.505]);style(ax)
        ttl(ax,k.replace('-vs-',' → ')+f'    {r.paired_jobs} 次')
        t=[2,5,10,15,20]
        for c,x in [(blue,'simpler'),(amber,'richer')]:
            y=[100*r[f'{x}_pass_{n}']/r.paired_jobs for n in t]
            ax.plot(t,y,marker='o' if c==blue else 's',lw=2.05,ms=6,alpha=.94,color=c,markerfacecolor=c if c==blue else 'white',mew=1.45)
        ax.set(ylim=(-3,103),xticks=t,yticks=[0,20,40,60,80,100],ylabel='占比 (%)' if i==0 else '',xlabel='容限 (W/节点)')
    footer(fig,'先结束口径。点间连线仅用于阅读。每次作业取有效秒加权的全部完整刻钟绝对偏差均值，若要求每个刻钟都不超限，见 results/tolerance.csv 中的另一列。',.061)
    emit(fig,'C07',All,'native 900','percentage','prior paired native','results/gains.csv, results/tolerance.csv','按容限观察取舍','不同候选对的共同支持不同')
if __name__=='__main__':
    obs();hot();phase();scales();linked();examples();outcome();tolerance()
    put('figures/index.csv',index)
    print('figures',len(index))
