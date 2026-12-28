"""Generate descriptive figures for T04/T05/T06. Takes the Step7 results root as argument."""
from study import *
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
font=next((f for f in ['Microsoft YaHei','Noto Sans CJK SC','SimHei','PingFang SC','Source Han Sans CN']if f in {a.name for a in fm.fontManager.ttflist}),None)
if not font:raise RuntimeError('install a Simplified Chinese font')
mpl.rcParams.update({'font.family':font,'axes.unicode_minus':False,'axes.spines.top':False,'axes.spines.right':False,
     'axes.spines.left':False,'axes.spines.bottom':False,'axes.axisbelow':True,'font.size':11,'axes.labelcolor':'#334F64',
     'text.color':'#152f46','xtick.color':'#314960','ytick.color':'#314960','xtick.major.size':0,'ytick.major.size':0})
o=Path(sys.argv[1]);res=o/'results';dark='#183550';orange='#c8512e';teal='#087974';blue='#3d78a9';light='#c4d4df'
def title(t,s):
    fig.text(.065,.938,t,size=19,weight='bold')
    fig.text(.065,.88,s,size=11,color='#526577')
def done(p,cap):
    fig.text(.065,.037,cap,size=10,color='#486073')
    fig.savefig(o/'figures'/p,dpi=160,facecolor='white');plt.close(fig)
sd=rows(res/'sd08.csv')
fig,ax=plt.subplots(1,3,figsize=(14,6.5))
fig.subplots_adjust(left=.082,bottom=.17,right=.965,top=.735,wspace=.34)
title('SD-08  |  同为八台，前 45 分钟和全段电量的排序反转','五次作业依编号排列。单台 K 为八台组均值，电量只对共同有效段积分，含各自短尾。')
for i,(a,k,u) in enumerate(zip(ax,['total_K_W','total_valid_min','total_group_kWh'],['全段 K  /  W 每台','全段有效时长  /  min','八台 K 电量  /  kWh'])):
    a.set_title(u,pad=14,fontsize=13,loc='left',weight='bold');a.grid(axis='x',color='#e0e8ed')
    a.set_yticks(range(5),[x['run_id'][-3:]for x in sd]);a.set_ylim(4.5,-.5)
    v=[float(x[k])for x in sd];a.barh(range(5),v,height=.45,color=[blue]*2+[teal]*3)
    a.set_xlim(0,max(v)*1.27)
    for j,x in enumerate(v):a.text(x*1.018,j,f'{x:.0f}' if not i else f'{x:.2f}',va='center',fontsize=10)
    if i==2:
        for j,x in enumerate(sd):
            y=float(x['first45_group_kWh']);a.plot(y,j,'D',ms=6,color='white')
            a.text(y-.8,j,f'{y:.2f}',ha='right',va='center',color='white',size=10)
done('eight.png','行号补前缀 N10742。白色菱形为共同前 45 分钟。颜色仅区分回顾性描述组，工作量与达标情况未知。')
v=rows(res/'host_gap.csv')
fig,axs=plt.subplots(1,2,figsize=(13,6.6))
fig.subplots_adjust(left=.08,bottom=.20,right=.965,top=.745,wspace=.28)
title('多机作业  |  同窗最高单机的偏离与组均峰值分开看','41 次多机作业的 199 个完整相对刻钟。每点一个窗口，分项均取该窗 K 最高的同一台。')
for i,a in enumerate(axs):
    a.grid(color='#e0e8ed');a.set_xlabel(['同期组均 K  /  W 每台','该机 G 减同期组均 G  /  W'][i],labelpad=10)
    a.set_ylabel(['最高单机 K 减组均 K  /  W','该机 Cp 减同期组均 Cp  /  W'][i])
    for tag,c in [('False',blue),('True',orange)]:
        pair=[(float(r[['mean_K_W','dG_W'][i]]),float(r[['gap_W','dCp_W'][i]]))for r in v if r['above_40']==tag]
        a.scatter(*zip(*pair),s=26,color=c,alpha=.78,edgecolors='white',linewidths=.45,zorder=3)
    if i:a.plot([-8,42],[48,-2],'--',color=orange,lw=1.3)
    else:a.axhline(40,color=orange,ls='--',lw=1.3)
    a.set_title(['组均最高窗偏离仅 2.72 W','超过 40 W 的 17 窗中，16 窗以 Cp 偏离为主'][i],loc='left',pad=14,size=12,weight='bold')
done('dispersion.png','橙色表示偏离超过 40 W，仅用于描述。最大偏离 71.95 W 发生在 N10742993 第三窗，G 与 Cp 分别贡献 13.58 W 和 58.37 W。')
u=rows(res/'critical.csv')
fig,ax=plt.subplots(1,2,figsize=(13,6.5))
fig.subplots_adjust(left=.075,bottom=.205,right=.95,top=.743,wspace=.285)
title('30 kW  |  十台 SD-01 同幅复制的供电临界点','五次历史作业与冻结水平分列。左图为每台额度，右图为 18 个分路试算中最大整批余量。')
lab=['冻结','各全段','小时','滚动时','前 120 格','全部 135']
for i,a in enumerate(ax):
    a.grid(axis='y',color='#e0e8ed');a.set_xticks(range(6),lab,fontsize=10)
    a.set_title(['Rp 可填上限  /  W 每台','条件整批余量  /  W'][i],size=13,weight='bold',loc='left',pad=14)
    for j,c in enumerate([teal,orange]):
        data=[float(r[['Rp_W','best_margin_W'][i]])for r in u if r['hosts']=='10' and r['reserve_W']==str(j*40)]
        a.plot(range(6),data,marker='o',color=c,lw=2,label=f'每台预留 {40*j} W')
        for k,y in enumerate(data):
            a.annotate(f'{y:+.3f}'if i and abs(y)<3 else (f'{y:.2f}'if not i else f'{y:+.0f}'),(k,y),xytext=(0,10 if j==0 else -17),textcoords='offset points',ha='center',color=c,size=9)
    a.set_xlim(-.38,5.38);a.set_ylim(*[ (120,320),(-650,1100)][i])
    if i:a.axhline(0,color=dark,lw=1)
ax[0].legend(frameon=False,loc='lower left',ncol=2,fontsize=9)
done('budget.png','K 与 G 分别决定 Rp 和 B 上限。前 120 格限定各作业前六小时。右图为参数条件比较，不证明十台实测同步或可承诺容量。')
