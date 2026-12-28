"""Visual inspection before scoring. Observations are mask-clipped window means."""
from hist_lock import rows,paths,by,save
from hist_replay import masks,clip
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.collections import LineCollection
plt.rcParams.update({'font.sans-serif':['Microsoft YaHei','SimHei','DejaVu Sans'],'axes.unicode_minus':False,
                     'font.size':10,'axes.spines.top':False,'axes.spines.right':False,
                     'axes.labelcolor':'#334257','axes.titlelocation':'left','axes.titlepad':8,
                     'xtick.color':'#334257','ytick.color':'#334257','axes.edgecolor':'#acbac7'})
obs='#182539';tail='#97a2b2';base='#be6132';sea='#008482';blue='#3e6fba';violet='#8953a4'
def plot(B,D):
    R=D/'results';F=D/'figures';F.mkdir(exist_ok=True)
    O=by(rows(R/'hist_observations.csv'),'run_id')
    W=by(rows(R/'windows.csv'),'run_id','branch')
    E=by(rows(D/'audit/hist_events.csv'),'run_id','method')
    mask=masks(B);data=[]
    def display(fig,title,sub,fn,bottom=0.115,top=0.865):
        fig.subplots_adjust(top=top,left=.078,right=.97,bottom=bottom,hspace=.52,wspace=.25)
        fig.text(.06,.955,title,fontsize=16,fontweight='bold',color=obs,va='top')
        fig.text(.06,.905,sub,fontsize=10,color='#485972',va='top')
        fig.savefig(F/(fn+'.png'),dpi=180,facecolor='white');plt.close(fig)
    def labels(fig,info,ncol=6):
        fig.legend(handles=[Line2D([0],[0],color=c,lw=w,ls=ls,label=l) for l,c,w,ls in info],loc='lower center',
                   ncol=ncol,frameon=False,bbox_to_anchor=(.52,.007),columnspacing=1.4)
    fixed=[('观测窗均值',obs,2.6,'-'),('短尾均值 · 不评分',tail,2.6,'-')]
    def axis(ax,r,i,unit='分钟'):
        ax.set_xlim(*r);ax.set_ylabel(i+'  (W/台)');ax.grid(axis='y',color='#e8edf3')
        ax.set_xlabel('相对记录起点（'+unit+'）')
    def trace(i,p,src,a,z,y):
        data.append(dict(run_id=i,configuration=O[i][0]['configuration'],part=p,series=src,start_s=a,end_s=z,W_per_node=y))
    def measured(ax,i,p,factor=60):
        for r in O[i]:
            a=int(r['start_us']);z=int(r['end_us']);y=float(r[p+'_W'])
            seg=clip(mask[i],a,z)
            if factor==60:
                for sa,sz in seg:trace(i,p,r['status'],sa/1e6,sz/1e6,y)
            ax.add_collection(LineCollection([[(s/(factor*1e6),y),(e/(factor*1e6),y)] for s,e in seg],
                   linewidth=2.8,color=obs if r['status']=='candidate' else tail,zorder=4,capstyle='butt'))
        ax.autoscale_view()
    def series(ax,i,p,m,color,ls='-',factor=60):
        z=int(O[i][-1]['end_us'])/1e6
        parts=m.split('+');seq=[E[i,k] for k in parts]
        ends=sorted({0,z}|{float(t['start_s']) for s in seq for t in s if float(t['start_s'])<z})
        vals=[]
        for a,e in zip(ends,ends[1:]):
            y=sum(next(float(t['W_per_node']) for t in s if float(t['start_s'])<=a<float(t['end_s'])) for s in seq)
            vals.append(y)
            if factor==60:trace(i,p,m,a,e,y)
        ax.stairs(vals,[v/factor for v in ends],baseline=None,color=color,linewidth=1.65,linestyle=ls,zorder=3)
    def prior(ax,i,p,b,c,ls):
        for r in W[i,b]:
            a=int(r['start_us']);z=int(r['end_us']);y=float(r['predicted_'+p+'_W'])
            seg=clip(mask[i],a,z)
            for sa,sz in seg:trace(i,p,'quarter_'+b,sa/1e6,sz/1e6,y)
            ax.add_collection(LineCollection([[(s/6e7,y),(e/6e7,y)] for s,e in seg],
                              linewidth=1.75,color=c,linestyle=ls,zorder=3))
        ax.autoscale_view()
    i='N10742834'
    fig,axs=plt.subplots(3,2,figsize=(13,10.4))
    for y,p in enumerate(['G','Cp','K']):
        for x,f in enumerate([60,1]):
            ax=axs[y,x];axis(ax,(0,70) if x==0 else (0,900),p,'分钟' if x==0 else '秒')
            measured(ax,i,p,f)
            for m,c,l in {'G':[('F',base,'--'),('H',blue,':'),('S',sea,'-')],
                          'Cp':[('C1',base,'--'),('C3B300',sea,'-')],
                          'K':[('F+C1',base,'--'),('S+C1',blue,':'),('S+C3B300',sea,'-')]}[p]:
                series(ax,i,p,m,c,l,f)
            if x:
                for m,c in [('S',violet),('C3B300',blue)]:
                    t=float(E[i,m][0]['end_s'])
                    ax.axvline(t,color=c,linestyle='--',alpha=.55)
                    if y==0:ax.text(t+(-10 if m=='S' else 10),1300,f'{t:.1f} s',ha='right' if m=='S' else 'left',color=c)
            if y==0:ax.set_title('全记录 · 4 台均值' if not x else '首刻钟放大 · 竖线为供体阶段边界')
    labels(fig,fixed+[('F / C1 / F+C1',base,2,'--'),('H / S+C1',blue,2,':'),('S / C3B300 / S+C3B300',sea,2,'-')])
    display(fig,'LoRA-04   |   启动条件与分项切换     '+i,
            '深色为有效段观测均值，彩色为历史先结束预测。记录零点代理入场，首窗观测不能定位秒级转折。','hist_lora',.095,.84)
    i='N10742976'
    fig,axs=plt.subplots(3,1,figsize=(13.2,10.3))
    for n,(ax,p,start,end) in enumerate(zip(axs,['G','K','G'],[0,0,180],[255,255,255])):
        axis(ax,(start,end),p)
        measured(ax,i,p)
        if n==1:
            for br,co,ls in [('F+C1',base,'--'),('matched+C1',sea,'-'),('blocks+C1',blue,'-')]:prior(ax,i,p,br,co,ls)
        else:
            for method,co,ls in [('F',base,'--'),('matched',sea,'-'),('blocks',blue,'-')]:series(ax,i,p,method,co,ls)
        if n==2:ax.set_ylim(2140,2580)
        ax.axvspan(210,end,color='#f6e7ca',alpha=.65,zorder=-1)
        ax.axvline(210,color='#BD8449',linestyle=':')
        ax.set_title(['全记录 · GPU 供体事件与刻钟观测','全记录 · K 在共同支持上的刻钟均值','末段放大 · 210 分钟后两条阶段预测均回退至供体主体值'][n])
    labels(fig,fixed+[('F',base,2,'--'),('首块＋平台',sea,2,'-'),('300 秒序列',blue,2,'-'),('回退段','#f6e7ca',8,'-')])
    display(fig,'SD-02   |   同一代表的分段与回退     '+i,
            '每台 4 卡，共 2 台。代表 N10742951，CPU 采用 C1。上、下图为事件曲线，中图仅画合格刻钟预测。','hist_sd02',.1,.845)
    fig,axs=plt.subplots(3,2,figsize=(13,9.5))
    for ax,i in zip(axs.flat,sorted(k for k,v in O.items() if v[0]['configuration']=='SD-02')):
        axis(ax,(0,255),'K');measured(ax,i,'K')
        ax.set_ylim(2120,2860);ax.set_xticks(range(0,256,45));ax.set_title(i+'   ·   '+O[i][0]['terminal'])
    labels(fig,fixed)
    display(fig,'SD-02   |   多次作业的刻钟起伏','同一横纵坐标。每次两台，深色短横线表示刻钟有效段的每台均值，灰色为不完整尾段。','hist_sd02_pattern',.1,.84)
    fig,axs=plt.subplots(5,1,figsize=(12.5,12))
    for idx,(ax,i) in enumerate(zip(axs,sorted(k for k,v in O.items() if v[0]['configuration']=='SD-08'))):
        axis(ax,(0,68),'K');measured(ax,i,'K');ax.set_xticks(range(0,61,15))
        if idx<4:ax.set_xlabel('')
        ax.set_ylim(1210,2770)
        if W[i,'F+C1']:
            for br,co,ls in [('F+C1',base,'--'),('matched+C1',sea,'-'),('blocks+C1',blue,'-')]:prior(ax,i,'K',br,co,ls)
            subtitle='供体 '+W[i,'matched+C1'][0]['representative']
        else:subtitle='无同档先结束供体，仅列观测'
        ax.axvline(45,color='#9dacc5',linestyle=':');ax.set_title(i+'   ·   '+subtitle,fontsize=11)
    labels(fig,fixed+[('F+C1',base,2,'--'),('matched+C1',sea,2,'-'),('blocks+C1',blue,2,'-')])
    display(fig,'SD-08   |   五次作业的合计功率 K','每次八台，同窗每台均值。竖线标出可直接比较的前 45 分钟，彩色线仅在合格且有预测的有效段显示。','hist_sd08',.09,.855)
    fig,axs=plt.subplots(2,4,figsize=(14.6,8))
    for row,(b,branches) in enumerate([('SD',['F+C1','matched+C1','blocks+C1']),('LoRA',['F+C1','H+C1','S+C1','S+C3B300'])]):
        for ax,br in zip(axs[row],branches):
            ax.set_xlim(1390,2940);ax.set_ylim(1390,2940);ax.set_aspect('equal')
            ax.plot([1390,2940],[1390,2940],ls='--',color='#8494a4',lw=1)
            ax.grid(color='#f0f2f4')
            n=0
            for (i,m),vals in W.items():
                if not vals or br!=m or not vals[0]['configuration'].startswith(b+'-'): continue
                n+=len(vals);c=sea if vals[0]['cohort']=='completed' else base
                xs=[float(v['observed_K_W']) for v in vals];ys=[float(v['predicted_K_W']) for v in vals]
                assert min(xs+ys)>1390 and max(xs+ys)<2940,(min(xs+ys),max(xs+ys))
                ax.scatter(xs,ys,alpha=.72,s=20,color=c,marker='o' if c==sea else '^',zorder=4)
            ax.set_title(f'{b}   {br}   ·   {n} 窗',fontsize=10.5);ax.set_xlabel('观测 K (W/台)')
            if ax==axs[row,0]:ax.set_ylabel('预测 K (W/台)')
    axs[0,3].axis('off')
    for y,c,lab in [(.8,sea,'●   正常完成片段'),(.64,base,'▲   取消前片段'),(.48,obs,'虚线为 y = x')]:
        axs[0,3].text(.1,y,lab,color=c,transform=axs[0,3].transAxes)
    axs[0,3].text(.1,.12,'每点为相对刻钟均值\n含 2、4、8、16 台配置\n分支内重复作业相关',color='#546982',transform=axs[0,3].transAxes,linespacing=1.7)
    display(fig,'K 预测与观测   |   历史先结束回放','四卡节点均值，K 只覆盖 GPU 与 CPU 代理。图上每窗一点，评分时在作业内按有效秒加权，再按作业等权。','hist_scatter',.1,.81)
    save(R/'hist_plot_segments.csv',data)
if __name__=='__main__':plot(*paths()[:2])
