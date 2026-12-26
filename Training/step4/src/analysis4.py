"""Visual index, evidence coverage by resolution, cross-case displays and mechanism tests."""
from common4 import *
R,O,D=cli()
import raw
U=O/'results';F=O/'figures';J=jobs(D)
def review():
 orig=read(D/'revision/results/observations.csv')
 gt={r['run_id']:r for r in read(D/'results/detection.csv') if r['rule']=='main'}
 z=pd.read_csv(U/'shape/intervals.csv').query("method=='PC'")
 g={k:a for k,a in z.groupby('run_id')}
 summary=[];dec={};slices=[]
 for k,r in J.items():
  w=g[k];c=int(r['active_cards']);x=raw.load(O,k,R)
  chain=w.loc[w.stage=='chain','valid_s'].sum();low=w.loc[w.stage=='long_low','valid_s'].sum()
  sh=gt[k]['shape'];limit='导出间隔内未知' if not x.s else '局部链不保证贯穿'
  if chain>0:label='阶段内高低交替' if chain<.8*x.sec else '持续交替'
  elif low>0:label='长低平台'
  elif sh=='近稳':label='相对稳定'
  elif sh=='阶段变化':label='前后变化'
  else:label='不规则或证据不足'
  if k.startswith('N') and r['task']=='LoRA' and chain==0 and low==0:label='首低与主体平台'
  dec[k]=(label,'主规则'+sh+'，链内%.1f秒，独立长台%.1f秒。%s'%(chain,low,limit))
  a=dict(run_id=k,source=r['source'],business=r['task'],gpu=r['hardware'],cards=c,record_class=label,main_shape=sh,span_s=x.end,valid_s=x.sec,chain_s=chain,long_low_s=low,chain_ratio=chain/x.sec,long_low_ratio=low/x.sec)
  summary.append(a)
  for step in [0,1,60,900,3600]:
   if step==0:s=x.sec
   elif step==1 and not x.s:s=0.
   else:
    unit=min(step,60);p=step//unit;t=np.arange(int(x.end//step)*p+1)*unit
    v=np.diff(x.integ(t)[0]).reshape(-1,p);s=v[(v>=.95*unit-1e-7).all(1)].sum()
   slices.append(dict(**a,scale_s=step,eligible_s=s,visible=int(s>0)))
 assert len(orig)==686 and len(dec)==168
 obs=[]
 for i,b in enumerate(orig):
  k=b['run_id'];tag,why=dec[k]
  obs.append(dict(source=b['source'],run_id=k,view_id='%s-%03d'%(b['figure_id'],i+1),figure='../step3/revision/'+b['evidence'],scope=b['level'],start_s=b['start_s'],end_s=b['end_s'],resolution_s=b['actual_dt_s'],initial_shape=b['visible_pattern'],alternative=b['alternative'],scale_s='native | 60 | 900' if b['level']=='full' else 'native',revised_shape=tag,confidence='历史目视加全程量化，非活动判真',reasons=why,use_limit=b['interpretation_limit'],rule=b['selection_rule']))
 write(U/'observations.csv',obs)
 write(U/'morphology.csv',summary);write(U/'visible.csv',slices)
 d=pd.DataFrame(slices);kk=['source','business','gpu','cards','scale_s'];cov=[]
 for ix,t in d.groupby(kk):
  for label,a in t.groupby('record_class'):
   cc=t.eligible_s.sum()
   cov.append(dict(zip(kk,ix))|dict(record_class=label,n_total=len(t),n_scope=t.visible.sum(),n_class=len(a),n_visible_class=a.visible.sum(),seconds_class=a.eligible_s.sum(),seconds_scope=cc,share_of_eligible=a.eligible_s.sum()/cc if cc else None,typical=a.loc[a.eligible_s.idxmax(),'run_id'] if a.visible.sum() else '',contrast='|'.join(t.loc[(t.record_class!=label)&(t.visible==1),'run_id'][:2])))
 write(U/'shape_coverage.csv',cov)
def transfer():
 a=pd.read_csv(U/'transfer/truth.csv')
 q=a.groupby(['source','business','gpu','cards','status']).size().reset_index(name='n')
 write(U/'transfer/confusion.csv',q)
 a=a[a.conditional==1]
 write(U/'transfer/visible_chain_error.csv',summarize(a,['source','business','predict_chain'],[k for k in a if k.startswith('ae_')]))
 ranks=[];over=[];post=pd.read_csv(U/'shape/overlay.csv');F0=pd.read_csv(U/'fit/registry.csv',low_memory=False)
 for root in ['transfer','prior_transfer']:
  df=pd.read_csv(U/root/'scores.csv')
  for (task,scale),g in df.groupby(['business','scale_s']):
   for method,h in g.groupby('method'):
    a=dict(branch=root,source=h.source.iloc[0],task=task,scale_s=scale,method=method,n=len(h))
    for c in ['offset0_mae_W','offset0_worst_W','all_abs_group_kWh','abs_group_kWh','ldc_W','ae_peak','ae_floor','ae_ramp','ae_residence','ae_duty']:
     a[c]=h[c].mean();a[c+'_median']=h[c].median()
    a['worst_MAE_id']=h.loc[h.offset0_mae_W.idxmax(),'run_id'];a['worst_MAE_W']=h.offset0_mae_W.max()
    ranks.append(a)
  minute=pd.read_csv(U/root/'minutes.csv')
  if root=='prior_transfer':
   # Add remaining prior records, using the saved four-card plateaux and support.
   seal=read(U/root/'sealed.csv');tm=group(read(U/root/'templates.csv'),'representative')
   for k in [x['run_id'] for x in seal if x['run_id'] not in set(minute.run_id)]:
    s=next(a for a in seal if a['run_id']==k);x=raw.load(O,k,R)
    t=post[post.run_id==k][['run_id','start_s','end_s','valid_s','eligible','actual_W']].copy()
    t['business']=J[k]['task'];t['cards']=x.n*4;t['gpu']=J[k]['hardware'];t['source']='S01'
    e=np.r_[t.start_s.values,t.end_s.iloc[-1]];v=x.integ(e)[0]
    r=F0.loc[F0.registry_id=='prior-'+k+'-B1-F'].iloc[0]
    t['constant']=r.full_W;delta=np.diff(x.integ(np.minimum(e,r.d_s))[0]) if r.d_s>0 else np.zeros(len(t))
    t['entry']=r.body_W-3600*r.e_Wh/max(r.d_s,1e-9)*delta/t.valid_s
    for m in ['blocks','matched','phase0','phase1','phase2','phase3']:
     z=np.array([(float(a['end_s']),float(a['power_W'])) for a in tm[s['representative']] if a['method']==m])
     u=x.integ(np.r_[0,z[:,0]])[0];i=np.searchsorted(z[:,0],e)
     t[m]=np.diff(np.r_[0,(np.diff(u)*z[:,1]).cumsum()][i]+(v-u[i])*z[i,1])/t.valid_s
    minute=pd.concat([minute,t],ignore_index=True)
  joined=minute.merge(post[['run_id','start_s','post_W']],on=['run_id','start_s'],validate='one_to_one')
  assert len(joined)==len(minute)
  joined['branch']=root
  over.append(joined)
 write(U/'transfer/summary_by_task.csv',ranks)
 allm=pd.concat(over,ignore_index=True)
 write(U/'case_minutes.csv',allm)
 # Exercise a uniform one-hour and one-day allocation in addition to observed lengths.
 q=[]
 for k in ['N10742833','N10742834','N10742981','N10742982']:
  x=raw.load(O,k,R)
  for tier in ['B0','B1']:
   r=F0.loc[F0.registry_id==f'same-{k}-{tier}-F'].iloc[0]
   q.append(dict(run_id=k,task=J[k]['task'],cards=16,tier=tier,valid_min=x.sec/60,actual_W_card=x.mu/4,actual_group_kWh=x.J[-1]*4/3.6e6,observed_mean_1h_kWh=x.mu*4/1000,historical_W_card=r.full_W/4,plan_1h_kWh=r.full_W*4/1000,plan_24h_kWh=r.full_W*4*24/1000,donors=r.donor_ids))
 write(U/'card16.csv',q)
 return allm
def plots(a):
 plt=graphics();col=['#135a87','#de7b33','#0c9273','#833569','#a2abb3']
 gallery=[('card16',['N10742833','N10742834','N10742981','N10742982'],'相同编组，平台与有效时长分别变化'),('card32',['N10742992','N10742993','N10742994','N10742995','N10742996'],'32 卡扩散，同档留一和固定局部的局限'),('low',['N10742937','N10742988','N10743003'],'内部低台与短链，保留缺口和记录边界'),('exports',['X04_083','X04_014','X04_019','X04_068','X04_116'],'四卡导出，同一保存标签下仍有多种波形')]
 prior=sorted(set(a[a.branch=='prior_transfer'].run_id),key=lambda k:(J[k]['task'],int(J[k]['active_cards']),k))
 for i in range(0,len(prior),5):gallery.append(('prior'+str(i//5+1),prior[i:i+5],'先结束可用上限，保留共用历史的逐次差异'))
 for title,ids,caption in gallery:
  root='prior_transfer' if title.startswith('prior') else 'transfer';prior_mode=root!='transfer'
  rep={w['run_id']:w for w in read(U/root/'sealed.csv')}
  fig,ax=plt.subplots(len(ids),1,figsize=(12,1.85*len(ids)+1.4),squeeze=False)
  for i,k in enumerate(ids):
   b=a[(a.run_id==k)&(a.branch==root)];c=ax[i,0];x=(b.start_s+b.end_s)/120
   if title=='low' and i<2:
    centre=[11730,4770][i]/60;c.set_xlim(centre-6,centre+6)
   else:c.set_xlim(0,b.end_s.max()/60)
   for j,(key,text) in enumerate([('actual_W','实测有效均值'),('post_W','事后分段加周期'),('entry','B1 主体加启动'),('blocks','B1 历史分段')]):
    y=b[key].where(b.eligible)
    c.step(x,y,where='mid',color=col[j],lw=[1.8,1.25,1.35,1.35][j],linestyle=['-','--','-.',':'][j],label=text)
   for row in b[~b.eligible].itertuples():c.axvspan(row.start_s/60,row.end_s/60,color='#939ca9',alpha=.22)
   c.set_ylabel('四卡 W');c.set_title(f"{k}   ·   {J[k]['task']}   {J[k]['active_cards']} 卡      段参照 {rep[k]['representative']}",fontsize=10,pad=4)
  fig.suptitle(caption,x=.085,y=.992,ha='left',weight='bold',fontsize=15)
  ax[-1,0].set_xlabel('观测相对时间（分钟）   |   灰带为不足分钟或覆盖不足 95%    ·    '+('X04 导出四卡' if title=='exports' else 'S01 参与节点平均四卡')+'    ·    '+('前推上限' if prior_mode else '整作业留一'))
  fig.legend(*ax[0,0].get_legend_handles_labels(),loc='upper left',bbox_to_anchor=(.078,1-.39/fig.get_figheight()),ncol=4,frameon=False)
  fig.subplots_adjust(top=1-1.04/fig.get_figheight(),bottom=.65/fig.get_figheight(),left=.09,right=.97,hspace=.67)
  fig.savefig(F/('cases_'+title+'.png'));plt.close(fig)
 d=pd.read_csv(U/'transfer/duration.csv');fig,ax=plt.subplots(2,2,figsize=(11.3,6.4))
 for c,k in zip(ax.flat,['N10742833','N10742981','N10742982','X04_083']):
  w=d[d.run_id==k]
  for j,s in enumerate(['constant','entry','blocks','phase0']):
   b=w[w.method==s]
   if not j:c.plot(b.exceedance*100,b.actual_W,color=col[0],lw=2.3,label='实测分钟')
   c.plot(b.exceedance*100,b.pred_W,color=[col[4],col[2],col[3],col[1]][j],lw=1.4,linestyle=['--','-.','-','--'][j],label=['全程常值','启动修正','五分钟历史段','段内周期 · 相位零'][j])
  c.set_title(k);c.set_xlim(0,100);c.set_xlabel('达到或超过的有效时间占比（%）');c.set_ylabel('四卡 W')
 fig.suptitle('同档留一   |   分钟负荷持续曲线不要求命中相位',x=.08,ha='left',weight='bold',fontsize=15)
 fig.legend(*ax[0,0].get_legend_handles_labels(),loc='upper center',bbox_to_anchor=(.49,.93),frameon=False,ncol=5)
 fig.subplots_adjust(left=.09,right=.98,wspace=.24,hspace=.53,top=.8,bottom=.11);fig.savefig(F/'duration.png');plt.close(fig)
 fig,ax=plt.subplots(1,3,figsize=(13.6,4.5));t=pd.read_csv(U/'mechanism/parameters.csv');n=pd.read_csv(U/'mechanism/sensitivity.csv')
 for j,cards in enumerate([4,8,16,32,64]):
  q=t[t.cards==cards];ax[0].scatter(q.L_s,q.T_s,label=f'{cards} 卡',color=col[j],s=38,alpha=.9)
  ax[1].scatter(np.full(len(q),j)+np.linspace(-.1,.1,len(q)),q.H_s,color=col[j],s=32)
 ax[0].plot([1,10],[12.6,21.6],ls='--',color='#505d6a',lw=.9);ax[0].set(xlabel='平均谷宽 L（秒）',ylabel='平均周期 T（秒）');ax[0].set_title('谷宽与周期同向变化')
 ax[0].legend(frameon=False,fontsize=8);ax[1].set_xticks(range(5),[4,8,16,32,64]);ax[1].set(xlabel='活动卡数',ylabel='平均谷间时长 H（秒）')
 ax[1].set_title('逐作业均值，纵轴放大')
 for j,r in enumerate(['short60','short120','short_clean']):
  h=n[n.rule==r];ax[2].plot(range(5),h.median_card_product,marker='o',color=col[j],label=['断组 60 秒','断组 120 秒','60 秒去截断'][j])
 ax[2].legend(frameon=False,loc='lower left',fontsize=8)
 ax[2].set_xticks(range(5),[4,8,16,32,64]);ax[2].set(xlabel='活动卡数',ylabel='段内谷数中位数 × 卡数');ax[2].set_title('64 卡对断组与截断敏感')
 fig.suptitle('扩散训练   |   25 次作业的局部节律和短谷段缩放',x=.06,ha='left',fontsize=15,weight='bold');fig.subplots_adjust(left=.065,wspace=.36,right=.985,top=.78,bottom=.17)
 fig.savefig(F/'mechanism.png');plt.close(fig)
if __name__=='__main__':
 review();a=transfer();plots(a);print('observations 686, curves',len(a),'minutes')
