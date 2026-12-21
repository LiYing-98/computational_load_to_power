"""Chinese static figures. All plotted marks are tied to CSV rows."""
import os, argparse
from pathlib import Path
from .io1 import HOME,csvrows,target
os.environ['MPLCONFIGDIR']=str(HOME/'.runtime/mpl')
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
import numpy as np

navy='#18354C';teal='#067867';orange='#BD4719';blue='#276CB6';slate='#536A7A';gold='#D99B30';muted='#DCE6EE'
palette=[teal,blue,orange,'#8055A7']
def setup():
    font=next((f for f in ['Microsoft YaHei','Noto Sans CJK SC','Source Han Sans SC','PingFang SC','SimHei']
        if f in {x.name for x in font_manager.fontManager.ttflist}),None)
    if not font:raise SystemExit('Chinese font required')
    mpl.rcParams.update({'font.family':font,'font.size':11,'text.color':navy,'axes.labelcolor':slate,'axes.unicode_minus':False,
        'axes.spines.top':False,'axes.spines.right':False,'axes.spines.left':False,'axes.edgecolor':muted,
        'axes.axisbelow':True,'ytick.color':slate,'xtick.color':slate,'xtick.major.size':0,'ytick.major.size':0})
def page(i,title,note,src):
    fig=plt.figure(figsize=(12,6.8),facecolor='white')
    fig.text(.064,.927,'CLUSTER   /   01      +      '+str(i).zfill(2),fontsize=10,color=teal,weight='bold')
    fig.text(.063,.852,title,fontsize=20,weight='bold')
    fig.text(.064,.797,note,color=slate,fontsize=11)
    fig.text(.064,.034,'规划情景   ·   未经现场验证      /      '+src,color=slate,fontsize=9)
    return fig
def ax(fig,box,day=False):
    p=fig.add_axes(box);p.grid(axis='y',color=muted,lw=.75)
    if day:
        p.set_xlim(0,24);p.set_xticks(range(0,25,3),[f'{i:02d}:00'for i in range(0,25,3)])
    return p
def series(rr,k,scale=1):
    return np.asarray([float(r[k])*scale if r[k] else np.nan for r in rr])
def step(p,x,y,**kw):p.step(x,np.r_[y,y[-1]],where='post',**kw)
def bars(p,title,labels,values,colors,dec=2):
    p.grid(False);p.grid(axis='x',color=muted,lw=.75)
    j=np.arange(len(labels));p.set_title(title,loc='left',color=navy,pad=14,fontsize=13,weight='bold')
    p.barh(j,values,color=colors,height=.51)
    p.set_yticks(j,labels);p.set_xlim(0,max(values)*1.33);p.invert_yaxis()
    for i,n in enumerate(values):p.text(n+.018*max(values),i,f'{n:,.{dec}f}',va='center',fontsize=11)
def run(source,out):
    setup();out=target(out);out.mkdir(exist_ok=True,parents=True)
    def read(s):return csvrows(source/(s+'.csv'))
    def save(fig,s):
        fig.savefig(out/(s+'.png'),dpi=175)
        plt.close(fig)
    times=np.arange(97)/4
    sv=read('services');c=read('comparison');ss=read('series');day=[r for r in ss if r['series']=='day']
    fig=page(1,'四项服务分别输入相对需求，全天都有对应的功率值','同一服务的副本共用需求曲线。1 表示各自的参考工况。横轴均为北京时间，按 15 分钟分窗。','services.csv   /   grid_audit.csv   /   series.csv')
    for i,s in enumerate('ABCD'):
        rr=[r for r in sv if r['series']=='day' and r['service']==s]
        p=ax(fig,[.2,.602-.155*i,.74,.123],True)
        p.set_yticks([0,.5,1]);p.set_ylim(-.05,1.12)
        if i!=3:p.set_xticklabels([])
        step(p,times,series(rr,'rho'),lw=2.35,color=palette[i])
        fig.text(.065,.674-i*.155,s+'   '+rr[0]['ref_id'],weight='bold',color=palette[i],fontsize=12)
        fig.text(.065,.631-i*.155,rr[0]['instances']+' 个实例',color=slate)
    save(fig,'01_demand')
    fig=page(2,'参考功率并非上限，需求日有四小时高于参考日','主算例日电量比保持参考低 467 kWh，比逐实例线性缩放高 4,435 kWh。下图放大两条高位曲线的差额。','comparison.csv   /   summary.csv   /   rebound.csv')
    p=ax(fig,[.105,.423,.84,.273],True)
    for label,key,color,ls in [('需求日','day_kW',teal,'-'),('参考日与保持参考重合','hold_kW',navy,'--'),('线性缩放','linear_kW',orange,'-')]:
        step(p,times,series(c,key),label=label,color=color,lw=2.1,ls=ls)
    p.set_ylim(0,625);p.set_ylabel('服务器功率 (kW)');p.set_xticklabels([])
    p.legend(ncol=3,frameon=False,loc='lower left',bbox_to_anchor=(-.012,1.0),borderaxespad=0)
    p=ax(fig,[.105,.145,.84,.217],True);d=series(c,'day_minus_hold_kW')
    p.bar(times[:-1],d,width=.25,align='edge',color=np.where(d>0,orange,teal))
    p.axhline(0,lw=1,color=navy);p.set_ylabel('需求减参考 (kW)');p.set_ylim(-50,15)
    p.text(14.4,6,'峰段高 9.86 kW',color=orange,va='center',fontsize=10)
    save(fig,'02_contrasts')
    avg=series(day,'server_kW').mean()
    names=['推理卡','CPU','机内剩余','模型驻留','裸空闲','未参与']
    pwr=[series(day,n+'_W',.001).mean() for n in ['run','C','R','resident','bare','inactive']]
    fig=page(3,'620 张推理卡贡献服务器日均功率的 %.1f%%'%(100*pwr[0]/avg),
      '100 台服务器共装 800 张卡。CPU 按每台全部封装合计，机内剩余按台计，均只计一次。','series.csv   /   inventory.csv')
    bars(ax(fig,[.144,.167,.334,.49]),'卡数（张）',[names[i] for i in [0,3,4,5]],
        [int(day[0][n+'_cards'])for n in ['run','resident','bare','inactive']],[teal,blue,gold,slate],0)
    bars(ax(fig,[.608,.167,.334,.49]),'日平均功率（kW）',names,pwr,[teal,navy,orange,blue,gold,slate])
    save(fig,'03_parts')
    fig=page(4,'一处需求越界，整小时电量只能保留已知部分','单机状态由外部给定。缺口情景仅将第三窗 P0010 的相对需求调至 0.1，未对缺失的 15 分钟插值。','series.csv   /   summary.csv   /   examples/switch.csv')
    for i,key in enumerate(['transition','gap']):
        a=[r for r in ss if r['series']==key];edges=np.r_[0,np.cumsum(series(a,'duration_s')/60)]
        p=ax(fig,[.211,.455-i*.319,.724,.244]);p.set_xlim(0,60);p.set_xticks(edges);p.set_yticks([0,2,4,6]);p.set_ylim(0,8)
        if i:p.set_xlabel('累计时间（分钟）')
        p.set_ylabel('功率 (kW)')
        for j,val in enumerate(series(a,'server_kW')):
            left,right=edges[j:j+2]
            if np.isnan(val):
                p.axvspan(left,right,color='#FBE8D9');p.text((left+right)/2,3.7,'缺 900 秒',ha='center',color=orange)
            else:
                p.bar(left,val,width=right-left,align='edge',edgecolor='white',color=teal if not i else blue,alpha=.88)
                p.text((left+right)/2,val+.18,f'{val:.2f}',ha='center',fontsize=9)
        fig.text(.064,.613-i*.319,['完整小时','有效 45 分钟'][i],weight='bold',fontsize=13)
        fig.text(.064,.558-i*.319,['3.986 kWh','2.882 kWh'][i],color=slate)
    save(fig,'04_gap')
    a=[r for r in read('sensitivity') if r['design']=='one' and r['direction']=='1']
    a.sort(key=lambda r:-float(r['delta_kWh']))
    labels=dict(zip(['run','C','R','resident','bare','inactive','B'],names+['直接 B']))
    fig=page(5,'推理卡瓦数整体偏高 10%，日电量将增加 1,092 kWh','每次仅改变一项。反向扰动等幅。直接 B 为替代路径，不与 CPU 和机内剩余叠加。','sensitivity.csv   /   measurement_plan.csv')
    bars(ax(fig,[.147,.157,.426,.513]),'日电量变化（kWh）',[labels[r['factor']] for r in a],
         series(a,'delta_kWh'),[teal,orange]+[blue]*5)
    for i,(t,note) in enumerate([('先测整群总输入与逐卡功率','核对全路交流输入和全天积分，\n查明参考瓦数偏差是否随副本累加。'),
          ('再测负荷响应、混部和闲卡','固定部署改变请求供给，对照独跑和混跑，\n核实各类闲卡在同机环境下的瓦数。'),
          ('跨服务器测非 GPU 合计','先核实全卡和整机的共同时间窗，\n需要解释分项时再测各 CPU 封装。')]):
        fig.text(.625,.668-i*.19,t,weight='bold',color=navy,fontsize=13)
        fig.text(.625,.571-i*.19,note,fontsize=10.5,color=slate,linespacing=1.55)
    save(fig,'05_sensitivity')
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--source',type=Path,default=HOME/'results')
    ap.add_argument('--out',type=Path,default=HOME/'figures')
    args=ap.parse_args()
    run(args.source,args.out)
