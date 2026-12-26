"""Draw scenario figures from the same tables written by plan.py."""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from pathlib import Path
from plan_generate import read

def draw(out,short,ldc,summaries,pools):
    plt.rcParams.update({'font.family':'sans-serif','font.sans-serif':['Microsoft YaHei','Noto Sans CJK SC','SimHei','DejaVu Sans'],
                         'axes.unicode_minus':False,'font.size':11,'axes.spines.top':False,'axes.spines.right':False,
                         'axes.spines.left':False,'axes.spines.bottom':False,'axes.titlesize':13,'axes.titleweight':'semibold',
                         'axes.labelcolor':'#30485A','axes.edgecolor':'#527089','text.color':'#162C43','xtick.color':'#4A6172','ytick.color':'#4A6172',
                         'xtick.major.size':0,'ytick.major.size':0,'axes.axisbelow':True})
    dest=out/'figures'
    dest.mkdir(exist_ok=True,parents=True)
    palette=['#BC4C26','#3E6494','#007C72','#956098']
    names=['同相','两批相差半周期','均匀错峰','随机相位 2412']
    keys=['aligned','partial','spread','random']
    def style(ax,title,x,y):
        ax.set_title(title,loc='left',pad=12)
        ax.set_xlabel(x,labelpad=7)
        ax.set_ylabel(y,labelpad=6)
        ax.grid(axis='y',color='#DCE3EA',lw=.7)
    def title(fig,t,caption):
        fig.text(.068,.944,t,weight='bold',fontsize=19)
        fig.text(.068,.9,caption,color='#526A7E',fontsize=11)
    pool={r['scenario_id']:r for r in pools if int(r['seed'])==2412}
    short=[r for r in short if int(r['seed'])==2412]
    fig,a=plt.subplots(2,2,figsize=(14,9))
    fig.subplots_adjust(left=.075,right=.97,top=.815,bottom=.12,hspace=.53,wspace=.21)
    title(fig,'扩散训练的组间相位主要改变秒级峰谷','8 组 × 16 卡 H100，连续 1 小时。各组同用 N10742981 的长谷密集段等效参数，阶段后回到段外均值。')
    for j,key in enumerate(keys):
        sub=[r for r in short if r['scenario_id']==key and int(r['scale_s'])==1 and float(r['start_s'])<90]
        a[0,0].stairs([float(r['mean_W'])/1000 for r in sub],np.arange(91),color=palette[j],label=names[j],lw=1.8 if j!=3 else 1.2,baseline=None)
        distr=[r for r in ldc if r['scenario_id']==key and int(r['scale_s'])==1]
        a[0,1].stairs([float(r['mean_W'])/1000 for r in distr],[0]+[float(r['to_s'])/60 for r in distr],color=palette[j],label=names[j],lw=2,baseline=None)
    style(a[0,0],'同一时钟上先按组求和','相对秒','全池 GPU 功率（kW）')
    a[0,0].set_xlim(0,90)
    a[0,0].set_ylim(12,91)
    style(a[0,1],'全小时的秒级负荷持续曲线','累计持续时间（分钟）','全池 GPU 功率（kW）')
    a[0,1].set_ylim(12,91)
    a[0,1].set_xlim(0,60)
    a[0,1].legend(ncol=2,loc='lower left',fontsize=9,frameon=False)
    for j,(k,marker,text,c) in enumerate([(1,'o','秒均峰值','#C2552A'),(900,'s','刻钟峰值','#007C72')]):
        vals=[float(next(r['peak_W'] for r in summaries if r['scenario_id']==x and int(r['seed'])==2412 and int(r['scale_s'])==k))/1000 for x in keys]
        a[1,0].scatter(np.arange(4)+.13*(j-.5),vals,s=75,marker=marker,color=c,label=text)
    a[1,0].legend(frameon=False,ncol=1,loc='upper right',fontsize=10)
    a[1,0].set_xticks(range(4),['同相','两批','均匀','随机 2412'])
    a[1,0].set(xlim=(-.4,3.4),ylim=(60,90))
    style(a[1,0],'普通平台决定最高刻钟均值','组间相位','峰值（kW）')
    random=[r for r in summaries if r['scenario_id']=='random' and int(r['scale_s'])==1]
    vals=np.array([float(r['peak_W'])/1000 for r in random])
    a[1,1].scatter(np.arange(1,65),vals,s=19,alpha=.78,c=palette[3],label='单次秒均峰值')
    a[1,1].plot(np.arange(1,65),np.cumsum(vals)/np.arange(1,65),color='#143950',lw=1.6,label='累计均值')
    a[1,1].legend(frameon=False,ncol=2,loc='upper left',fontsize=9)
    a[1,1].set(ylim=(65,92),xlim=(0,65))
    style(a[1,1],'随机相位改变短时峰值，重复 64 次','试算次序（种子 2412 至 2475）','峰值（kW）')
    fig.text(.068,.025,'各组的相位由外部情景指定。数据来自 results/plan/curves.csv、duration.csv 和 metrics.csv。仅作条件比较，无现场同步观测。',color='#51687D',fontsize=10)
    fig.savefig(dest/'plan_phase.png',dpi=145)
    plt.close(fig)
    fig,a=plt.subplots(2,2,figsize=(14,9))
    fig.subplots_adjust(left=.085,right=.97,top=.815,bottom=.12,hspace=.52,wspace=.23)
    title(fig,'千卡计划可以核算全年运行卡时，缺参仍需单列','2027 年自然时钟，东八区。56 个 16 卡组全天运行，08 至 20 时另加 4 卡。单组功率按 S01 历史等权全窗标定，全年连续接续为假设。')
    for j,key in enumerate(['B0_1d','B1_1d']):
        rows=[r for r in short if r['scenario_id']==key and int(r['scale_s'])==900]
        if not j:
            a[0,0].stairs([float(r['running_card_h'])*4 for r in rows],np.arange(97)/4,lw=2.5,baseline=None,color='#143950')
        a[0,1].stairs([float(r['known_W'])/1000 for r in rows],np.arange(97)/4,lw=2.5,baseline=None,color=palette[j+1],
                        label=['B0 运行卡已覆盖','B1 仅计 896 卡 LoRA'][j])
    for ax in a[0]:
        ax.set_xticks([0,4,8,12,16,20,24])
        ax.set_xlim(0,24)
        ax.axvspan(8,20,color='#EBF4F3',zorder=-1)
    a[0,0].set_ylim(893,904)
    a[0,0].set_yticks([894,896,898,900,902,904])
    a[0,0].text(10,901,'额外 4 卡独立编组',color='#284963',fontsize=11)
    style(a[0,0],'运行卡数由日程给定','时刻（小时）','运行卡数')
    a[0,1].set_ylim(492,524)
    a[0,1].legend(loc='center',frameon=False,fontsize=10)
    style(a[0,1],'已知分项的计量范围不同','时刻（小时）','已知 GPU 分项（kW）')
    for j,key in enumerate(['B0_365d','B1_365d']):
        d=[r for r in ldc if r['scenario_id']==key and int(r['scale_s'])==900]
        a[1,0].stairs([float(r['mean_W'])/1000 for r in d],[0]+[float(r['to_s'])/3600 for r in d],color=palette[j+1],lw=2.5,baseline=None)
    a[1,0].set(xlim=(0,8760),ylim=(492,524))
    a[1,0].set_xticks([0,2190,4380,6570,8760])
    style(a[1,0],'全年刻钟负荷持续曲线','累计持续时间（小时）','已知 GPU 分项（kW）')
    keep=[pool[k] for k in ('B0_365d','B1_365d','B1_896')]
    a[1,1].barh([2,1,0],[float(r['other_unknown_h'])/1000 for r in keep],color='#9EB3C6',height=.42,label='未运行')
    a[1,1].barh([2,1,0],[float(r['active_unknown_h'])/1000 for r in keep],left=[float(r['other_unknown_h'])/1000 for r in keep],
               color='#C1552A',height=.42,label='运行未标定')
    a[1,1].set_yticks([2,1,0],['B0','B1','B1 整组'])
    for i,r in enumerate(keep):
        a[1,1].text(float(r['unknown_card_h'])/1000+17,2-i,f"{float(r['unknown_card_h'])/1000:.2f}",va='center',fontsize=10)
    a[1,1].set(xlim=(0,1090),ylim=(-.45,3))
    a[1,1].legend(loc='upper center',frameon=False,ncol=2,fontsize=10)
    a[1,1].grid(False)
    style(a[1,1],'缺功率参数的卡时保留在账','千卡时','')
    fig.text(.068,.025,'B0 四卡标定仅有扩散样本。B1 额外四卡、各情景空闲功率均未补零。数据见 results/plan/annual.csv、duration.csv 和 results/pool.csv。',color='#51687D',fontsize=10)
    fig.savefig(dest/'plan_year.png',dpi=145)
    plt.close(fig)

