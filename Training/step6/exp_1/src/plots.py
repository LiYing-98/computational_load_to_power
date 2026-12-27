from common import *
import numpy as np,pandas as pd,matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
ink='#102E44';blue='#1265A0';teal='#008477';red='#BC4528';gray='#496779';light='#E3ECF2';amber='#B26C0E'
plt.rcParams.update({'font.family':'Microsoft YaHei','axes.unicode_minus':False,'font.size':10.5,'axes.labelcolor':ink,'text.color':ink,'xtick.color':ink,'ytick.color':ink,'axes.spines.top':False,'axes.spines.right':False,'axes.spines.left':False,'axes.edgecolor':'#CCD6DE','axes.grid':True,'axes.axisbelow':True,'grid.color':'#E6EDF0','xtick.major.size':0,'ytick.major.size':0})
def draw(fig,key,title,note,sub=''):
 fig.text(.045,.93,key+'   '+title,size=16,weight='bold')
 if sub:fig.text(.045,.868,sub,color=gray,size=10.5)
 fig.text(.045,.035,note,color=gray,fontsize=9.8)
 fig.savefig(at('figures/'+key+'.png'),dpi=160);plt.close(fig)
def df(n):return pd.read_csv(O/n,encoding='utf-8-sig')
def put(t,n):t.to_csv(at(n),encoding='utf-8-sig',index=False,lineterminator='\n',float_format='%.10f')
def layout():
 f=plt.figure(figsize=(12,6.8));a=f.add_axes([.03,.10,.94,.73]);a.axis('off');a.set_xlim(0,100);a.set_ylim(0,58)
 def box(x,y,w,h,txt,c,fill):
  a.add_patch(FancyBboxPatch((x,y),w,h,boxstyle='round,pad=0.45,rounding_size=1.0',linewidth=1.1,edgecolor=c,facecolor=fill))
  a.text(x+w/2,y+h/2,txt,ha='center',va='center',color=c,fontsize=10.15,linespacing=1.6)
 def arrow(x1,y1,x2,y2):
  a.annotate('',(x2,y2),(x1,y1),arrowprops=dict(arrowstyle='->',lw=1.25,color=gray,shrinkA=0,shrinkB=0))
 box(2,29,17,15,'N  全部输入端\n逐路有功功率\n或同时段电量',blue,'#F0F6FB')
 arrow(19.5,36,24,36)
 box(24.5,29,18,15,'电源或共享电源架\n分路效率与负载\n输入 − 输出 = 损耗',ink,'#F3F6F7')
 arrow(43,36,47,36)
 a.plot([47,47],[15,50],color=gray,lw=1.2)
 for y,s,c,fc in [(50,'G   实装卡逐槽合计    /    工作及其他卡均需覆盖',teal,'#E9F7F4'),(39,'C   完整封装    /    Kestrel 仅有顶层 0+2 代理',teal,'#E9F7F4'),(27,'未归入上两路的负载    /    内存、交换、网卡、主板及盘',red,'#FDF2EE'),(15,'机内散热    /    按实际供电归属计风扇或泵',red,'#FDF2EE')]:
  arrow(47,y,52,y);box(52.5,y-4,45,8,s,c,fc)
 box(2,11,40.5,10,'同窗 R = N − G − C，已含边界内损耗\n只用 B = N − G 时，不再叠加 CPU',blue,'#EFF6FA')
 a.text(2,3,'边界外单列     机外交换  /  集中泵与冷源  /  上游供配电     ·     共享电源若无法归属单机，只保留机组尺度。',color=gray,size=10)
 draw(f,'F01','从机箱输入到全卡、封装和其余负载','计量设计图    ·    先核实供电拓扑与端口，再决定使用输入侧差额或完整直流分路换算。不能对已经含损耗的 R 重复折算。','逻辑路径，不预设 Kestrel 独立交流电源。所有测点都需在同一物理机、同一有效时间上相交。')
def plots():
 t=df('results/effects.csv');f,ax=plt.subplots(1,2,figsize=(11.8,5.45));f.subplots_adjust(left=.105,right=.96,top=.763,bottom=.218,wspace=.30)
 for a,y,title in zip(ax,['system_bias_kW','delta_kWh'],['同时在运功率偏差（kW）','全年累计电量偏差（MWh）']):
  sub=t[(t.hosts==1000)&(t.duration_s==31536000)];v=sub[y]/(1000 if y=='delta_kWh' else 1)
  a.plot(sub.per_host_bias_W,v,color=blue,lw=2,marker='o',ms=4)
  a.axhline(0,color=ink,lw=.9);a.axvline(0,color=gray,lw=.8)
  a.set_xlabel('每台同向偏差（W）');a.set_title(title,loc='left',fontsize=11,weight='bold')
  for r in [50,100]:
   pt=v[sub.per_host_bias_W==r].iloc[0];a.scatter([r],[pt],color=red,zorder=5)
   a.annotate(f'{pt:,.0f}',(r,pt),xytext=(-10,10),textcoords='offset points',ha='right',color=red,weight='bold')
 draw(f,'F02','同向偏差会随同时在运台数和占用小时累积','算术情景    ·    误差为预测减真值。年度按 8,760 小时持续在运，只表示单位影响，不代表预期误差或任务工期。','1,000 台物理服务器    /    同向偏差 50 W 对应 50 kW，持续全年对应 438 MWh。')
 x=df('results/stair.csv');f,a=plt.subplots(figsize=(11.8,5.5));f.subplots_adjust(left=.104,right=.95,top=.80,bottom=.206)
 a.step(x.R_W,x.max_hosts,where='post',lw=2.5,color=blue);a.set_yticks([8,9,10,11]);a.set_xlim(0,900);a.set_ylim(7.55,11.74)
 a.set(xlabel='试算的同域剩余功率（W/台）',ylabel='最多独立作业台数')
 for n in [11,10,9]:
  pt=30000/n-x.assumed_mean_W.iloc[0];a.axvline(pt,ls='--',lw=1.2,color=teal if n!=10 else red)
  a.text(pt+12,n+.22,f'{n} 台 ≤ {pt:.2f} W',color=red if n==10 else ink,weight='bold')
 draw(f,'F03','30 kW 预算内，十台部署的临界值是每台 288.81 W','单机任务独立、持续同一平均负荷，无其他用电。竖线为精确临界值，折线每 1 W 取点。不能用于瞬时保护设计。','单台四卡扩散    /    仅取冻结 G + C_proxy 共 2,711.19 W。临界值是预算允许量，不是参数估计。')
if __name__=='__main__':layout();plots()
