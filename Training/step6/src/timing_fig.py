from figures import *
df=pd.read_csv(P/'alternative.csv').sort_values(['row_id','i'])
m=pd.read_csv(O/'audit/events_summary.csv').query("edge=='end' and width_s==900 and scope=='isolated'")
stats=[]
for s in ['B_W','B_W_Z']:
 a=df.groupby('row_id')[s];dif=a.diff()[df.groupby('row_id').i.diff()==1].abs()
 span=(a.max()-a.min())[a.size()>=2]
 w=df.assign(hour=df.i//4).groupby(['row_id','hour'])[s].agg(['size','mean']).query('size==4')
 h=w.groupby(level=0)['mean'];hs=(h.max()-h.min())[h.size()>=2]
 stats.append(dict(scenario=s,runs=len(span),span_p50=span.median(),span_p95=span.quantile(.95),span_above_50=(span>50).sum(),adjacent=len(dif),step_mean=dif.mean(),step_p95=dif.quantile(.95),hours=len(w),multi_hours=len(hs),hour_span_p50=hs.median(),hour_span_p95=hs.quantile(.95),max_hour_span=hs.max()))
table(P/'clock_dynamics.csv',stats)
print(stats)
fig,ax=plt.subplots(1,2,figsize=(12,5.7));fig.subplots_adjust(left=.09,right=.97,bottom=.23,top=.74,wspace=.33)
for i,k in enumerate(['Denver_local','as_Z']):
 v=[m[(m.mapping==k)&(m.metric==a)].delta_median.item() for a in ['N','G']]
 c=[teal,blue][i];x=np.arange(2)+(i-.5)*.34
 ax[0].bar(x,v,color=c,width=.31,label=['按丹佛当地钟','按原 Z'][i])
 for key,y in zip(x,v):ax[0].text(key,y+3,'%+.2f'%y,color=c,ha='center')
ax[0].axhline(0,c=ink,lw=.8);ax[0].set_ylim(-7,89);ax[0].set_xticks([0,1],['整机 iLO','实装双卡']);ax[0].set_ylabel('结束前减结束后 · 中位数（W）');ax[0].legend(frameon=False,ncol=2,loc='lower left',bbox_to_anchor=(0,1))
v=np.sort(df.change_W.abs());xx=100*(np.arange(len(v))+1)/len(v)
ax[1].plot(xx,v,color=red,lw=2)
for p in [.50,.95,1.]:
 y=np.quantile(v,p);ax[1].scatter(100*p,y,color=red,s=30)
 ax[1].annotate(f'{p:.0%}   {y:.2f} W',(100*p,y),xytext=(-8,13 if p<1 else -1),textcoords='offset points',ha='right',fontsize=10)
ax[1].set_xlabel('配对刻钟累计比例（%）');ax[1].set_ylabel('两种时钟下 B* 的绝对差（W）')
ax[1].set_title('45 个机号    34,599 个双方全满刻钟',loc='left')
fig.text(.04,.86,'左图逐通道检查结束前后各 15 分钟，5 次事件涉及 3 个机号。右图固定整机按当地钟，只改变双卡时标。',fontsize=11)
savefig(fig,'F11','同源读数未必同步   |   标时解释改变刻钟差额','事后诊断。仅比较两种解释都有完整支持的时间，未跨父作业拼接。差值不能用作误差界或择优校时。','B*','audit/events_summary.csv | results/diagnostic/alternative.csv','end isolated 900 | both100','900','W','独立事件与双假设内段','事后探索，非实测标签')
table('figures/index.csv',rows(U/'index.csv')[:10]+ix)
