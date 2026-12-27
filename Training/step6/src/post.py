"""Exploratory diagnostics added after first look. No model/selection on power."""
from figures import *
def run():
 q=pd.read_parquet(C/'base900.parquet');v=pd.read_csv(P/'variation.csv');d=q.merge(v[['row_id','job','host','block','author_final','negative_s','state']],on='row_id')
 f=d[d.covered].copy()
 for tag in ['early','late']:
  w=pd.read_parquet(C/(tag+'900.parquet'))
  f=f.merge(w[['row_id','i','valid_s','B_W']].rename(columns={'B_W':tag+'_W','valid_s':tag+'_s'}),on=['row_id','i'])
 neg=f[f.B_W<0]
 put(neg,P/'negative.csv')
 p=pd.read_csv(P/'plateau.csv');cfg=pd.read_csv(B/'.runtime/sources/BT1_config',skipinitialspace=True)
 v=v.merge(cfg[['HOSTNAMES','TMP_DISK']],left_on='host',right_on='HOSTNAMES',validate='m:1').merge(p[['row_id','over1h']],on='row_id')
 assert len(v)==15832
 w=v.groupby('job').negative_s.sum()
 s=[]
 for group,t in [('all',v),('owner',v[v.author_final==1]),('no_negative',v[v.negative_s==0]),('remove_suspect_parent',v[~v.job.isin(w[w>0].index)]),('also_no_flat',v[~v.job.isin(w[w>0].index)&~v.over1h]),*[(str(k),a) for k,a in v.groupby('TMP_DISK')]]:
  y=f[f.row_id.isin(t.row_id)]
  s.append(dict(subset=group,n=len(t),codes=t.host.nunique(),parents=t.job.nunique(),negative_runs=(t.B_W<0).sum(),plateau1h=t.over1h.sum(),p05=t.B_W.quantile(.05),median=t.B_W.median(),p95=t.B_W.quantile(.95),windows=len(y),negative_q=(y.B_W<0).sum(),q_range_n=t.range_q_W.count(),q_range_median=t.range_q_W.median(),q_range_p95=t.range_q_W.quantile(.95)))
 put(pd.DataFrame(s),P/'exclusions.csv')
 print(pd.DataFrame(s).round(2).to_string(index=False))
 print('negatives persist',len(neg[(neg.early_W<0)&(neg.late_W<0)&(neg.early_s==900)&(neg.late_s==900)&(neg.valid_s==900)]))
 # Potential cohorts only. No labels or fitted folds.
 keys=pd.read_csv(O/'audit/exposure_keys.csv')
 groups=keys.groupby('block').agg(start=('start_utc','min'),end=('end_utc','max'),n=('row_id','size'),jobs=('job','nunique'),assets=('host',lambda h:set(h)))
 records=[]
 for k,t in groups.iterrows():
  obs=f[f.block==k]
  ok=groups[groups.end<t.start];external=[l for l,a in ok.assets.items() if not (a&t.assets)]
  records.append(dict(block=k,t0=t.start,t1=t.end,all_gpu_runs=t.n,all_jobs=t.jobs,all_codes=len(t.assets),probe_q=len(obs),ends_before=len(ok),no_shared_codes=len(external),readable=0,eligible=0,cause='unverified clocks and measurement boundary; no proven prior readable training labels'))
 put(pd.DataFrame(records),'audit/blocks.csv')
 print(pd.DataFrame(records).query('probe_q>0').agg({'ends_before':['min','max'],'no_shared_codes':['min','max']}))
 ix.extend(rows(U/'index.csv')[:8])
 fig,ax=plt.subplots(1,2,figsize=(12,5.5),gridspec_kw={'width_ratios':[1.35,1]})
 fig.subplots_adjust(top=.77,bottom=.20,left=.09,right=.96,wspace=.30)
 z=neg.nsmallest(1,'B_W').iloc[0]
 sample=d[d.row_id==z.row_id]
 for col,color,label in [('N_W',blue,'iLO'),('G_W',teal,'双卡合计'),('B_W',red,'B*')]:
  for i,a in enumerate(sample.itertuples()):
   ax[0].hlines(getattr(a,col),a.i*15,a.i*15+a.duration_s/60,color=color,lw=3,label=label if not i else None)
 ax[0].legend(loc='lower left',bbox_to_anchor=(0,1),ncol=3,frameon=False);ax[0].set_ylabel('假设保持下的平均功率（W）')
 ax[0].axhline(0,c=ink,linewidth=.7);ax[0].set_xlabel('运行分钟（末段按实际长度）')
 dist=neg.groupby('host').size().sort_values()
 ax[1].barh(dist.index,dist,color=red,height=.5)
 for i,n in enumerate(dist):ax[1].text(n+.25,i,str(n),va='center')
 ax[1].set_xlim(0,dist.max()+2);ax[1].set_xlabel('出现负差的完整刻钟数');ax[1].set_title('按机架代号归类',loc='left')
 savefig(fig,'F09','负差排查   |   刻钟内两卡合计超过整机读数',f'事后反例，左侧为第 {z.row_id} 行完整运行。右侧含全部负差刻钟。没有将负差改写为零。','B*','results/diagnostic/negative.csv | results/diagnostic/q900.csv',f'row_id={z.row_id} and all negative full','900','W, count','事后最低完整窗','异步与边界未分离')
 a=pd.read_csv(O/'results/means/check.csv');a=a[(a.model=='mean')&(a.host=='both')&(a.group!='ALL')]
 fig,ax=plt.subplots(figsize=(10,4.6));fig.subplots_adjust(top=.78,bottom=.24,left=.19,right=.96)
 for j,(mode,color,label) in enumerate([('same_host',teal,'同机借值'),('other_host',red,'跨机借值')]):
  t=a[a.regime==mode].MAE_W.to_numpy()
  for i,v in enumerate(t):
   y=1-i+.17-.34*j
   ax.barh(y,v,color=color,height=.27,label=label if i==0 else None)
   ax.text(v+12,y,f'{v:,.2f}',va='center')
 ax.set_yticks([1,0],['大模型低秩微调','视觉语言训练']);ax.set_xlabel('留一均值绝对误差（W/台）');ax.set_xlim(0,1190)
 ax.legend(loc='lower right',bbox_to_anchor=(1,1),ncol=2,frameon=False)
 savefig(fig,'F10','跨机借值的代价随业务而变','Latif 两机同时留出同一模型，按同类其他模型等权。仅比较文献均值，不能推断刻钟精度。','B_mean_gap','results/means/check.csv','mean,both,LLM/VLM','mean','W','全部同类均值对照','事后对照')
 table('figures/index.csv',ix)
if __name__=='__main__':run()
