"""R4 visual evidence. No smoothing or pooling across different observation supports."""
import os
from guard import O,rows,table,sha
os.environ.setdefault('MPLCONFIGDIR',str(O/'.runtime/mpl'))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
from matplotlib.lines import Line2D
import numpy as np
fam=next(f for f in ('Microsoft YaHei','Noto Sans CJK SC','Source Han Sans SC','PingFang SC') if f in {a.name for a in fm.fontManager.ttflist})
plt.rcParams.update({'font.family':fam,'axes.unicode_minus':False,'svg.hashsalt':'cpu-r4','font.size':11,'text.color':'#142E42','xtick.color':'#4C626E','ytick.color':'#4C626E'})
main='#142E42';sub='#476172';navy='#335A83';amber='#B85B2B';teal='#008571';grid='#D9E3E7'
D=O/'figures';D.mkdir(exist_ok=True,parents=True)
def sheet(title,subtitle,leg):
 f=plt.figure(figsize=(13.4,7.35),facecolor='white')
 f.text(.044,.913,title,fontsize=21,weight='bold')
 f.text(.045,.855,subtitle,fontsize=12,color=sub)
 f.legend([Line2D([0],[0],color=c,lw=4,linestyle=s) for k,c,s in leg],[k for k,c,s in leg],loc='center left',bbox_to_anchor=(.039,.798),ncol=3,frameon=False,fontsize=11.5,columnspacing=2.8)
 return f
def finish(f,n,notes):
 f.add_artist(Line2D([.044,.954],[.123,.123],transform=f.transFigure,color=grid,lw=1))
 for i,note in enumerate(notes):f.text(.045,.078-i*.042,note,fontsize=10.4,color=sub)
 for ext in ('png','svg'):f.savefig(D/(n+'.'+ext),dpi=175,metadata={'Date':None} if ext=='svg' else {})
 plt.close(f)
def frame(ax,axis):
 ax.set_axisbelow(True);ax.grid(axis=axis,color=grid,lw=.8)
 ax.tick_params(length=0,pad=5)
 for s in ax.spines.values():s.set_visible(False)
def contrast(M):
 names=('C1','C3B300','LoRA_only')
 keys=[('LoRA','first'),('LoRA','later'),('SD','first'),('SD','later')]
 f=sheet('两类业务的首窗误差都下降，扩散训练的后续误差却增大',
  '严格先结束历史  /  直接命中  /  43 次作业、309 个完整刻钟。每行内三种策略使用相同作业和有效区间。',
  [('业务常值   C1',navy,'-'),('两类均分段   C3B300',amber,'-'),('仅 LoRA 分段',teal,'-')])
 for i,(field,title,xmax,ticks,fmt) in enumerate([('MAE_job_W','作业等权平均绝对误差（W/节点）',10.5,[0,2,4,6,8,10],'.2f'),('abs_group_kWh','整组逐窗绝差和（kWh）',1.115,[0,.2,.4,.6,.8,1],'.3f')]):
  ax=f.add_axes([.19+i*.418,.204,.355,.465])
  ax.set_title(title,loc='left',weight='bold',fontsize=13,pad=12)
  ax.set_xlim(0,xmax);ax.set_ylim(3.51,-.50);ax.set_xticks(ticks);ax.set_yticks([])
  frame(ax,'x')
  for j,(b,t) in enumerate(keys):
   if i==0:
    r=M[b,t,'C1'];k=('LoRA' if b=='LoRA' else '扩散')+('  ·  首窗' if t=='first' else '  ·  后续')
    ax.text(-.055,j-.115,k,ha='right',va='center',transform=ax.get_yaxis_transform(),weight='bold',fontsize=12)
    ax.text(-.055,j+.185,f"{r['jobs']} 次作业 / {r['windows']} 窗",ha='right',va='center',transform=ax.get_yaxis_transform(),color=sub,fontsize=10)
   for k,(p,c) in enumerate(zip(names,(navy,amber,teal))):
    x=float(M[b,t,p][field]);y=j+(k-1)*.245
    ax.barh(y,x,.178,color=c);ax.text(x+.019*xmax,y,format(x,fmt),ha='left',va='center',color=c,fontsize=10.4,weight='bold')
  ax.axhline(1.5,color='#AFBEC6',lw=1)
 finish(f,'F01',['首窗从共同观测起点计时，分段按前 300 秒的有效交集折算。三次扩散作业只有首窗，后续不补零。','数据来自 results/metrics.csv 与 results/job_scores.csv。电量按同窗物理节点合计后取绝对值，随后跨窗求和。'])
def cases(W,J):
 f=sheet('首窗改善仍可能伴随后续持续高估',
  '两个退化作业的逐刻钟回放  /  每点为共同有效时间内的节点均值，未对缺测时段插值。两图纵轴范围不同。',
  [('CPU 代理观测',main,'-'),('业务常值   C1',navy,'--'),('业务分段   C3B300',amber,'-')])
 for i,(job,name) in enumerate([('N10742834','LoRA  ·  组合策略退化最大'),('N10742935','扩散  ·  主分析最大作业误差')]):
  ax=f.add_axes([.094+i*.47,.24,.386,.415]);frame(ax,'y')
  ax.set_title(name+'   '+job,loc='left',weight='bold',fontsize=12.5,pad=22)
  vals={p:sorted([w for w in W if w['run_id']==job and w['policy']==p],key=lambda a:int(a['start_s'])) for p in ('C1','C3B300')}
  n=len(vals['C1']);x=np.arange(n)+1
  assert all(int(r['start_s'])==900*k for k,r in enumerate(vals['C1']))
  ax.axvspan(.55,1.45,color='#EDF2F4')
  for p,z,c,sty,mark in [('C1','observed_W',main,'-','o'),('C1','predicted_W',navy,'--',None),('C3B300','predicted_W',amber,'-','s')]:
   ax.plot(x,[float(w[z]) for w in vals[p]],lw=2.2,color=c,ls=sty,marker=mark,ms=4 if n<6 else 2.8)
  ax.set_xticks(x if n<6 else [1,5,10,15,20,25,27]);ax.set_xlim(.55,n+.35)
  ax.set_ylabel('W/节点');ax.set_xlabel('完整刻钟序号')
  ax.set_ylim((243,268) if i==0 else (224,250))
  delta=[float(J[job,p]['MAE_job_W']) for p in ('C1','C3B300')]
  ax.text(0,1.018,'作业 MAE    %.2f  →  %.2f W/节点'%tuple(delta),transform=ax.transAxes,fontsize=10.4,color=sub)
 finish(f,'F02',['仅 LoRA 分段时，左图执行分段，右图保留业务常值。浅灰底标出首个完整刻钟。','数据来自 results/windows.csv 及 results/job_scores.csv，取 prior、native。折内参数只使用先结束的可用历史。'])
def main_run():
 def prior(file):return [r for r in rows(O/'results'/file) if r['scheme']=='prior' and r['view']=='native']
 M={(a['business'],a['period'],a['policy']):a for a in prior('metrics.csv')}
 W=prior('windows.csv')
 J={(a['run_id'],a['policy']):a for a in prior('job_scores.csv') if a['period']=='q15'}
 assert M['ALL','q15','LoRA_only']['most_harmed_job']=='N10742834' and M['ALL','q15','C3B300']['worst_job']=='N10742935'
 contrast(M);cases(W,J)
 table(D/'index.csv',[dict(figure=n,formats='png|svg',source=s,scheme='prior',view='native',run_id=k,description=d,font=fam,renderer=matplotlib.__version__) for n,s,k,d in [
  ('F01','results/metrics.csv|results/job_scores.csv','prior native all valid jobs, first and later','分业务首窗和后续的误差、电量'),
  ('F02','results/windows.csv|results/job_scores.csv','N10742834|N10742935','退化反例和持续高估')]])
 print(fam,matplotlib.__version__,'2 PNG + 2 SVG')
if __name__=='__main__':main_run()
