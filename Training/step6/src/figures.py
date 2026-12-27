"""First-pass figures. Only measured paper means or conditional sampling diagnostics."""
from exposure import *
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
import matplotlib.colors as colors
ink='#18344A';blue='#2468AC';teal='#008574';red='#C34B24';grey='#617588';gold='#AE701B'
plt.rcParams.update({'font.family':'Microsoft YaHei','axes.unicode_minus':False,'font.size':11,'axes.labelcolor':ink,'text.color':ink,'xtick.color':ink,'ytick.color':ink,'axes.spines.top':False,'axes.spines.right':False,'axes.spines.left':False,'axes.edgecolor':'#CCD6DE','axes.grid':True,'axes.axisbelow':True,'grid.color':'#E6EDF0','xtick.major.size':0,'ytick.major.size':0})
U=O/'figures';U.mkdir(exist_ok=True,parents=True);ix=[]
def savefig(fig,n,title,note,target,source,keys,scale,units,rule,limit):
 fig.text(.04,.945,n+'    '+title,fontsize=17,weight='bold',va='center')
 fig.text(.04,.035,note,fontsize=10,color=grey)
 fig.savefig(U/(n+'.png'),dpi=155);plt.close(fig)
 ix.append(dict(figure=n,file='figures/'+n+'.png',target=target,source_table=source,subset_keys=keys,scale=scale,unit=units,selection_rule=rule,limitations=limit))
def published():
 p=pd.read_csv(O/'results/published.csv')
 fig,ax=plt.subplots(figsize=(11,5));fig.subplots_adjust(left=.27,bottom=.17,top=.76,right=.97)
 data=[[0,3,2,3],[1,1,1,0],[1,1,0,0],[2,2,0,2]]
 ax.grid(False);ax.imshow(data,cmap=colors.ListedColormap(['#F0F3F6','#FEEDD2','#D9EFEC','#DDEBFA']),vmin=0,vmax=3,aspect='auto')
 ax.set_xticks(range(4),['独立整机 N','全部实装卡 G','CPU','时间支持']);ax.xaxis.tick_top()
 ax.set_yticks(range(4),['Kestrel   46 次训练','Vinnana   7 个工况','Latif   16 组均值','Eagle   315 个父作业'])
 for j,L in enumerate([['缺失','四卡时序','双顶层代理','仅 G 与代理交集'],['表均值','含未工作卡','表均值 · 域待核','无逐次记录'],['IPMI 均值','八卡均值','缺失','无共同掩码'],['iLO · 边界待核','双卡瞬时值¹','无封装实测','刷新和时延待核']]):
  for i,s in enumerate(L):ax.text(i,j,s,ha='center',va='center')
 for y in [.5,1.5,2.5]:ax.axhline(y,color='white',lw=4)
 for x in [.5,1.5,2.5]:ax.axvline(x,color='white',lw=4)
 savefig(fig,'F01','证据覆盖   |   每一行独立核算，缺项不能跨行补齐','¹ Eagle 有 314 个父作业取得两卡记录。颜色区分缺失、文献汇总、有限证据和既有时序。','eligibility','audit/kestrel.csv | results/published.csv | audit/sources/jobs.csv','all','domain','availability','主要可复核来源','不合并分母')
 t=p[p.family=='VIN'];fig,ax=plt.subplots(figsize=(11,5));fig.subplots_adjust(left=.12,bottom=.21,top=.78,right=.96)
 ax.set_yticks([0,1,2,3],['空闲','1 卡','2 卡','4 卡']);ax.invert_yaxis()
 for c,marker,label,df,col,y in [(teal,'o','全卡扣减',t.iloc[:4],'R_mean_gap_W',0),(red,'X','漏掉闲卡',t.iloc[1:4],'wrong_active_only_R_W',.21),(blue,'s','另有进程混部',t.iloc[4:],'R_mean_gap_W',-.21)]:
  yy=np.arange(4-len(df),4)+y
  ax.scatter(df[col],yy,c=c,s=75,marker=marker,label=label)
  for x,k in zip(df[col],yy):ax.text(x+1.2,k,f'{x:.3f}',va='center',color=c,fontsize=9)
 ax.set(xlim=(210,310),ylim=(3.52,-.36),xlabel='报告均值差额   N − G − C（W/台）');ax.legend(loc='lower right',bbox_to_anchor=(1,1),ncol=3,frameon=False)
 savefig(fig,'F02','闲卡的扣减会改变排序   |   Vinnana 四卡服务器','空闲另列。4 卡时两种扣法重合。混部另有 8、16、32 个进程。只展示原表均值，封装范围待核。','R_mean_gap','results/published.csv','VIN all','condition','W','全部含反例','无时序')
 a=p[p.family=='S02'];h=a[a.host=='CML'];k=a[a.host=='CMA'];y=np.arange(8)
 fig,ax=plt.subplots(figsize=(11,6));fig.subplots_adjust(left=.245,bottom=.16,top=.81,right=.955)
 ax.axhspan(4.5,7.5,color='#F2F6F7');ax.set_yticks(y,h.condition);ax.set_ylim(7.5,-.6);ax.set_xlim(1300,3100)
 ax.hlines(y,h.B_mean_gap_W,k.B_mean_gap_W,color='#B2C5CC',lw=2)
 for x,c,label,m,off in [(h,teal,'CML  液冷','o',-65),(k,red,'CMA  风冷','D',65)]:
  ax.scatter(x.B_mean_gap_W,y,label=label,color=c,marker=m,s=60)
  for j,v in enumerate(x.B_mean_gap_W):ax.text(v+(off if j!=5 else -off),j,f'{v:.0f}',ha='center',va='center',color=c,fontsize=9)
 ax.legend(loc='lower right',bbox_to_anchor=(1,1),frameon=False,ncol=2);ax.set_xlabel('报告均值差额   B = IPMI − 八卡合计（W/台）')
 savefig(fig,'F03','同任务双机配对   |   X-CLIP 的方向相反','上方为大模型低秩微调，下方为视觉语言训练。横线只连接同一任务。CPU 和风扇配置也不同。','B_mean_gap','results/published.csv','S02 all','paired','W','两机全部工况','非单独冷却效应')
def diag():
 r=pd.read_csv(P/'runs.csv').merge(pd.read_csv(O/'audit/exposure_keys.csv'),on='row_id')
 q=pd.read_parquet(C/'base900.parquet')
 t=r[r.row_id.isin(q[q.covered].row_id)].sort_values(['duration_s','row_id'])
 cases=[t.sort_values('start_utc').iloc[0],t.iloc[len(t)//2],t.iloc[-1],r.iloc[(r.valid_s/r.duration_s).argmin()]]
 sel=[z.row_id for z in cases];x=pd.read_parquet(C/'base.parquet',filters=[('row_id','in',sel)])
 fig2,bx=plt.subplots(3,1,figsize=(12,8));fig2.subplots_adjust(left=.1,right=.96,top=.81,bottom=.14,hspace=.53)
 for j,(z,title) in enumerate(zip(cases,['最早','时长中位','最长','有效占比最低'])):
  a=pd.Timestamp(z.start_utc).value//1000;dur=z.duration_s
  y=x[x.row_id==z.row_id];l=(y.l.to_numpy()-a)/u;e=(y.e.to_numpy()-a)/u
  nm='F%02d'%(4+j);fig,ax=plt.subplots(3,2,figsize=(12,6.6),sharex='col',gridspec_kw={'width_ratios':[1.5,1]});fig.subplots_adjust(left=.1,right=.96,top=.79,bottom=.17,hspace=.27,wspace=.22)
  for i,(v,c,label) in enumerate([(y.N,blue,'iLO'),(y.G,teal,'两卡 G'),(y.N-y.G,red,'差额 B*')]):
   for k,top in enumerate([dur,min(900,dur)]):
    use=l<top;xx=ax[i,k];seg=np.stack([np.c_[l,v],np.c_[e,v]],axis=1)
    xx.add_collection(LineCollection(seg[use]/np.array([60,1]),colors=c,lw=1.45));xx.autoscale_view()
    if use.any() and not k:xx.set_ylabel(label+'   W')
    xx.set_xlim(0,top/60)
    for lo,hi in zip(np.r_[0,e],np.r_[l,dur]):
     if hi>lo and lo<top:xx.axvspan(lo/60,hi/60,color='#F2DDCA')
    if not i:xx.set_title('运行全程' if not k else '开头至首刻钟或实际终点',loc='left',fontsize=11)
    if i==2:xx.set_xlabel('从记录起点计（分钟）')
  key=f'row_id={z.row_id} | {z.host} | {z.start_utc} / {z.end_utc}'
  fig.text(.04,.878,key+'   '+z.state,color=grey,fontsize=10)
  savefig(fig,nm,'Eagle 采样诊断   |   '+title+'子运行','短线为假设保持段，浅橙为共同缺口。起止取训练记录与末次 epoch，无封装实测。父作业终态不代表子任务成功。','B*','audit/exposure_keys.csv | results/diagnostic/runs.csv | src/exposure.py',key,'native,first900','W',title,'假设性差额')
  if j==2:
   for i,s in enumerate([60,900,3600]):
    tt=pd.read_parquet(C/f'base{s}.parquet',filters=[('row_id','==',z.row_id)])
    xx=bx[i];xx.set_xlim(0,dur/3600);xx.set_ylabel('B*  (W)');xx.set_title(f'{s} 秒网格',loc='left',fontsize=11)
    for idx,label,color in [(tt.covered,'完整且覆盖达 95%',teal),(tt.phase=='tail','实际尾段',red)]:
     w=tt[idx];xx.hlines(w.B_W,w.i*s/3600,(w.i*s+w.duration_s)/3600,color=color,label=label,lw=2.5)
    if i==0:xx.legend(loc='lower right',bbox_to_anchor=(1,1.14),ncol=2,frameon=False)
   bx[-1].set_xlabel('从记录起点计（小时）')
   key2=key
 savefig(fig2,'F08','工程尺度对照   |   最长子运行的假设性差额','与 F06 为相同运行。按有效秒加权，实际尾段单列。不同面板采用各自纵轴，细节变化不能解释为仪表精度。','B*','results/diagnostic/q900.csv | results/diagnostic/q3600.csv | src/exposure.py',key2,'60/900/3600','W','最长','无校准')
if __name__=='__main__':
 published();diag();table('figures/index.csv',ix)
