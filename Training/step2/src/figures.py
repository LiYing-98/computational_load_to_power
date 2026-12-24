"""Regenerate research figures, plus a numeric extract for every panel."""
from common import *
import os
os.environ['MPLCONFIGDIR']=str(S/'.runtime/mpl')
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.ticker import PercentFormatter
fp=Path('C:/Windows/Fonts/msyh.ttc')
if fp.exists():font_manager.fontManager.addfont(str(fp))
navy='#142F46';b='#2860AC';g='#00867E';red='#CC552C';gold='#C49338';gray='#526978';ice='#E9EFF3'
mpl.rcParams.update({'font.family':'Microsoft YaHei','font.size':10.4,'axes.unicode_minus':False,'text.color':navy,'axes.labelcolor':gray,'axes.titlecolor':navy,'axes.titleweight':'bold','axes.titlepad':12,'axes.titlelocation':'left','axes.spines.right':False,'axes.spines.top':False,'axes.spines.left':False,'axes.edgecolor':'#C6D2DB','axes.axisbelow':True,'xtick.color':gray,'ytick.color':gray,'xtick.major.size':0,'ytick.major.size':0,'legend.frameon':False,'svg.hashsalt':'Training_step2','svg.fonttype':'path'})
o=outdir();(o/'figures').mkdir(exist_ok=True)
q=lambda f:pd.read_csv(o/(f+'.csv'),low_memory=False)
rows=[]
def canvas(no,title,note,size=(12,6.5),layout=(1,2),width=(1,1)):
 global fig,fid
 fid=f'FIG{no:02}'
 fig,ax=plt.subplots(*layout,figsize=size,gridspec_kw={'width_ratios':width} if layout[1]>1 else None)
 fig.subplots_adjust(top=.75,left=.083,bottom=.19,right=.959,wspace=.26,hspace=.5)
 fig.text(.045,.939,f'TRAINING    /    02      •      {no:02}',color=g,weight='bold',fontsize=11)
 fig.text(.045,.85,title,weight='bold',fontsize=19)
 fig.text(.045,.049,note,fontsize=10,color=gray)
 for a in np.atleast_1d(ax).ravel():a.grid(axis='y',color=ice,linewidth=.9)
 return ax
def save(topic,t,src,unit,ch,span,criteria,lim):
 write('figures/'+fid,t,o)
 for ext in ('png','svg'):
  fig.savefig(o/f'figures/{fid}.{ext}',dpi=175,metadata={'Date':None} if ext=='svg' else {})
 plt.close(fig)
 rows.append(dict(figure_group=fid,topic=topic,figure_id=fid,output_path='figures/'+fid+'.png',source_table='figures/'+fid+'.csv',redraw_script='src/figures.py',sample_unit=unit,channel=ch,time_range=span,filter=criteria,criteria_or_limitation=lim,parents=src,vector='figures/'+fid+'.svg'))
def label(a,x,y,s,color=navy,off=7,sz=10):
 a.annotate(s,(x,y),textcoords='offset points',xytext=(0,off),ha='center',color=color,fontsize=sz)
boards=q('boards/points')
core=boards[boards.phase=='core']
a,c=canvas(1,'同一块 H100 上任务差异明显，A10 上三组均值接近','S15a  ·  每种型号仅一块板，每项任务三次调用。横向比较同时改变模型结构、微批与算子。合成输入不代表真实语料。',width=(1.55,1))
order=['T4','L4','A10','A100-40GB','H100','H200','B200']
for i,(code,color,txt) in enumerate(zip(['W3','W4','W5'],[g,b,red],['W3  Qwen LoRA','W4  ResNet','W5  GPT-2 形状'])):
 h=core[core.workload==code]
 for j,k in enumerate(order):
  f=h[h.gpu_sku==k];x=j+(i-1)*.18
  a.plot([x,x],[f.mean_W.min(),f.mean_W.max()],c=color,lw=2)
  a.scatter([x],f.mean_W.mean(),s=34,c=color,label=txt if j==0 else None)
 z=h[h.gpu_sku=='H100']
 for j,r in enumerate(z.itertuples()):
  x=i+(j-1)*.18
  c.plot([x,x],[r.p05_W,r.p95_W],c=color,lw=4,alpha=.55,solid_capstyle='round')
  c.scatter(x,r.mean_W,color=color,s=40,zorder=3)
 label(c,i,z.p95_W.max(),f'{z.mean_W.mean():.1f} W',color)
a.set_xticks(range(7),[x.replace('-40GB','\n40 GB') for x in order]);a.set_ylim(0,max(core.mean_W)*1.32);a.legend(ncol=3,loc='upper left',fontsize=9,columnspacing=.8,handletextpad=0)
a.set_title('同板任务均值与重复极差  /  W');c.set_title('H100 三次调用的秒均功率 P05–P95');c.set_ylim(160,660);c.set_xticks(range(3),['W3','W4','W5'])
save('同板三任务与重复差异',core,'boards/points.csv','63 次调用、7 块板','单卡','core','W3–W5','分位区间非置信区间')
a,c=canvas(2,'半分钟内的起伏，与全窗首尾低谷应分开看','N10742795  ·  两节点四卡均摊。虚线为该分钟均值。图中首尾按观测位置划分，未取得可对齐的训练阶段事件。',width=(1.65,1))
t=q('nlr/bins').query("run_id=='N10742795' and origin_s==0 and scale_s==60 and representation=='whole' and kept").copy()
s=q('nlr/seconds')
a.plot(t.bin_start_s/60,t.actual_W,color=b,lw=1.9);a.axvspan(10,11,color=red,alpha=.3);a.scatter(10,t.iloc[10].actual_W,color=red,zorder=3)
a.set_title('完整观测中的 88 个分钟箱  /  W');a.set_xlabel('相对时间  /  min');a.set_ylim(0,2900);a.set_xlim(-1,89)
c.plot(s.start_s,s.mean_W,c=g,marker='.',lw=1.6);c.axhline(t.iloc[10].actual_W,ls='--',c=red)
c.set_title('第 600–630 秒  /  W');c.set_xlabel('相对时间  /  s');c.set_ylim(2000,2900)
save('完整观测与低谷',pd.concat([t[['bin_start_s','actual_W']].rename(columns={'bin_start_s':'start_s','actual_W':'mean_W'}).assign(bin_s=60),s.assign(bin_s=1)]),'nlr/bins.csv|nlr/seconds.csv','1 作业','G4 节点均摊','全窗及局部','3x/95%','条件同步')
a,c=canvas(3,'规模扩大后，深谷累计时长相近，占时却明显上升','S01 LoRA  ·  2、4、8、16 节点各 5、5、6、5 个作业。贡献方向为 16 减 2 节点，按作业等权。分解随状态定义变化。',width=(1,1.24))
x=q('nlr/groups').query("config_id.str.startswith('LoRA') and rule_id=='relative_binary' and window_kind=='full' and weighting=='job'",engine='python')
h=q('results/closure').query("left=='LoRA-02' and right=='LoRA-16' and window_kind=='full' and weighting=='job'").set_index('rule_id').loc[['relative_binary','fixed_binary','relative','fixed']].reset_index()
a.bar(range(4),x.deep_share,color=g,width=.6);a.set_ylim(0,.174);a.yaxis.set_major_formatter(PercentFormatter(1,0));a.set_title('半中位数以下的占时与累计秒数')
for i,r in enumerate(x.itertuples()):label(a,i,r.deep_share,f'{r.deep_share:.1%}\n{r.deep_s:.0f} 秒',g,5)
a.set_xticks(range(4),['8 卡','16 卡','32 卡','64 卡'])
c.grid(False);c.grid(axis='x',color=ice);c.axvline(0,color=gray,lw=.8)
for j,(key,color,title) in enumerate([('sum_power_effect_W',b,'状态功率'),('sum_time_effect_W',red,'时间占比')]):
 y=np.arange(4)+(.15-j*.3)
 c.barh(y,h[key],height=.25,color=color,label=title)
 for k,v in zip(y,h[key]):c.text(v+(-6 if v<0 else 6),k,f'{v:+.1f}',color=color,va='center',ha='right' if v<0 else 'left',fontsize=9)
c.set_yticks(range(4),['相对两档','固定两档','相对三档','固定三档']);c.set_xlim(-360,140);c.set_ylim(3.6,-1.15);c.set_title('四卡均值差分解  /  W 每节点');c.legend(ncol=2,loc='upper left',fontsize=9)
save('用卡规模与功率、占时分解',pd.concat([x,h],ignore_index=True),'nlr/groups.csv|results/closure.csv','21 作业','G4','全窗','作业等权','联合变化，后加二档敏感性')
a,c=canvas(4,'按相同日志单位核算，保存前的功率与电量排序均反转','S15a  ·  Qwen LoRA，每种型号每个阶段 3 次调用。连接仅标示组均值，保存与恢复发生换板。迭代数不保证更新成功。')
t=boards.query("workload=='W3' and gpu_sku in ['H100','H200']").copy()
for ax,key,title in [(a,'mean_W','单卡平均功率  /  W'),(c,'J_per_unit','每记录迭代电量  /  J')]:
 for j,(k,color) in enumerate([('H100',b),('H200',red)]):
  x=np.arange(3)+j*.24-.12;mu=t[t.gpu_sku==k].groupby('phase')[key].mean().loc[['core','steady','resume']].values
  ax.bar(x,mu,width=.235,color=color,label=k)
  for m,u in zip(x,mu):label(ax,m,u,f'{u:.2f}',color,6+7*j,9)
 ax.set_xticks(range(3),['主计量窗','保存前','恢复后']);ax.set_ylim(0,max(t[key])*1.28);ax.legend(ncol=2,loc='upper left');ax.set_title(title)
save('给定记录工作量的功率与电量',t,'boards/points.csv','18 调用','单板','core/steady/resume','W3 两型号','不能折算有效 token')

a,c=canvas(5,'保留长低谷可减少多数作业的分时误差，也有反例','S01  ·  46 个作业，共用 334 个完整 15 分钟窗。每个点为一次作业，同段取值并回填的误差只反映信息损失。')
h=q('nlr/simplification').query("rule_id=='matched' and origin_s==0")
for ax,scale in [(a,60),(c,900)]:
 x=h[h.scale_s==scale]
 for j,(k,color) in enumerate([('whole',b),('position',gold),('dips',g)]):
  v=x[x.representation==k].weighted_mae_W
  ax.scatter(j+.135*np.sin(np.arange(len(v))*9.3),v,s=17,c=color,alpha=.38,edgecolors='none')
  ax.plot([j-.23,j+.23],[v.median()]*2,color=color,lw=3)
  ax.text(j+.25,v.median(),f'{v.median():.1f}',color=color,va='center')
 ax.set_xticks(range(3),['整窗均值','首中尾','另保留长低谷']);ax.set_title(f'{scale//60} 分钟  ·  加权绝对误差及中位数  /  W');ax.set_xlim(-.45,2.66);ax.set_ylim(bottom=0)
save('曲线简化代价',h,'nlr/simplification.csv','46 作业','G4','相对起点','共同支持','作业等权分布，非预测误差')
a,c=canvas(6,'节点均摊掩盖 CPU 差异，交流输入另按事件核算','左图为 S01 同次四台主机的顶层代理。右图为 S04 独立来源，按合格轨迹和尝试分层平均。两图不能相减。')
u=q('nlr/nodes').query("run_id=='N10742981' and position=='full'").sort_values('proxy_W')
a.bar(range(4),u.proxy_W,color=[g]*3+[red],width=.64);a.axhline(u.proxy_W.mean(),color=navy,ls='--',lw=1)
for j,v in enumerate(u.proxy_W):label(a,j,v,f'{v:.1f}',navy,16 if j<3 else 6)
a.set_xticks(range(4),[f'节点 {i}' for i in range(1,5)]);a.set_ylim(0,360);a.set_title('N10742981  ·  CPU 代理  /  W')
v=q('node/phase_summary');v=v[(v.port=='ac')&(v.config_id.str.contains('gpt3|lora-8-'))]
for j,(k,color,name) in enumerate([('block',b,'训练块'),('eval',red,'评估')]):
 x=v[v.phase==k].sort_values('config_id');c.bar(np.arange(2)+j*.32-.16,x.mean_W/1000,width=.31,color=color,label=name)
 for i,val in enumerate(x.mean_W/1000):label(c,i+j*.32-.16,val,f'{val:.2f}',color)
c.set_xticks(range(2),['GPT-3  64 节点','LoRA  8 节点']);c.set_ylim(0,8.8);c.legend(loc='upper right',ncol=2);c.set_title('S04  ·  交流标签节点均值  /  kW')
save('CPU 与整机分项覆盖',pd.concat([u,v],ignore_index=True),'nlr/nodes.csv|node/phase_summary.csv','主机与基准尝试','代理与 AC 分列','全窗及事件窗','共同秒与可辨阶段','无同窗全分项')
ax=canvas(7,'同型号、同模型匹配后，训练方式之间仍有反向差值','X04  ·  按可见配置筛选且两侧均为 PASS_MAIN。每点是一组配对，重复用到相同记录。物理板、精度、有效工作量未完全匹配。',layout=(1,1),size=(12,5.8))
fig.subplots_adjust(left=.22,bottom=.24)
a=q('extension/method_pairs');a=a[a.both_main==True]
for i,(key,v) in enumerate(a.groupby(['method0','method1'])):
 x=v.delta_W.values
 ax.scatter(x,i+.16*np.sin(np.arange(len(x))*7.1),c=np.where(x<0,red,b),s=34,alpha=.7,edgecolors='none')
 ax.plot([np.median(x)]*2,[i-.26,i+.26],lw=2.5,color=navy)
 ax.text(332,i,f'中位  {np.median(x):+.1f} W',va='center',color=navy)
ax.axvline(0,ls='--',color=gray,lw=.9);ax.set_yticks([0,1,2],['LoRA 减全参  (25)','QLoRA 减全参  (27)','QLoRA 减 LoRA  (38)'])
ax.set_xlim(-120,455);ax.invert_yaxis();ax.set_xlabel('导出四卡合计均功率差  /  W');ax.set_title('相同模型、卡型、来源族、微批、序长、累积、并行及保存字段')
save('额外训练方式对照',a,'extension/method_pairs.csv','90 对','四卡导出合计','实际导出跨度','两侧 MAIN','同缺失字段不代表已控制')
write('figures/index',rows,o,True)
