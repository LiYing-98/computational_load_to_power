"""Figures for the revised offline study. Reuse the stage typography and source tables."""
from fig4a import *
def publish(f,name,rows):
 out('revision/'+name+'.csv',rows)
 f.savefig(R/f'revision/{name}.svg',metadata={'Date':None})
 f.savefig(R/f'revision/{name}.png',dpi=175)
 f.savefig(R/f'.runtime/figa/{name}.png',dpi=68)
 plt.close(f)
def paired(ax,labels,left,right,keys,cap):
 x=np.arange(len(labels))
 ax.set_ylim(0,cap);ax.set_xticks(x,labels)
 for i,(v,k,c) in enumerate(zip((left,right),keys,(teal,gold))):
  bars=ax.bar(x+(i-.5)*.35,v,.318,color=c,label=k,zorder=2)
  ax.bar_label(bars,labels=[f'{m:.3f}'for m in v],color=c,padding=4,size=10.5)
 ax.legend(loc='upper right',ncol=2,frameon=False,columnspacing=1,handlelength=1)
def nlr():
 c1=read('revision/c1_summary.csv');c2=read('revision/c2_summary.csv')
 m=['rate','finite','offline'];names=['在线定时','有限请求','离线批量']
 assert [x['mode']for x in c1]==m
 f=frame('09','同机可先用五窗试算，跨机借值的误差明显增大','NLR Kestrel  ·  每个工况对应不同主机和会话。纵轴均为 CPU 双顶层代理的平均绝对误差（W），两图刻度不同。')
 ax=axes(f,[.07,.217,.39,.405],'缩短本机标定时间','按开始时刻筛选的 493 窗，开发集对照含较晚观测')
 paired(ax,[n+'\n'+x['n']+' 窗'for n,x in zip(names,c1)],[float(x['full_MAE_W'])for x in c1],[float(x['early_MAE_W'])for x in c1],['全开发集','最早五窗'],2.69)
 ax=axes(f,[.552,.217,.392,.405],'借用另外两台主机的常量','全部 495 个留出窗，供体仅用开发集，各占一半')
 own=[x for x in c2 if x['method']=='own'and x['mode']!='pooled']
 other=[x for x in c2 if x['method']=='borrowed'and x['mode']!='pooled']
 assert [x['mode']for x in own]==[x['mode']for x in other]==m
 paired(ax,[n+'\n'+x['n']+' 窗'for n,x in zip(names,own)],[float(x['MAE_W'])for x in own],[float(x['MAE_W'])for x in other],['本机','异机借值'],20)
 pooled=[x for x in c2 if x['mode']=='pooled']
 note(f,'按全部留出窗等权计算，本机与借值的 MAE 分别为 '+' 和 '.join(format(float(x['MAE_W']),'.3f')for x in pooled)+' W。绝对误差超过 10 W 的窗口分别为 '+' 和 '.join(x['over_10W'] for x in pooled)+' 个。','来源   NLR 312，C1、C2 逐窗表。10 W 只作示例。三个会话不能确定通用的最低标定窗数，也不能分离主机、工况与日期的影响。')
 publish(f,'09_calibration',[dict(section=t,**r)for t,rows in [('C1',c1),('C2',c2)]for r in rows])
def precision():
 a=read('revision/c3_calibrations.csv');b=read('revision/c4_intervals.csv');s=read('revision/c4_summary.csv')[0]
 f=frame('10','分部署标定降低误差，舍入精度限制了档间判断','左图比较两种常量估算的留出误差。右图展示原表取整可容纳的功率范围，两组证据各自独立。')
 ax=axes(f,[.075,.238,.371,.392],'Blackwell  /  逐档选择标定点','每轮留出其余八个原报均值，纵轴为 MAE（W）')
 for k,c,label,marker in [('shared',gold,'共用常量','o'),('separate',teal,'分部署常量','s')]:
  v=[float(x[k+'_MAE_W'])for x in a]
  ax.plot(range(5),v,c=c,label=label,lw=2.5,marker=marker,ms=8)
  for i,y in enumerate(v):ax.text(i,y+(1.02 if k=='shared'else -1.96),f'{y:.3f}',ha='center',color=c,size=10.7)
 ax.set_xlim(-.4,4.4);ax.set_ylim(0,29);ax.set_xticks(range(5),[x['rate']for x in a])
 ax.set_xlabel('标定档（请求/秒）',labelpad=8);ax.legend(loc='upper center',ncol=2,frameon=False)
 ax=axes(f,[.55,.238,.395,.392],'ORFEO  /  八组舍入范围','圆点为反算值，色带为交集，虚线为 474 W 示例','x')
 ax.axvspan(float(s['common_lo_W']),float(s['common_hi_W']),color='#B7E4DD')
 ax.axvline(474,c=gold,ls='--',lw=1.35)
 for j,x in enumerate(b):
  ax.plot([float(x['lo']),float(x['hi'])],[j,j],color=blue,lw=3,solid_capstyle='round')
  ax.scatter(float(x['CPU_est_W']),j,color=blue,ec='white',lw=1.5,s=88,zorder=4)
 ax.set_yticks(range(8),[x['id'] for x in b]);ax.set_ylim(7.6,-.6);ax.set_xlim(442,518)
 ax.set_xlabel('CPU 平均功率（W）',labelpad=8)
 note(f,'分部署标定在五轮中均降低 MAE。ORFEO 八行的共同可行范围为 %.5f～%.5f W，不能据此确定固定功率。'%(float(s['common_lo_W']),float(s['common_hi_W'])),'来源   Blackwell v2 表 III、ORFEO 表 VI。左图五轮复用同一组十个均值。右图按能量与速率各放宽 0.005，范围只反映原表精度。')
 publish(f,'10_precision',[dict(section=t,**r)for t,rows in [('C3',a),('C4',b),('C4_common',[s])]for r in rows])
if __name__=='__main__':nlr();precision()
