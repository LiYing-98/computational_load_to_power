from common3 import *
os.environ['MPLCONFIGDIR']=str(R/'.runtime/mpl')
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from matplotlib import font_manager as fm
font=next(f for f in ('Microsoft YaHei','Noto Sans CJK SC','PingFang SC','WenQuanYi Zen Hei') if any(m.name==f for m in fm.fontManager.ttflist))
ink='#142F46';blue='#24638C';aqua='#087D77';amber='#CC762D';muted='#567186';gray='#E3ECF1';red='#B9463B'
plt.rcParams.update({'font.family':font,'font.size':10,'axes.spines.top':False,'axes.spines.left':False,'axes.spines.right':False,'axes.spines.bottom':False,'ytick.color':ink,'xtick.color':muted,'text.color':ink,'axes.labelcolor':muted,'axes.unicode_minus':False,'svg.hashsalt':'node3','axes.axisbelow':True,'xtick.major.size':0,'ytick.major.size':0})
def start(title,note,h=4.3):
 f=plt.figure(figsize=(10.1,h),dpi=140)
 f.text(.02,.93,title,weight='bold',fontsize=15,va='center');f.text(.02,.84,note,fontsize=10,color=muted,va='center')
 return f
def finish(f,k,data):
 out('figures/'+k+'.csv',data)
 for ext in ['png','svg']:f.savefig(R/('figures/'+k+'.'+ext),dpi=195,metadata={'Date':None} if ext=='svg'else{})
 plt.close(f)
def grid(ax):ax.grid(axis='x',color=gray,lw=.8);ax.tick_params(pad=7)
p=read('parameters/coverage_summary.csv')
v=[r for r in p if r['pool']=='servers']
f=start('52 个服务器方向中，8 个有原报空闲点值或厂商估算','按冻结目标计数  /  原报空闲与差额按原测点分支，裸空闲和在线待机要求交流输入')
ax=f.add_axes([.215,.19,.745,.50]);left=np.zeros(4)
for nm,k,c in [('同条件 A','same_condition',aqua),('近似 B','AB_point',blue),('估算 C','ABC_point',amber),('仅条件界','only_bound','#9A6285'),('缺值','missing',gray)]:
 arr=np.array([int(r[k])for r in v],float)
 if k in ('AB_point','ABC_point'):arr-=left
 ax.barh(range(4),arr,left=left,height=.61,label=nm,color=c)
 for i,n in enumerate(arr):
  if n:ax.text(left[i]+n/2,i,str(int(n)),ha='center',va='center',fontsize=9,color=ink if c==gray else'white',weight='bold')
 left+=arr
ax.set(yticks=range(4),yticklabels=['整机  N_b    / 52','严格裸空闲  N0    / 52','非 GPU  B_b    / 52','在线待机  S1    / 20'],xticks=[],xlim=(0,52));ax.invert_yaxis();ax.legend(ncol=5,frameon=False,loc='upper left',bbox_to_anchor=(-.015,1.28),columnspacing=1.6,handlelength=1.1)
f.text(.02,.065,'非 GPU 一行仅有条件估算与假设界。原报空闲一行另有 4 个单侧下界。整柜及集成平台另计。',color=muted)
finish(f,'01_scope',v)
b=read('parameters/non_gpu.csv');v=[next(i for i in b if i['reference_id']==s)for s in ['N01','N02','F03','N03','N04','F04','F14','Z05']]
f=start('整机与全卡汇总数可作算术差，八例均缺同步或同权证明','原报参考态  /  单位 W  /  各行保留各自测点与统计量。分面独立刻度，勿跨行推断部件因果。',5.1)
for l,sub,labels,xmax in [(.19,v[:4],['N01  Cray PM','N02  Cray PM','F03  Cray PM','N03  交流输入'],720),(.685,v[4:],['N04  IPMI','F04  IPMI','F14  分摊','Z05  IPMI'],2850)]:
 ax=f.add_axes([l,.23,.29,.51]);grid(ax)
 g=np.array([float(i['G_b_W'])for i in sub]);u=np.array([float(i['B_summary_W'])for i in sub])
 ax.barh(range(4),g,color=blue,height=.56);ax.barh(range(4),u,left=g,color=aqua,height=.56)
 for j,n in enumerate(g+u):
  ax.text(n+xmax*.017,j,f'{n:g}',va='center',fontsize=9)
  ax.text(0,j+.405,f'差额 {u[j]:g} W',color=aqua,va='center',fontsize=8)
 ax.set(yticks=range(4),yticklabels=labels,xlim=(0,xmax),ylim=(3.72,-.48));ax.locator_params(axis='x',nbins=4)
f.text(.02,.08,'■  全卡汇总 G',color=blue);f.text(.225,.08,'■  T3 说明性差额',color=aqua);f.text(.46,.08,'条末为整机报告值。N04 采用 287 W 全卡支路。',color=muted)
finish(f,'02_summary',v)
v=[x for x in read('evidence/cn3/huawei.csv')if x['seed_id']in ('CN02','CN03')and x['cpu'].endswith('5250')and x['accelerator']in ('Ascend 910_3','Ascend 910_4')]
assert len(v)==6
f=start('厂商工具中，每增加 8 条 64 GB 内存，空闲输入增加约 32 W','华为计算器  /  220 V AC、CPU 深睡，4 颗鲲鹏 920 5250，8 个昇腾模组。6 个配置，1 个工具。')
ax=f.add_axes([.11,.24,.645,.48]);ax.grid(axis='y',color=gray)
for s,c in [('CN02',blue),('CN03',aqua)]:
 t=sorted([x for x in v if x['seed_id']==s],key=lambda i:int(i['dimms']))
 nums=[float(i['N_b_W'])for i in t]
 ax.plot([0,1,2],nums,'o--',lw=2,color=c)
 for j,n in enumerate(nums):ax.text(j,n+10,f'{n:,.2f}',ha='center',color=c)
 ax.text(2.15,nums[-1],t[0]['model']+'\n'+t[0]['accelerator'],va='center',color=c)
ax.set(xlim=(-.15,2.13),ylim=(1384,1536),ylabel='厂商估算  /  W 每台',xticks=range(3),xticklabels=['16 条  ·  1024 GB','24 条  ·  1536 GB','32 条  ·  2048 GB'])
f.text(.02,.06,'仅比较各系列内的容量变化。跨系列的模组子型也有变化。纵轴局部放大，点间不作插值。',color=muted)
finish(f,'03_huawei',v)
p=read('validation/host_metrics.csv')
v=[x for x in p if x['subset']=='all'and x['weighting']=='platform'and x['pool']=='main' and(x['method']in ('M1_global','M1_socket')or(x['features']in('L2_cpu','L2_disks','L3_full')and x['method']=='Huber'))]
f=start('认证主机上，补充 CPU 与内存信息可明显减少误差','SERT 空闲系统输入  /  969 个机架正值配置，146 个平台组。按平台等权，保留原始外折预测。',4.55)
ax=f.add_axes([.26,.22,.70,.48]);grid(ax)
for d,c,shift,label in [('platform',aqua,-.145,'留平台'),('manufacturer',blue,.145,'留厂商')]:
 vv=[x for x in v if x['split']==d];xx=[float(x['MAE_W'])for x in vv];ax.barh(np.arange(5)+shift,xx,color=c,height=.25,label=label)
 for j,n in enumerate(xx):ax.text(n+2,j+shift,f'{n:.1f}',va='center',fontsize=8.5,color=c)
ax.set(yticks=range(5),yticklabels=['L1  总体中位数','L2  按 CPU 颗数分组','L2  CPU 配置','L2  再加内存与盘数','L3  再加厂商、电源与液冷'],xlim=(0,192),xlabel='平均绝对误差  /  W 每台');ax.invert_yaxis();ax.legend(ncol=2,frameon=False,bbox_to_anchor=(0,1.03),loc='lower left',borderaxespad=.1)
f.text(.02,.045,'后三组使用 Huber 回归。仅反映认证主机的表现，不能套用到实装加速器的服务器。',color=muted)
finish(f,'04_error',v)
v=[i for i in read('results/scale.csv')if i['reference_id']=='N05']
f=start('同向偏差按开机台时累计，全年千台可差 876 MWh','人为敏感性  /  同一输入边界、原参考态持续，每台高估 100 W。两种开机规模、两种时长。')
ax=f.add_axes([.19,.22,.75,.52]);grid(ax)
y=[float(x['delta_MWh']) for x in v];ax.barh(range(4),y,color=[blue,aqua,blue,aqua],height=.55)
for i,n in enumerate(y):ax.text(n+12,i,f'{n:g} MWh',va='center',color=ink)
ax.set(yticks=range(4),yticklabels=[f"{int(x['on']):,} 台 × {int(x['hours']):,} h" for x in v],xlim=(0,1015));ax.invert_yaxis()
f.text(.02,.07,'100 台对应 10 kW，1,000 台对应 100 kW。反向偏差同幅反号。未计设施能耗。',color=muted)
finish(f,'05_impact',v)

m=read('parameters/whole.csv')
v=[next(i for i in m if i['reference_id']==k)for k in ('N05','F01','F02','N06')]
f=plt.figure(figsize=(10.1,2.65))
f.text(.02,.88,'八卡开机预算要保留原测点和统计量',fontsize=14,weight='bold')
f.text(.98,.88,'4 条原报空闲记录   /   W 每台',color=muted,ha='right')
for j,(title,ii) in enumerate([('PDU / DCIM   ·   中位数',[0]),('IPMI   ·   均值',[1,2]),('评测端口未详   ·   严格下界',[3])]):
 l=[.025,.337,.675][j]
 f.text(l,.68,title,fontsize=10.5,color=muted)
 for line,i in enumerate(ii):
  d=v[i];y=.41-.222*line
  lab=['N05   H100','F01   H100  液冷','F02   H100  风冷','N06   B200'][i]
  f.text(l,y,lab,fontsize=10,va='center')
  num=float(d['N_b_W']or d['lower_exclusive_W'])
  f.text(l+.285,y,('> 'if i==3 else '')+f'{num:,.0f}',ha='right',va='center',color=amber if i==3 else blue if i==0 else aqua,fontsize=15,weight='bold')
 f.add_artist(plt.Line2D([l,l+.285],[.605,.605],transform=f.transFigure,color=gray,lw=1))
f.text(.025,.045,'同一列只列对应渠道。未证 AC 全路或严格裸空闲，不归并为总体区间。',fontsize=9,color=muted)
finish(f,'06_eight',v)
print('6 PNG + SVG + CSV',font)
