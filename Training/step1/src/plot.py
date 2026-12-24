"""Recreate Chinese report figures from portable numeric tables. No fitting."""
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from matplotlib.font_manager import fontManager,FontProperties
from matplotlib.lines import Line2D
import matplotlib.ticker as mt
from pathlib import Path
import numpy as np,pandas as pd,sys
D=Path(sys.argv[1]);P=D/'figures';P.mkdir(exist_ok=True)
fp=Path('C:/Windows/Fonts/msyh.ttc')
if fp.exists():fontManager.addfont(str(fp))
mpl.rcParams.update({'font.family':'Microsoft YaHei','axes.unicode_minus':False,'font.size':11,'text.color':'#17334B','axes.labelcolor':'#254455','xtick.color':'#385362','ytick.color':'#385362','axes.spines.top':False,'axes.spines.right':False,'axes.edgecolor':'#B8C8CF','svg.fonttype':'path','svg.hashsalt':'training_step1','figure.facecolor':'white'})
A='#006E75';B='#D46329';C='#4C63A2';K='#142F49';GRID='#DBE5EB'
idx=[]
def start(title,sub,h=6):
 f=plt.figure(figsize=(12,h))
 f.text(.04,1-.27/h,title,fontsize=18,fontweight='bold',va='top',color=K)
 f.text(.04,1-.76/h,sub,fontsize=10.5,va='top',color='#405E73')
 return f
def save(f,id,topic,n,ref,note):
 f.text(.04,.18/f.get_figheight(),note,fontsize=9.3,color='#435D6F',va='bottom')
 f.savefig(P/(id+'.png'),dpi=165);f.savefig(P/(id+'.svg'),metadata={'Date':None});plt.close(f)
 idx.append(dict(figure_group=id[:3],topic=topic,figure_id=id,file_path='figures/'+id+'.png',data_ref=ref,script_path='src/plot.py',coverage=n,status='已绘制',reason=note,vector='figures/'+id+'.svg'))
def style(ax,axis='y'):
 ax.grid(axis=axis,color=GRID,lw=.8);ax.set_axisbelow(True);ax.tick_params(length=0,pad=6)
def lines(cols,names):return [Line2D([],[],color=c,marker='o',lw=1.8,label=l) for c,l in zip(cols,names)]
def table(name):return pd.read_csv(D/(name+'.csv'))
f=start('训练作业中的计算、通信与等待','执行关系示意   /   一次更新可以包含多个微批，图中只展开其中两次。横向位置表示依赖顺序。',5.8)
ax=f.add_axes([.15,.14,.8,.63]);ax.set_xlim(0,100);ax.set_ylim(-.55,4.8);ax.set_yticks(range(5),['内存与存储','机内与机外通信','GPU','CPU 与数据线程','训练作业']);ax.set_xticks([]);style(ax)
for r,l,b,w,c in [(4,'初始化',0,14,C),(4,'训练步与常规等待',15,51,A),(4,'评估',67,10,C),(4,'保存',78,10,C),(4,'收尾释放',89,11,C),(3,'加载模型',0,14,K),(3,'准备微批 1',15,15,K),(3,'预取微批 2',31,16,K),(3,'卸载 / 回传',49,14,K),(3,'数据整理',67,10,K),(2,'前向',18,8,A),(2,'反向累积',27,12,A),(2,'前向',40,8,A),(2,'反向',49,8,A),(2,'更新',58,8,A),(2,'验证',67,10,A),(1,'参数收集',15,11,B),(1,'分片通信',36,12,B),(1,'梯度同步',50,11,B),(1,'屏障',85,9,B),(0,'权重读取',0,14,C),(0,'缓冲 / I/O 与预取',16,30,C),(0,'状态搬运',48,15,C),(0,'检查点写出',78,17,C)]:
 ax.add_patch(Rectangle((b,r-.29),w,.58,color=c));ax.text(b+w/2,r,l,ha='center',va='center',color='white',fontsize=9.4)
save(f,'A01','机制','非实测','reports/mechanism.md','计算与通信允许重叠。具体同步及卸载位置由框架和策略决定，不能将各行长度相加。')
j=table('nlr/jobs');v=j[j.phase=='observed'];p=table('boards/plot')
def dots(a,b,cols,title,field,labels,yrange=None):
 style(a);a.set_title(title,loc='left',pad=10,fontsize=12)
 for i,g in enumerate(labels):
  for k,(task,c) in enumerate(cols):
   s=b[(b.n==g)&(b.task==task)][field]
   if s.empty:continue
   off=i+(k-.5)*.31
   a.scatter(off+np.linspace(-.07,.07,len(s)),s,s=27,color=c,alpha=.76,edgecolor='white',lw=.45)
   a.plot([off-.12,off+.12],[s.median()]*2,color=c,lw=2.5)
 a.set_xticks(range(len(labels)),[str(l) for l in labels]);a.set_xlabel('作业节点数')
 if yrange:a.set_ylim(*yrange)
def legend(f):f.legend(handles=lines([A,B],['Llama-2 70B LoRA','Stable Diffusion v2']),loc='upper right',bbox_to_anchor=(.96,.97),ncol=2,frameon=False,fontsize=10)
for field,id,title,yrange in [('mean_W','F02','四卡功率差异随窗口和节点规模改变',(1500,2650)),('cpu_proxy_W','F05','相同节点规模下，LoRA 作业的 CPU 代理中位数更高',(214,290))]:
 f=start(title,'Kestrel   /   21 个 LoRA 作业、25 个扩散训练作业。点为一次作业中按节点均摊的 W，横线为组中位数。')
 legend(f)
 for m,(ph,label) in enumerate([('observed','A    共同观测跨度'),('inner80','B    中间 80% 候选窗')]):
  a=f.add_axes([.085+.475*m,.21,.385,.535])
  dots(a,j[j.phase==ph],[('LoRA',A),('SD',B)],label,field,[1,2,4,8,16],yrange)
  if m==0:a.set_ylabel('四卡合计（W/节点）' if id=='F02' else '双顶层代理（W/节点）')
 save(f,id,title,'46 jobs × 2 windows','nlr/jobs.csv','有效交集计时，未标定跨机时钟。中央窗口保留常规等待和评估，无法据此确认稳定训练。'+('' if id=='F02' else '不代表完整 CPU 封装，亦无卸载开关对照。'))
q=p[p.study=='core']
f=start('同一块卡上，不同训练负载的功率差异并不固定','S15a   /   7 个型号，每型号 1 块卡，3 种负载各 3 次约 180 秒的记录，共 63 窗。')
ax=f.add_axes([.095,.18,.87,.52]);style(ax)
labs=['A10','T4','L4','A100-40GB','H100','H200','B200']
for k,(task,c) in enumerate(zip(['W3','W4','W5'],[A,B,C])):
 for i,g in enumerate(labs):
  s=q[(q.gpu_sku==g)&(q.workload==task)].mean_W
  assert len(s)==3
  off=i+(k-1)*.23
  ax.scatter(off+np.array([-.045,0,.045]),s,color=c,s=27,alpha=.8)
  ax.plot([off-.08,off+.08],[s.mean()]*2,color=c,lw=2)
ax.set_xticks(range(7),labs);ax.set_ylabel('单卡均功率（W）');ax.set_ylim(bottom=0)
f.legend(handles=lines([A,B,C],['Qwen2.5-1.5B LoRA','ResNet-50','GPT-2 small 形状']),loc='upper left',bbox_to_anchor=(.08,.79),ncol=3,frameon=False)
save(f,'F02b','真实单卡对照','63 windows','boards/plot.csv','横线为三次均值。不同任务的批量、计算路径和数据不同，同卡重复不能代表型号内的全部板卡。')
b=p[p.study=='boards'].copy();b['Wh']=b.energy_kWh*1000
f=start('完成相同的训练循环，功率较高的卡也可能耗电较少','S15b   /   ResNet-50，合成输入，批量 256，种子 2193。每型号 4 块板，每板 10 段 × 150 次循环。')
for k,(col,title) in enumerate([('mean_W','平均功率（W）'),('valid_s','有效时长（s）'),('Wh','板卡电量（Wh）')]):
 a=f.add_axes([.068+k*.322,.195,.252,.535]);style(a);a.set_title(title,loc='left',fontsize=12,pad=12)
 for i,(g,c) in enumerate(zip(['A100-80GB','H100','H200'],[C,A,B])):
  s=b[b.gpu_sku==g][col];assert len(s)==4
  a.bar(i,s.mean(),width=.62,color=c,alpha=.2);a.plot([i-.31,i+.31],[s.mean()]*2,color=c,lw=2)
  a.scatter(i+np.linspace(-.17,.17,4),s,color=c,s=24)
  a.text(i,s.max()+b[col].max()*.05,f'{s.mean():.2f}',ha='center',color=c,weight='bold')
 a.set_ylim(0,b[col].max()*1.25);a.set_xticks(range(3),['A100\n80 GB','H100','H200'])
save(f,'F03','三量同口径对照','12 boards','boards/plot.csv','柱为板卡等权均值，点为单板。仅含标记循环，不含作业首尾，循环次数不保证成功更新次数。此视觉任务不替代大模型。')
b=table('nlr/curves');b=b[b.run_id=='N10742766']
f=start('相同作业在不同平均时长下的峰值','N10742766   /   8 节点 LoRA，同一日志起点。上图为整个观测跨度，下图放大中央 80% 内固定的 600–780 s。',7)
for i in range(2):
 ax=f.add_axes([.1,.56-i*.405,.855,.265]);style(ax)
 for size,c in [(1,'#38848C'),(60,B),(900,C)]:
  if i==1 and size>1:continue
  a=b[b.scale_s==size];x=a.bin_start_s.to_numpy();y=a.G4_W.to_numpy()
  ax.stairs(y,np.r_[x,x[-1]+size],baseline=None,color=c,linewidth=.8 if size==1 else 2.3,label=f'{size} 秒')
 if not i:
  ax.legend(ncol=3,frameon=False,loc='lower right',fontsize=10);ax.axvspan(600,780,color=K,alpha=.09)
  ax.set_xlim(0,2079)
 else:ax.set_xlim(600,780);ax.set_ylim(1800,2850)
 ax.set_ylabel('四卡 W/节点');ax.set_xlabel('距共同观测起点（s）')
save(f,'F04','时序与局部','1 job','nlr/curves.csv','每箱覆盖低于 95% 处断线，尾箱剔除。按 LoRA 最小作业号选取。无训练步与评估事件，低谷不指定原因。')
b=pd.read_csv('../../Node/step5/cooling/facts.csv');b['delta']=b.N_W-b.G_W;b.to_csv(P/'node_means.csv',index=False,lineterminator='\n')
f=start('两台八卡服务器的报告均值与差额','S02   /   前 5 行为 QLoRA，后 3 行为视觉语言任务。每行两台机器各 1 项论文均值，共 16 项。',6.9)
for k,(col,title) in enumerate([('N_W','节点管理读数（W）'),('G_W','八卡遥测（W）'),('delta','报告均值差（W）')]):
 a=f.add_axes([.202+k*.266,.15,.223,.59]);style(a,'x');a.set_title(title,loc='left',fontsize=11,pad=8)
 for i,(name,t) in enumerate(b.groupby('model',sort=False)):
  vals=[t.loc[t.side==side,col].iloc[0] for side in ['Liquid','Air']]
  a.plot(vals,[i,i],color='#A5B9C2',lw=2);a.scatter(vals,[i,i],color=[A,B],s=38,zorder=3)
 a.set_yticks(range(8),b.model.unique() if k==0 else ['']*8,fontsize=9);a.invert_yaxis();a.axhline(4.5,color=GRID);a.locator_params(axis='x',nbins=4)
f.legend(handles=lines([A,B],['液冷配置','风冷配置']),loc='upper right',bbox_to_anchor=(.97,.96),ncol=2,frameon=False)
save(f,'F06','节点文献对照','16 summary cells','figures/node_means.csv','差额为报告 N 均值减 G 均值，不具备同窗 B 或 R 资格。CPU 配置、风扇和散热条件共同变化。')
smc=table('node/smc');kilt=table('node/kilt');x=table('survey/runs')
groups=[
 ['S01   LoRA · H100',sum(v.task=='LoRA'),'四卡/台','代理','缺','观测窗','缺','缺'],
 ['S01   扩散 · H100',sum(v.task=='SD'),'四卡/台','代理','缺','观测窗','缺','缺'],
 ['S15a   三类训练 · 7 型卡',p[p.family_id=='S15a'].original_job_id.nunique(),'单卡','缺','缺','标记窗','缺','缺'],
 ['S15b   ResNet · 3 型卡',p[p.family_id=='S15b'].original_job_id.nunique(),'单卡','缺','缺','循环段','缺','缺'],
 ['S05   编码器 · Volta',len(x),'双卡','缺','缺','观测窗','缺','缺'],
 ['S04   MLPerf · H100',smc[smc.qualifies==1].run_id.nunique(),'缺','缺','AC / DC','基准段','缺','缺'],
 ['S03   BNL 与 Dell',sum(kilt.source!='SMC'),'缺','缺','处理表','记录段','缺','缺'],
 ['S02   双机 · H100',len(b),'均值','缺','均值','论文','缺','缺']]
hdr=['来源与任务','数量','GPU','CPU','整机','时间','B','R']
pd.DataFrame(groups,columns=hdr).to_csv(P/'evidence.csv',index=False,lineterminator='\n')
f=start('训练记录覆盖了哪些功率分项','逐次记录、处理表与论文汇总分层列示。最右两列要求整机与分项有明确的同机共同有效窗口。',6.9)
ax=f.add_axes([.045,.165,.91,.635]);ax.set_xlim(0,10);ax.set_ylim(-.5,len(groups)+.5);ax.axis('off')
cuts=[0,2.93,3.92,5.11,6.17,7.41,8.62,9.31,10]
for i,line in enumerate([hdr]+groups):
 for c,txt in enumerate(line):
  x0,x1=cuts[c:c+2];y=len(groups)-i;col=K if not i else ('#EEF3F6' if c<2 or txt=='缺' else '#FCECD8' if txt in ['代理','处理表','均值','论文'] else '#D4EDE9')
  ax.add_patch(Rectangle((x0,y-.465),x1-x0-.028,.93,color=col,lw=0))
  ax.text(x0+.10 if c==0 else (x0+x1)/2,y,txt,va='center',ha='left' if not c else 'center',color='white' if not i else '#80919D' if txt=='缺' else K,fontsize=10.4)
save(f,'F01','分目标覆盖','作业链、处理工况与汇总分别计数','figures/evidence.csv','前六行按作业或作业链，S04 只计至少一个分支有足够覆盖的作业。末两行为处理工况和文献均值，数量不能相加。')
pd.DataFrame(idx).to_csv(P/'index.csv',index=False,lineterminator='\n')
