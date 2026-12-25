"""R02. Paired supports, scale-specific tolerance ledger and visuals."""
from raw import *
from baseline import rows
import pandas as pd
from collections import Counter
def mix(g):return '|'.join('%s×%s'%(k,v) for k,v in sorted(Counter(g).items())) or '无'
def save(df,p):df.to_csv(p,encoding='utf-8-sig',index=False,float_format='%.12g',lineterminator='\n')
def main(R,O):
 T=O/'results';p=T/'omit';q=pd.read_csv(T/'omission.csv')
 r=pd.read_csv(T/'jobs.csv');r=r[r.quality!='PASS_LIMITED'];out=[]
 assert len(r)==168
 # Conditional supports appear only if at least one event can be replaced.
 for key,g in q.groupby('task family reference scale_s scope origin_s threshold'.split()):
  task,fam,ref,d,scope,origin,t=key;pop=r[r.task==task]
  n=len(pop);h=g[g.bins>0]
  if not len(h):continue
  hit=h[h.affected_bins>0];support=len(h)
  worst=hit.loc[hit.worst_abs_W.idxmax()] if len(hit) else h.iloc[0]
  out.append(dict(task=task,family=fam,reference=ref,scale_s=d,scope=scope,origin_s=origin,threshold=t,total=n,population_cards=mix(pop.active_cards),with_intervention=len(g),not_identified=n-len(g),without_bins=len(g)-support,common_n=support,common_cards=mix(h.cards),affected_jobs=len(hit),bins=h.bins.sum(),affected_bins=h.affected_bins.sum(),duration_s=h.valid_s.sum(),events_per_record_sum=h.n_events.sum(),MAE_mean_W=h.mae_W.mean(),MAE_med_W=h.mae_W.median(),MAE_Q1_W=h.mae_W.quantile(.25),MAE_Q3_W=h.mae_W.quantile(.75),hit_med_W=hit.affected_mae_W.median(),max_W=worst.worst_abs_W,worst_id=worst.run_id if len(hit) else '',worst_s=worst.worst_start_s,delta_pct_median=h.delta_pct.median(),delta_pct_max_abs=h.delta_pct.abs().max(),signed_kWh_median=h.delta_kWh.median(),absolute_kWh_median=h.abs_kWh.median(),group_signed_kWh_median=h.group_delta_kWh.median(),exclusions='未识别含无候选、分辨率不足或参照不明，见frequency；另扣无本尺度合格箱'))
 save(pd.DataFrame(out),p/'summary.csv')
 def select(f,ref,scope,d):
  return q[(q.family==f)&(q.reference==ref)&(q.threshold==.95)&(q.origin_s==0)&(q.bins>0)&(q.scope==scope)&(q.scale_s==d)]
 out=[]
 for a,b,first,second in [('local_short','local_short','median','stage_mean'),('isolated','isolated','median','stage_mean'),('cluster','cluster','median','stage_mean'),('main_long','main_long','median','stage_mean'),('local_long','local_long','median','stage_mean')]:
  for d,scope in [(60,'native'),(60,'common'),(900,'common'),(900,'all_valid')]:
   data=select(a,first,scope,d).merge(select(b,second,scope,d),on=['task','cards','run_id','valid_s','bins'])
   for task,g in data.groupby('task'):
    diff=g.mae_W_x-g.mae_W_y
    out.append(dict(task=task,family=a,scale_s=d,scope=scope,total=sum(r.task==task),common=len(g),mix=mix(g.cards),bins=g.bins.sum(),median_ref_W=g.mae_W_x.median(),stage_ref_W=g.mae_W_y.median(),median_peak_W=g.worst_abs_W_x.max(),stage_peak_W=g.worst_abs_W_y.max(),median_pct=g.delta_pct_x.median(),stage_pct=g.delta_pct_y.median(),gain_q25=diff.quantile(.25),gain_median=diff.median(),gain_q75=diff.quantile(.75),better=(diff>1e-5).sum(),tie=(abs(diff)<=1e-5).sum(),worse=(diff< -1e-5).sum()))
 save(pd.DataFrame(out),p/'paired.csv')
 # Minute means keep per-minute energy. Test absolute agreement against the direct coarser bin.
 mins=pd.read_csv(R/'Training/step3/results/observed.csv').query("protocol=='A' and origin_s==0")
 checks=[]
 for k,g in mins.groupby('run_id'):
  s=g[g.scale_s==60].copy();b=g[g.scale_s==900].copy()
  s['J']=s.actual_W.fillna(0)*s.valid_s
  pairs=s.groupby(s.start_s//900).agg({'J':'sum','valid_s':'sum'}).reset_index(drop=True)
  assert len(pairs)==len(b)
  v=pairs.valid_s.to_numpy();z=b.actual_W.to_numpy()
  err=np.divide(pairs.J.to_numpy(),v,out=np.zeros_like(v),where=v>1e-7)-z
  checks.append([k,len(s),len(b),sum(v),np.nanmax(abs(err)),np.nansum(err*v)/3600000])
  assert checks[-1][4]<.0001
 save(pd.DataFrame(checks,columns='run_id minute_bins quarter_bins valid_s max_W residual_kWh'.split()),p/'minute_equivalent.csv')
 # Show only matched intervention supports. The episode alternative is different in scope and is not a ranked predictor.
 import matplotlib as mpl
 mpl.use('Agg')
 import matplotlib.pyplot as plt
 from matplotlib.font_manager import FontProperties
 font=FontProperties(fname=os.getenv('REV_FONT','C:/Windows/Fonts/msyh.ttc')).get_name()
 mpl.rcParams.update({'font.family':font,'axes.unicode_minus':False,'text.color':'#152F44','axes.edgecolor':'#CCD8DD','ytick.color':'#2A4154','xtick.color':'#2A4154'})
 fig,axs=plt.subplots(1,2,figsize=(14,6.9));fig.subplots_adjust(left=.17,right=.98,top=.78,bottom=.19,wspace=.17)
 fig.text(.036,.924,'删除低谷与保留段内均值，代价相差多少？',fontsize=22,weight='bold')
 fig.text(.036,.854,'S01 扩散训练  ·  每节点四卡  ·  点为单次作业的最差箱，竖线为作业中位数。纵向轻微错位用于分开重叠点。',fontsize=12)
 kinds=[('isolated','孤立短谷填平'),('cluster','邻近短谷填平'),('main_long','主规则长谷填平'),('short60','短谷密集段取均值'),('long60','长谷密集段取均值')]
 for ax,(d,scope) in zip(axs,[(900,'common'),(60,'native')]):
  ax.set_xscale('symlog',linthresh=1);ax.set_xlim(-.03,2800);ax.set_xticks([0,1,10,100,1000],['0','1','10','100','1,000'])
  ax.set_ylim(-.6,4.6);ax.grid(axis='x',color='#DDE6EC');ax.set_axisbelow(True)
  names=[]
  for j,(f,n) in enumerate(kinds):
   z=select(f,'own_mean' if f.endswith('60') else 'median',scope,d);z=z[z.task=='SD']
   names.append(n+'  '+str(len(z))+'/25')
   color='#B95030' if j<3 else '#076F76';v=z.worst_abs_W.values
   ax.scatter(v,4-j+.18*np.sin(np.arange(len(z))*2.4),s=44,c=color,alpha=.76,lw=.4,ec='white')
   ax.vlines(np.median(v),4-j-.27,4-j+.27,color='#142E41',lw=2.4)
  ax.set_yticks(range(4,-1,-1),names if d==900 else ['']*5)
  ax.set_title('合格刻钟' if d==900 else '所有合格整分钟',loc='left',fontsize=15,pad=12)
  ax.set_xlabel('最大绝对偏差（W，1 W 以上对数轴）',labelpad=8)
  for e in ['top','right','left']:ax.spines[e].set_visible(False)
 fig.text(.036,.043,'按能设置对照且具有合格箱的作业统计。低谷填平只改可用谷；阶段均值替换整段，保留覆盖电量。两组是不同操作，不能当作算法排名。',fontsize=11)
 fig.savefig(O/'figures/omission.png',dpi=150);plt.close(fig)
 # Evidence of the worst minute inside a short-valley episode
 z=select('short60','own_mean','native',60);v=z.loc[z.worst_abs_W.idxmax()]
 key=v.run_id;x=load(O,key,R);u=v.worst_start_s
 runs=[i for i in rows(T/'episodes.csv') if i['run_id']==key and i['rule']=='short60' and float(i['start_s'])<u+60 and float(i['end_s'])>u]
 fig,ax=plt.subplots(figsize=(12,4.7));fig.subplots_adjust(top=.78,left=.095,right=.98,bottom=.19)
 fig.text(.045,.897,'局部反例    '+key+'    /    短谷密集段内替换为同段均值',fontsize=18,weight='bold')
 cut=(x.mid>=u-90)&(x.mid<u+150);t=x.mid[cut];z=x.p[cut];valid=x.ok[cut];line=z.copy()
 for i in runs:
  m=(t>=float(i['start_s']))&(t<float(i['end_s']));line[m]=float(i['stage_W'])
 ax.plot(t,np.where(valid,z,np.nan),lw=1.35,c='#136585',label='有效实测')
 ax.plot(t,np.where(valid,line,np.nan),lw=2,ls='--',c='#B95030',label='段均值对照')
 ax.axvspan(u,u+60,color='#DAA44C',alpha=.18,label='最差分钟，偏差 %.1f W'%v.worst_abs_W)
 ax.set(xlabel='相对共同起点（秒）',ylabel='W / 每节点四卡',ylim=(0,2980),xlim=(u-90,u+150))
 ax.legend(loc='lower left',bbox_to_anchor=(0,.98),ncol=3,frameon=False);ax.grid(axis='y',alpha=.2)
 fig.savefig(O/'figures/omission_case.png',dpi=150);plt.close(fig)
if __name__=='__main__':main(*cli())
