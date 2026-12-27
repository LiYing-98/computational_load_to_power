"""Consistent native figures. Time is real elapsed time, not normalized progress."""
from common import *
import os
os.environ['MPLCONFIGDIR']=str(O/'.runtime/mpl')
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib as mpl
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
from matplotlib.font_manager import FontProperties,fontManager
from matplotlib.ticker import MaxNLocator
import numpy as np,pandas as pd
from PIL import Image
font=Path(os.environ.get('STEP5_FONT','C:/Windows/Fonts/msyh.ttc'))
if font.is_file():
    fontManager.addfont(str(font))
    family=FontProperties(fname=str(font)).get_name()
else:family='Noto Sans CJK SC'
mpl.rcParams.update({'font.family':['DejaVu Sans',family],'font.size':10,'axes.spines.top':False,'axes.spines.right':False,
 'axes.spines.left':False,'axes.edgecolor':'#B7C8D5','axes.grid':False,'text.color':'#132D45','axes.labelcolor':'#29465E',
 'xtick.color':'#456074','ytick.color':'#456074','axes.unicode_minus':False,'xtick.major.size':0,'ytick.major.size':0,
 'axes.facecolor':'white','figure.facecolor':'white','savefig.facecolor':'white','axes.axisbelow':True,'legend.frameon':False,
 'legend.fontsize':10,'xtick.labelsize':9,'ytick.labelsize':9,'lines.solid_capstyle':'butt','lines.linewidth':1.35,
 'path.simplify':False,'timezone':'UTC'})
ink='#122E49';teal='#007F78';blue='#2964A1';amber='#D87920';red='#B84635';grey='#7690A3';grid='#DCE6EE';purple='#675899'
def header(fig,title,subtitle,tag='训练 CPU',small=False):
    fig.text(.048,.956,title,ha='left',va='center',fontsize=17 if not small else 15.2,weight='bold',color=ink)
    fig.text(.953,.956,tag,ha='right',va='center',fontsize=11.5,weight='bold',color=teal)
    fig.text(.048,.911,subtitle,ha='left',va='center',fontsize=10.8,color='#38546B')
    fig.add_artist(Line2D([.048,.953],[.888,.888],transform=fig.transFigure,color=grid,lw=1))
def footer(fig,s,y=.026):fig.text(.048,y,s,ha='left',va='center',fontsize=9.7,color='#3B566E')
def style(ax,axis='y'):ax.grid(axis=axis,color=grid,linewidth=.65);ax.tick_params(pad=4)
def finish(fig,n,dpi=138):
    dest=root('figures/'+n+'.png')
    fig.savefig(dest,dpi=dpi,metadata={'Software':'Training_step5'})
    plt.close(fig)
    with Image.open(dest) as im:
        im.thumbnail((1110,930)); im.convert('RGB').save(root('.runtime/view/'+n+'.png'))
    return 'figures/'+n+'.png'
def item(name,path,jobs,span,scope,unit,key,obs,contra='',src='S01'):
    return dict(figure_id=name,path=path,source_id=src,run_ids=jobs,interval_s=span,scope=scope,unit=unit,
        data_keys=key,observation=obs,counterexample=contra)
def gaps(ax,g,lim,unit=60):
    occ=0
    for z in g.itertuples():
        x=z.start_us/1e6/unit
        if x>occ and occ<lim:ax.axvspan(occ,min(x,lim),color='#C6D2DE',alpha=.55,lw=0)
        occ=z.end_us/1e6/unit
    # Mark the beginning of every sub-bin gap without widening it in time.
    xs=g.start_us.to_numpy()[1:]/1e6/unit
    xs=xs[xs<=lim]
    ax.vlines(xs,.01,.046,transform=ax.get_xaxis_transform(),color='#7F8FA4',lw=.65)
def stair(ax,df,col,color,lw,alpha=1):
    f=df[df.eligible==1]
    if not len(f):return
    x=np.column_stack([f.start_s,f.end_s,np.full(len(f),np.nan)]).ravel()/60
    y=np.column_stack([f[col],f[col],np.full(len(f),np.nan)]).ravel()
    if len(f)>1:
        ok=np.isclose(f.end_s.values[:-1],f.start_s.values[1:])
        y[2:-1:3]=np.where(ok,f[col].values[1:],np.nan)
        x[2:-1:3]=np.where(ok,f.end_s.values[:-1]/60,np.nan)
    ax.plot(x,y,color=color,lw=lw,alpha=alpha)
def atlas(J,Wins,M):
    idx=[];mapping=[]
    for i,((task,n),runs) in enumerate(J.groupby(['business','hosts'],sort=True),1):
        task_label='Llama-2 70B · LoRA' if task=='LoRA' else 'Stable Diffusion v2'
        title=f'{task_label}　｜　{n} 台服务器，{4*n} 张 H100'
        name='A%02d'%i
        fig=plt.figure(figsize=(16.8,12.3))
        header(fig,title,'每节点均摊，横轴为共同起点后分钟。各作业左为全程，右为首 6 分钟放大。实线宽段为 15 分钟有效均值。',f'S01    /    {name}')
        for x,col,lab in [(.697,teal,'CPU 分钟'),(.792,blue,'GPU 分钟'),(.885,amber,'刻钟')]:
            fig.add_artist(Line2D([x,x+.019],[.912,.912],transform=fig.transFigure,color=col,lw=2.8));fig.text(x+.024,.912,lab,va='center',fontsize=10)
        for slot,z in enumerate(runs.sort_values('run_id').itertuples()):
            j=z.run_id
            w=Wins[Wins.run_id==j]
            g=M[M.run_id==j];m=w[w.scale_s==60];q=w[w.scale_s==900];end=z.span_s/60
            r,c=divmod(slot,2);left=.069+c*.464;top=.829-r*.265
            fig.text(left,top+.020,j,fontsize=12,color=ink,weight='bold')
            fig.text(left+.099,top+.020,f'{end:.2f} 分钟   /   {q.eligible.sum():d} 个完整刻钟',fontsize=9.8,color='#4D677D')
            fig.text(left+.328,top+.020,'首 6 分钟',fontsize=9.6,color='#4D677D')
            for k,(col,color,lim,yticks,lab) in enumerate([('cpu_W',teal,(105,323),[120,200,280],'CPU 代理'),('gpu4_W',blue,(0,2860),[400,1400,2400],'四卡 GPU')]):
                for zoom in (False,True):
                    bottom=top-.075-k*.090
                    ax=fig.add_axes([left+(.326 if zoom else 0),bottom,.083 if zoom else .307,.075])
                    if zoom:ax.set_facecolor('#F2F7FA')
                    xmax=6 if zoom else end
                    style(ax);ax.set(xlim=(0,xmax),ylim=lim,yticks=yticks)
                    if zoom:ax.set_yticklabels([]);ax.set_xticks([0,2,4,6])
                    else:
                        ax.set_ylabel(lab+'\nW',fontsize=8.8,rotation=0,labelpad=18,va='center')
                        ax.xaxis.set_major_locator(MaxNLocator(7,steps=[1,2,2.5,5,10]))
                        gaps(ax,g,end)
                    if k==0:ax.tick_params(labelbottom=False)
                    stair(ax,m,col,color,1.25 if zoom else 1.12)
                    if not zoom:
                        stair(ax,q,col,amber,2.25,.92)
                        tail=m[m.eligible==0]
                        if len(tail):ax.axvspan(float(tail.start_s.min())/60,end,color='#ABBECF',alpha=.45,lw=0)
            mapping.append(dict(figure_id=name,run_id=j,slot=slot+1,business=task,nodes=n,span_s=z.span_s,first_source_row=m.source_rows.iloc[0],
               last_source_row=m.source_rows.iloc[-1],support='results/meter/masks.csv:joint',table='results/windows.csv',time='0 to observed end, zoom 0-360 s',
               minute_rows=int(m.eligible.sum()),quarter_rows=int(q.eligible.sum())))
        if len(runs)<6:
            x=.54;y=.35
            fig.text(x,y,'读图口径',fontsize=12,color=ink,weight='bold')
            for k,l in enumerate(['两路顶层 RAPL 合计按作业节点数平均，未核实全封装。','下图为同一有效时段每节点的四卡功率。','共同观测起点与真实开工的偏移未知。']):
                fig.text(x,y-.029*(k+1),l,fontsize=10,color='#48647B')
        footer(fig,'灰色短标记为缺口后重新有效的时点，尾段浅灰不补值。分钟与刻钟仅画覆盖达 95% 的完整窗。每张图内 CPU、GPU 各自同尺度。来源为 DOE/NLR/ALLIANCE。')
        p=finish(fig,'atlas/'+name)
        idx.append(item(name,p,'|'.join(runs.run_id),'0 to span, inset 0–360','node_mean','W CPU and W4','results/windows.csv, results/meter/masks.csv; figures/panels.csv',
           '原点零、全程和局部，逐次观察见 figures/observations.csv'))
    put('figures/panels.csv',mapping);put('figures/atlas_index.csv',idx)
    return idx
def zoom(jobs):
    sec=pd.read_csv(O/'results/meter/seconds.csv.gz')
    fig=plt.figure(figsize=(15,8.6))
    header(fig,'启动附近的读数与第二个刻钟','每节点均摊，左侧显示起点后 7 分钟的秒均值与分钟均值，右侧放大两次扩散训练同期的整段功率。','S01    /    A10')
    w=pd.read_csv(O/'results/windows.csv');w=w[(w.scale_s==60)&(w.eligible==1)]
    parts=[(['N10742766'],0,420,'LoRA · 32 卡　｜　N10742766'),(['N10742993','N10742994'],900,1800,'扩散 · 32 卡　｜　N10742993 和 N10742994')]
    for i,(ids,l,r,tag) in enumerate(parts):
        left=.080+i*.481
        fig.text(left,.836,tag,fontsize=12.2,weight='bold')
        for m,(col,yl,ylab) in enumerate([('cpu_W',(90,615),'CPU 代理  (W/节点)'),('gpu4_W',(0,2920),'四卡 GPU  (W/节点)')]):
            ax=fig.add_axes([left,.510-.325*m,.387,.26]);style(ax)
            for j,c in zip(ids,[teal,blue]):
                t=sec[(sec.run_id==j)&(sec.start_s>=l)&(sec.start_s<r)]
                ax.plot((t.start_s+.5)/60,t[col].where(t.valid_s>=.95),color=c,lw=.73,alpha=.49)
                b=w[(w.run_id==j)&(w.start_s>=l)&(w.start_s<r)]
                stair(ax,b,col,amber if len(ids)==1 else c,2.0)
            ax.set(xlim=(l/60,r/60),ylim=yl,ylabel=ylab)
            if l==0:ax.axvline(5,color='#8E7784',ls='--',lw=1)
            if m:ax.set_xlabel('共同观测起点后  (min)')
            if m==0:
                leg=['秒均值','分钟均值'] if i==0 else ['N10742993','N10742994']
                ax.legend([Line2D([],[],color=c,lw=2.2) for c in [teal,amber if i==0 else blue]],leg,loc='upper left',ncol=2,fontsize=9)
    footer(fig,'淡线为覆盖达 95% 的秒均值，浓线为分钟均值。虚线指预定的 300 秒分段。应用事件与跨机校时未核实。',.061)
    return item('A10',finish(fig,'atlas/A10'),'N10742766|N10742993|N10742994','0–420; 900–1800','node_mean','W CPU and W4',
       'results/meter/seconds.csv.gz and results/windows.csv','时间对齐检查，非作业事件标注')
def hostview():
    h=pd.read_csv(O/'results/hosts.csv');h=h[h.position=='full']
    a=h[(h.active_nodes==16)&(h.business=='LoRA')];b=h[h.run_id=='N10742981'].sort_values('measured_W')
    # Use stable host short labels with complete lookup.
    lookup={host:'H%02d'%(i+1) for i,host in enumerate(sorted(h.host_id.unique()))}
    put('figures/host_key.csv',[dict(host_id=k,alias=v) for k,v in lookup.items()])
    a=a.sort_values('run_id');ids=sorted(a.run_id.unique())
    fig=plt.figure(figsize=(15,8.4))
    header(fig,'作业均值与逐机读数　｜　主机代号可跨作业追踪','按同一作业的共同有效段计算。每个圆点是一台主机，菱形为作业内平均。代号相同可核对复用，独占与进程角色仍未知。','S01    /    A11')
    left=fig.add_axes([.115,.22,.401,.56]);right=fig.add_axes([.627,.22,.323,.56])
    for ax,title in [(left,'LoRA · 64 卡　｜　每次 16 台'),(right,'扩散 · 16 卡　｜　N10742981 的 4 台')]:
        style(ax,'x');ax.set(xlim=(215,322),xlabel='双顶层 CPU 代理  (W/节点)');ax.set_title(title,loc='left',pad=17,weight='bold',fontsize=12)
    for host,z in a.groupby('host_id'):
        center=sorted(a.host_id.unique()).index(host)
        left.plot(z.measured_W,[ids.index(t)+.035*(center-8) for t in z.run_id],color='#BBCCD6',lw=.7,zorder=0)
        left.scatter(z.measured_W,[ids.index(t)+.035*(center-8) for t in z.run_id],s=24,color=teal,alpha=.89,lw=.3,edgecolors='white')
    left.scatter([a[a.run_id==j].measured_W.mean() for j in ids],range(5),s=70,marker='D',color=amber,lw=1,edgecolor='white',zorder=4)
    left.set(yticks=range(5),yticklabels=ids,ylim=(4.63,-.61))
    t=b.measured_W.mean()
    right.axvline(t,color=amber,lw=1.5,ls='--')
    right.scatter([t],[4],color=amber,marker='D',s=65,zorder=3)
    for i,z in enumerate(b.itertuples()):
        right.scatter(z.measured_W,i,color=teal,s=65);right.text(z.measured_W+2,i,f'{z.measured_W:.2f}',va='center',color=ink)
    right.set(yticks=range(5),yticklabels=[lookup[k] for k in b.host_id]+['平均'],ylim=(4.63,-.61))
    footer(fig,'左图同一主机代号用细线连接，纵向轻移只为分开重叠点。右图横纵位置不对应左侧的作业次序。代号映射见 figures/host_key.csv。',.061)
    return item('A11',finish(fig,'atlas/A11'),'|'.join(ids+['N10742981']),'0 to span','host_full','W/host','results/hosts.csv; figures/host_key.csv','逐机读数和作业内平均')
def make():
    j=pd.read_csv(O/'results/jobs.csv')
    w=pd.read_csv(O/'results/windows.csv')
    g=pd.read_csv(O/'results/meter/masks.csv')
    a=atlas(j,w,g[g['mask']=='joint']);a+=[zoom(j),hostview()]
    put('figures/atlas_index.csv',a)
    save('audit/plots_before_statistics.json',{z['figure_id']:digest(O/z['path']) for z in a})
    print('atlas',len(a),'panels',len(read(O/'figures/panels.csv')))
if __name__=='__main__':make()
