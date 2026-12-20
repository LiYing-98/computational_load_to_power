"""Method probe on published vector curves, Node/step3 N04. Never raw measurements."""
from trace5_series import *
import fitz
PLAN={
189:[('TauTransformer CPU',20000,200),('TauTransformer baseline single GPU',2000,200)],
190:[('TauTransformer one GPU/instance',2000,500),('TauTransformer two GPUs/instance',2000,500)],
191:[('TauTransformer four GPUs/instance',1000,250),('TauTransformer eight GPUs/instance',500,250)],
192:[('MSSM CPU',1000,200),('MSSM baseline single GPU',100,100)],
193:[('MSSM time slicing',500,200),('MSSM MIG',100,200)],
194:[('MSSM MPS',200,200)],
195:[('Generator CPU',2500,200),('Generator GPU',500,500)]}
def q85(t,y):
 # Exact time distribution under piecewise linear interpolation, no resampling.
 lo=np.minimum(y[:-1],y[1:]);hi=np.maximum(y[:-1],y[1:])
 d=hi-lo;ds=np.diff(t)
 a=min(lo);b=max(hi)
 for _ in range(53):
  c=(a+b)/2
  p=np.where(d==0,c>=lo,np.clip((c-lo)/np.where(d==0,1,d),0,1))
  if np.sum(ds*p)<.85*np.sum(ds):a=c
  else:b=c
 return float(b)

def fit(ticks,step,axis):
 labels=[(v['rect'].x0 if axis=='x'else v['rect'].y0)for v in ticks]
 actual=np.arange(len(labels))*step
 coeff=np.polyfit(labels,actual,1)
 err=max(abs(np.polyval(coeff,labels)-actual))
 assert err<max(.1,step*1e-4),(err,labels)
 return coeff,err

def curve(d,xp,yp):
 data=d['items']
 assert all(s[0]=='l'for s in data)and all(s[2]==z[1]for s,z in zip(data,data[1:]))
 arr=np.array([tuple(data[0][1])]+[tuple(s[2])for s in data])
 return np.polyval(xp,arr[:,0]),np.polyval(yp,arr[:,1])

def extract():
 f=R.parent/'step3/evidence/raw/N04'
 if not f.exists(): f=T/'KIT.pdf'
 assert sha(f)=='900e2c518c086021fec6851b35619408554c1c74a20911ac028f9e83ebda7645'
 rows=[];ss=[]
 with fitz.open(f,filetype='pdf')as doc:
  for pg,plan in PLAN.items():
   p=doc[pg-1];dr=p.get_drawings()
   starts=[i for i,v in enumerate(dr)if v['type']=='f'and i+1<len(dr)and dr[i+1]['type']=='fs']
   assert len(plan)==len(starts)
   text=p.get_text().split('Figure ')[0].splitlines()
   for j,(idx,(label,sx,sy)) in enumerate(zip(starts,plan)):
    panel='A.'+str(pg-180)+('ab'[j]if len(starts)>1 else'')
    group=dr[idx:starts[j+1]if j+1<len(starts)else len(dr)]
    ticks=[v for v in group if v['type']=='fs']
    xx=[v for v in ticks if v['rect'].height>1];yy=[v for v in ticks if v['rect'].width>1]
    xp,erx=fit(xx,sx,'x');yp,ery=fit(yy,sy,'y')
    # Numeric labels and vector tick positions checked independently of line values.
    for ax,step in [(xx,sx),(yy,sy)]:assert all(str(k*step)in text for k in range(len(ax)))
    traces=[d for d in group if len(d['items'])>10 and d['type']=='s']
    assert round(traces[0]['color'][0],3)==.811
    lines={round(v['color'][0],3):np.polyval(yp,v['rect'].y0)for v in group if v['color']and v['rect'].width>280 and v['rect'].height==0 and len(v['items'])==1 and v['dashes']!='[] 0'}
    n,gn=lines[.811],lines[.337]
    r=dict(source='Node/step3 N04',pdf_sha256=sha(f),page=pg,figure=panel,workload=label,
         x_scale_s_per_pt=xp[0],y_scale_W_per_pt=yp[0],x_intercept_s=xp[1],y_intercept_W=yp[1],x_tick_fit_max_s=erx,y_tick_fit_max_W=ery,
         idle_line_N_W=n,idle_line_G_W=gn,idle_line_gap_W=n-gn,grade='X_chart_only',eligible_B=False)
    if pg<=193 and .528 in lines and .130 in lines:
     r['active_line_gap_W']=lines[.528]-lines[.130]
    if len(traces)!=2:r['issue']='未画运行 GPU 轨迹，不用空闲线替代'
    else:
     assert round(traces[1]['color'][0],3)==.337
     tn,N=curve(traces[0],xp,yp);tg,G=curve(traces[1],xp,yp)
     r.update(N_segments=len(tn)-1,G_segments=len(tg)-1,foldbacks_N=int(sum(np.diff(tn)<=0)),foldbacks_G=int(sum(np.diff(tg)<=0)))
     if r['foldbacks_N']or r['foldbacks_G']:r['issue']='曲线时间坐标回折，拒绝排序或拼接'
     else:
      for shift in (-60,0,60):
       a=max(tn[0]+shift,tg[0]);b=min(tn[-1]+shift,tg[-1])
       assert b>a
       merged=np.unique(np.r_[a,b,tn+shift,tg]);t=merged[(merged>=a)&(merged<=b)]
       u=np.interp(t,tn+shift,N);v=np.interp(t,tg,G)
       qn,qg,qdiff=[q85(t,y)for y in (u,v,u-v)]
       avg=lambda x: np.average(.5*(x[1:]+x[:-1]),weights=np.diff(t))
       err=avg(u)-avg(v)-avg(u-v)
       assert abs(err)<1e-8
       rec=dict(figure=panel,shift_N_s=shift,common_duration_s=b-a,chart_Q85_N_W=qn,chart_Q85_G_W=qg,
         chart_Q85_gap_W=qn-qg,chart_Q85_of_residual_W=qdiff,chart_gap_minus_resid_Q85_W=qn-qg-qdiff,
         chart_mean_resid_W=avg(u-v),mean_closure_W=err,min_chart_resid_W=min(u-v))
       ss.append(rec)
       if shift==0:r.update(rec)
    rows.append(r)
 assert len(rows)==13 and len(ss)==33
 wr('kit_vectors',rows);wr('kit_shifts',ss)
 return rows,ss
if __name__=='__main__':extract()
