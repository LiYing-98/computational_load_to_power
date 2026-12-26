"""Display saved results without modifying data or fitting curves."""
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from plan_generate import read

def draw(out):
    folder=out/'results/r01'
    base=[r for r in read(folder/'reserve.csv') if r['scale_s']=='60']
    starts=np.array([float(r['start_s'])/60 for r in base])
    power=np.array([float(r['revised_input_W'])/1000 if r['revised_input_W'] else np.nan for r in base])
    old=np.array([float(r['old_input_W'])/1000 for r in base])
    new,prior,ink,pale='#007B72','#BC4D2D','#183550','#F5E6D9'
    plt.rcParams.update({'font.sans-serif':['Microsoft YaHei','Noto Sans CJK SC','SimHei','DejaVu Sans'],'font.size':11,
        'text.color':ink,'axes.labelcolor':ink,'axes.titleweight':'bold','axes.titlesize':13,'xtick.color':ink,'ytick.color':ink,
        'xtick.major.size':0,'ytick.major.size':0,'axes.spines.top':False,'axes.spines.right':False,'axes.spines.left':False,
        'axes.spines.bottom':False,'axes.axisbelow':True,'axes.unicode_minus':False})
    fig,ax=plt.subplots(2,2,figsize=(14.5,9))
    fig.subplots_adjust(left=.075,right=.97,top=.825,bottom=.112,hspace=.51,wspace=.2)
    fig.text(.067,.947,'换批空档保留未知，跨月入场延续剩余启动',fontsize=19,weight='bold')
    fig.text(.067,.898,'16 卡 H100 的 LoRA 计划情景   /   整组 GPU 功率   /   东八区自然时钟   /   基值与启动项沿用原候选库',color='#4F677A',fontsize=11.5)
    def style(a,title,xlabel):
        a.set_title(title,loc='left',pad=12)
        a.set_xlabel(xlabel,labelpad=6)
        a.set_ylabel('整组功率（kW）',labelpad=5)
        a.set_ylim(-.5,11.5)
        a.grid(axis='y',color='#D7E1E9',lw=.7)
    a=ax[0,0]
    for hour in [4,8,12,16,20]:
        a.axvspan(hour,hour+5/60,color=prior,alpha=.22)
    a.stairs(power,np.arange(1441)/60,baseline=None,color=new,lw=1.8)
    a.set_xlim(0,24)
    a.set_xticks(range(0,25,4))
    a.text(10,5.8,'四小时\n换批一次',fontsize=9,color=ink,ha='center')
    style(a,'A    全日 1,440 分钟，1,415 个有功率支持','当地时刻（小时）')
    a=ax[0,1]
    a.axvspan(0,5,color=pale)
    a.stairs(old, np.arange(1441)-240,baseline=None,color=prior,lw=1.8,linestyle='--')
    a.stairs(power,np.arange(1441)-240,baseline=None,color=new,lw=2.2)
    a.text(2.5,5.9,'无参数',ha='center',color=prior)
    a.text(2.5,4.5,'原统计按零',ha='center',color=prior,fontsize=10)
    a.set_xlim(-4,14)
    a.set_xticks([-4,0,5,9,14],['03:56','04:00','04:05','04:09','04:14'])
    style(a,'B    第一次换批前后，缺口两侧不作相邻比较','当地时刻（时分），每分钟均值')
    a=ax[1,0]
    z=read(folder/'offgrid_events.csv')
    a.stairs([float(r['group_W'])/1000 for r in z],[5]+[5+float(r['end_s'])/60 for r in z],color=ink,lw=1.4,label='生成事件',baseline=None)
    for mode,color,text in [('calendar',new,'自然刻钟'),('relative',prior,'相对刻钟')]:
        w=[r for r in read(folder/'aligned_windows.csv') if r['clock']==mode and r['scale_s']=='900' and r['min_coverage']=='0.95' and r['shift_s']=='0'][0]
        value=float(w['predicted_W'])/1000
        end=5+float(w['end_s'])/60
        a.hlines(value,5,end,color=color,lw=2.3)
        a.scatter([end],[value],s=25,color=color)
        a.text(end+.6,value,f'{text} {value:.3f}',va='center',color=color,fontsize=10)
    a.set_xlim(4,34)
    a.set_xticks([5,10,15,20,25,30],[f'00:{i:02d}' for i in [5,10,15,20,25,30]])
    style(a,'C    00:05 入场，首个自然窗仅 600 秒','当地时刻（时分），线段为首窗均值')
    a=ax[1,1]
    z=[r for r in read(folder/'admission.csv') if r['path']=='midnight_direct']
    w=read(folder/'old_aged/pool_900.csv')[0]
    r=next(r for r in read(out/'results/r01_replay.csv') if r['test_id']=='independent')
    a.axvspan(0,float(z[0]['end_s'])-60,color=pale)
    a.axvline(0,color='#657F96',lw=1,ls=':')
    a.stairs([float(r['group_W'])/1000 for r in z],[-60]+[float(r['end_s'])-60 for r in z],color=ink,lw=2,baseline=None)
    a.hlines(float(w['mean_W'])/1000,0,float(z[0]['end_s'])-60,color=prior,lw=2,ls='--')
    a.hlines(float(r['mean_W'])/1000,0,900,color=new,lw=1.8)
    a.text(222,7.1,'新日首刻钟平均 8.149 kW',color=new,fontsize=10)
    a.text(221,4.9,'原独立初始化遗漏剩余启动 188.51 秒',color=prior,fontsize=10)
    a.set_xlim(-68,900)
    a.set_xticks([-60,0,180,360,540,720,900])
    style(a,'D    23:59 入场，首段持续至次日 00:03:08.51','相对 2 月 1 日午夜（秒）')
    fig.text(.067,.027,'蓝线为生成事件，绿色为修订后的分时量，橙色标明旧法或另一种时钟。数据见 results/r01/ 中的 reserve、aligned_windows、admission 与 old_aged。',fontsize=10,color='#496175')
    (out/'figures').mkdir(parents=True,exist_ok=True)
    fig.savefig(out/'figures/r01_clock.png',dpi=145)
    plt.close(fig)

