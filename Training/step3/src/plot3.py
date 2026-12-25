"""从交付分析表重绘中文图。"""
import argparse
from pathlib import Path
import pandas as pd,numpy as np
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties
from matplotlib.ticker import MaxNLocator
p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=Path('.'));p.add_argument('--repo');a=p.parse_args()
O=a.out.resolve();D=O/'results';F=O/'figures';F.mkdir(parents=True,exist_ok=True)
def read(k):return pd.read_csv(D/(k+'.csv'),low_memory=False)
def export(k,v):v.to_csv(F/(k+'.csv'),index=False,encoding='utf-8-sig',float_format='%.12g',lineterminator='\n')
font=FontProperties(fname='C:/Windows/Fonts/msyh.ttc').get_name()
ink='#102D48';muted='#516980';blue='#355CA5';teal='#027F77';gold='#CF7517';red='#B83C4C'
mpl.rcParams.update({'font.family':font,'axes.spines.top':False,'axes.spines.right':False,'axes.spines.bottom':False,'axes.spines.left':False,'axes.unicode_minus':False,'font.size':10,'text.color':ink,'xtick.color':muted,'ytick.color':muted,'axes.labelcolor':muted,'axes.titlecolor':ink,'axes.titleweight':'bold','xtick.major.size':0,'ytick.major.size':0,'axes.axisbelow':True})
def frame(i,title,sub,foot,rows=2,cols=1,h=7.3,left=.091):
 fig,axes=plt.subplots(rows,cols,figsize=(12.4,h),squeeze=False)
 fig.subplots_adjust(bottom=.155,top=.763,left=left,right=.952,hspace=.57,wspace=.27)
 fig.text(.051,.94,'TRAINING    /    STEP 3                                     '+i,color=teal,fontsize=10,weight='bold')
 fig.text(.05,.875,title,fontsize=19,weight='bold')
 fig.text(.051,.824,sub,color=muted,fontsize=10)
 fig.text(.05,.034,foot,color=muted,fontsize=9,linespacing=1.6)
 for ax in axes.flat:ax.grid(axis='y',color='#E6EDF1',lw=.9)
 return fig,axes.ravel()
def done(fig,k):
 fig.savefig(F/(k+'.png'),dpi=170,facecolor='white',metadata={'Software':'Training Step 3'});plt.close(fig)
r=read('runs');g=read('shape').query("protocol=='A'").merge(r[['run_id','quality','task']])
g['type']=np.where(g.quality=='PASS_LIMITED','X04 受限',g.source+' '+g.task)
labs=['S01 LoRA','S01 SD','X04 full','X04 lora','X04 qlora','X04 受限']
cats=['近稳','阶段变化','孤立','不规则或低幅','多段密集候选','链内规则','近似或局部周期','不可判']
colors=['#83C8CA','#37639A','#D8B46B','#D6E2EE','#B45C3B','#12766C','#833E65','#949494']
m=pd.crosstab(g.type,g['shape']).reindex(index=labs,columns=cats,fill_value=0)
export('F01',m.reset_index())
fig,(ax,)=frame('F01','有多段密集低谷的作业，未必有连续周期','A 层全窗形态，按互斥类别计数。色块标作业或导出份数，右侧另列连续至少 3 个完整间隔的数量。','S01 为每节点四卡均摊，约 0.2 秒采集，缺测即断。X04 为四卡压缩导出，间距按作业核算。受限层不计入主比较。\n规则优先标密集组，组内可能有规则链。不可判为 0 仅表示当前分辨率足以执行描述分类。',1,1,7.1,.163)
ax.grid(False);y=np.arange(len(m));left=y*0.;total=m.sum(axis=1).values
for name,c in zip(cats,colors):
 w=m[name].values/total*100;ax.barh(y,w,left=left,height=.59,color=c,label=name)
 for j,n in enumerate(m[name]):
  if n and w[j]>1.8:ax.text(left[j]+w[j]/2,j,str(n),va='center',ha='center',color=ink if c in (colors[0],colors[2],colors[3]) else 'white',weight='bold')
 left+=w
for j,l in enumerate(labs):ax.text(103,j,'%d / %d'%(sum(g.loc[g.type==l,'chains']>0),total[j]),va='center',color=teal,weight='bold')
ax.set_xlim(0,113);ax.set_yticks(y,labs);ax.set_xticks(range(0,101,20),['%d%%'%v for v in range(0,101,20)]);ax.invert_yaxis()
ax.legend(loc='lower center',bbox_to_anchor=(.46,-.265),ncol=8,fontsize=9,frameon=False,handlelength=1,columnspacing=1)
fig.subplots_adjust(bottom=.252);done(fig,'F01')
win=read('windows');q=win[(win.origin_s==0)&(win.scale_s==60)]
z=read('zoom');mm=q[(q.run_id=='N10742981')&(q.protocol=='A')&(q.method=='M0')]
full=read('groups').query("run_id=='N10742981' and limit_s==60 and n>1")
export('F02',pd.concat([z[['t_s','W','bin_s']],mm[['bin_start_s','actual_W','scale_s']].rename(columns={'bin_start_s':'t_s','actual_W':'W','scale_s':'bin_s'})]))
fig,(ax,bx)=frame('F02','约 20 秒的深谷在分钟均值中几乎消失','S01  ·  N10742981  ·  扩散训练，4 节点共 16 张 H100。纵轴均为每节点四卡 GPU 平均功率。','原始 NVML 约 0.2 秒采集。蓝绿线为实测积分的 0.5 秒完整箱，空白处有缺测。橙线为有效时间加权分钟实测。\n上图淡色区为 60 秒分组规则识别的密集时段，不能直接标为评估。',h=8)
for t in full.itertuples():ax.axvspan(t.start_s/60,t.end_s/60,color='#FBE7CA')
ax.plot(z.t_s/60,z.W/1000,lw=.33,color=teal,alpha=.74);ax.step(mm.bin_start_s/60,mm.actual_W/1000,where='post',lw=1.25,color=gold)
ax.set(xlim=(0,122),ylim=(0,3),ylabel='功率 / kW',xlabel='经过时间 / min')
for a0 in [ax,bx]:a0.set_yticks([0,1,2,3])
bx.step(z.t_s,z.W/1000,where='post',color=teal,lw=1.6)
for t in mm[mm.bin_start_s.between(1200,1320)].itertuples():
 bx.hlines(t.actual_W/1000,t.bin_start_s,t.bin_end_s,color=gold,lw=2.5)
 bx.text(t.bin_start_s+30,1.5,'%.3f kW'%(t.actual_W/1000),ha='center',color='#9C5100',bbox=dict(facecolor='white',edgecolor='none',alpha=.94,pad=1))
bx.set(xlim=(1190,1390),ylim=(0,3),ylabel='功率 / kW',xlabel='局部经过时间 / s')
bx.set_xticks(np.arange(1190,1391,20));done(fig,'F02')
d=read('cycles');sub=['N10742981','N10742982','N10742983','N10742986','N10742988','N10742992','N10742993','N10742994']
q3=d[d.run_id.isin(sub)].merge(r[['run_id','span_s','cards']]);export('F03',q3)
fig,(ax,)=frame('F03','同为 16 卡，密集段数量与内部节奏仍有差别','S01  ·  扩散训练。前五行为全部 4 节点作业，后三行为 8 节点对照。每条短线标一个主体低谷起点。','蓝绿色为合格完整间隔起点，橙色为未配对、截断或不连续的间隔起点。灰线为观测跨度。横轴为实际经过时间。\n原始采集约 0.2 秒。每节点四卡均摊低于 1,400 W 且连续至少 5 秒，组间起点相隔超过 60 秒。',1,1,7.4,.2)
ax.grid(False)
for i,key in enumerate(sub):
 v=q3[q3.run_id==key];ax.hlines(i,0,v.span_s.iloc[0]/60,color='#CEDAE5',lw=2)
 ax.vlines(v.start_s/60,i-.25,i+.25,color=np.where(v.complete,teal,gold),lw=1.5)
ax.set_yticks(range(len(sub)),[f'{l}   /   {16 if i<5 else 32} 卡' for i,l in enumerate(sub)])
ax.invert_yaxis();ax.set(xlim=(0,125),xlabel='经过时间 / min');ax.grid(axis='x',color='#E7EEF4')
done(fig,'F03')
pa=read('pairwise').query("scenario=='common' and method in ['M1','M2','M3','M4','M2L']")
for lab,ix in [('A','F05A'),('B','F05')]:
 fg,axs=frame(ix,('后半段顺推' if lab=='B' else '同窗重构')+'中，各表达相对常值的误差变化','横轴为同一作业 M0 的 MAE 减候选 MAE（W）。向右为改善。细点为单个作业，粗线为四分位区间，菱形为中位数。','S01 每节点四卡，X04 压缩四卡，均按完整刻钟与对应分钟的共同有效时间。每行 n 为实际配对数，不跨行比较绝对排名。\nM3 为 20 次模拟均线。M2L 为局部阈值敏感性。左侧白底区域为误差增大，面板横轴范围各异。',2,2,9,.126)
 vv=pa[pa.protocol==lab];export(ix,vv)
 for ax,(s,t) in zip(axs,[('S01',900),('X04',900),('S01',60),('X04',60)]):
  v=vv[(vv.source==s)&(vv.scale_s==t)]
  names=[]
  for i,method in enumerate(['M1','M2','M3','M4','M2L']):
   y=v[v.method==method].vs_M0.to_numpy();a,b,c=np.quantile(y,[.25,.5,.75]);names.append(f'{method}   n={len(y)}')
   ax.scatter(y,i+.12*np.sin(2.39*np.arange(len(y))),s=9,alpha=.42,c=np.where(y>0,teal,red))
   ax.hlines(i,a,c,color=ink,lw=2.7);ax.scatter([b],[i],marker='D',color=ink,s=34)
  ax.set_title(s+('    /    15 分钟' if t==900 else '    /    1 分钟'),loc='left',fontsize=12,pad=10)
  ax.set_yticks(range(5),names,fontsize=9);ax.set_ylim(4.55,-.55);ax.axvline(0,color=muted,lw=1);xm=ax.get_xlim();ax.axvspan(0,xm[1],color='#E9F7F4',zorder=-2);ax.set_xlim(xm);ax.xaxis.set_major_locator(MaxNLocator(6))
 done(fg,ix)
fig,axs=frame('F07','固定周期改善与阶段外推失效可以同时出现','B 层。仅以各作业前半段估参。以下绘制所有完整后段分钟，未要求能凑成完整刻钟。','实测为有效时间积分，缺测不补零。N10742981 每节点均摊四卡，X04_083 为四卡导出，间隔中位 12 秒。\n这两份前窗的密集段不足以确定下一次切换，M4 回落到主体常值。比较只针对本次运行后半段。',h=8.5)
parts=[]
for ax,key in zip(axs,['N10742981','X04_083']):
 v=q[(q.run_id==key)&(q.protocol=='B')&(~q['tail'])&q.method.isin(['M0','M2','M4'])];parts.append(v)
 for k,c in [('M0',gold),('M2',blue),('M4',red)]:
  g=v[v.method==k];x=g.bin_start_s.to_numpy()/60
  if k=='M0':ax.stairs(g.actual_W,np.r_[x,x[-1]+1],baseline=None,color=teal,label='实测积分',lw=1.9)
  ax.stairs(g.reconstructed_W,np.r_[x,x[-1]+1],baseline=None,label=k,color=c,lw=1.45,linestyle='--' if k=='M4' else '-')
 ax.set(xlabel='经过时间 / min',ylabel='功率 / W',xlim=(x[0],x[-1]+1));ax.set_title(key+'    /    '+('16 张 H100' if key[0]=='N' else '4 张 H200'),loc='left')
 ax.legend(loc='lower right',bbox_to_anchor=(1,1),ncol=4,frameon=False)
export('F07',pd.concat(parts));done(fig,'F07')
