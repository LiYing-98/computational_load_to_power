"""不导入主分析模块。对齐独立表键，逐次形态、周期积分、计数和统计。"""
import csv,math,numpy as np,pandas as pd
from pathlib import Path
import argparse
p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--repo',type=Path,required=True)
a=p.parse_args();O=a.out.resolve();D=O/'results'
def read(k):return pd.read_csv(D/(k+'.csv'),low_memory=False)
def write(k,t):pd.DataFrame(t).to_csv(O/'audit'/(k+'.csv'),encoding='utf-8-sig',index=False,float_format='%.13g',lineterminator='\n')
out=[]
def chk(task,source,key,metric,unit,ref,got,tol,path,kind='分表解析独立复算'):
 err=got-ref
 out.append(dict(task=task,source=source,key=key,metric=metric,domain='node4_mean' if source=='S01' else 'export4' if source=='X04' else '分域计数',unit=unit,weight='逐键最大绝对偏差或逐量',method=kind,reference=ref,computed=got,delta=err,tolerance=tol,basis='离散精确，时间和功率按导出12位有效数字传播容差，电量同窗' if tol else '整数精确',verdict='PASS' if abs(err)<=tol else 'FAIL',evidence='results/'+path+'.csv'))
runs=read('runs');obs=read('observed');pars=read('parameters');scores=read('scores')
mask=read('support');hm=read('heldout_mask');cuts=read('cutoffs').set_index('run_id')
dips=read('dips');states=read('states');det=read('detection').query("rule=='main'").set_index('run_id')
for r in runs.itertuples():
 key=r.run_id;s=r.source
 def test(n,u,x,y,t=1e-5,k='support'):chk('P03',s,key,n,u,x,y,t,k)
 data=mask[mask.run_id==key];lo=data.start_s.values;hi=data.end_s.values
 test('分块有效秒','s',r.valid_s,sum(hi-lo))
 d=dips[dips.run_id==key];v=d.end_s.values-d.start_s.values
 test('低谷时长','s',det.at[key,'duration_s'],sum(v),1e-5,'dips')
 # Reconstruct non-dip residual by interval intersection rather than original run grouping.
 total=0
 for b in d.itertuples():total+=np.maximum(0,np.minimum(hi,b.end_s)-np.maximum(lo,b.start_s)).sum()
 test('掩码内低谷','s',sum(v),total,1e-5,'dips')
 t=states[states.run_id==key]
 for mode,names in [('三态',['low','trans','high']),('过渡归高',['low','not_low']),('过渡归低',['high','not_high'])]:
  e=sum(t[n+'_s']*t[n+'_W'].fillna(0) for n in names)
  test(mode+'能量','J',0,max(abs(e-t.kWh*3.6e6)),.003,'states')
 if key not in cuts.index:continue
 c=cuts.loc[key]
 test('首个后段时点早于切分','次',0,int(c.score_start_s<c.cut_s or c.fit_end_s>c.cut_s),0,'cutoffs')
 m=hm[hm.run_id==key]
 test('后半掩码最早时点违规','次',0,int(m.start_s.min()<c.score_start_s-1e-6),0,'heldout_mask')
 a0=obs[(obs.run_id==key)&(obs.origin_s==0)&(obs.protocol=='A')]
 for scale,vv in a0.groupby('scale_s'):
  test(str(scale)+'s含尾段积分','kWh',r.group_kWh/(r.nodes if s=='S01' else 1),sum(vv.valid_s*vv.actual_W.fillna(0))/3.6e6,2e-7,'observed')
# Independent fixed square interval expansion, no production primitive calls.
win=read('windows'); main=win[(win.origin_s==0)&win.method.isin(['M2','M2L'])]
par=pars.set_index('param_id')
for pid,vv in main.groupby('param_id'):
 r=par.loc[pid];key=r.run_id;ms=hm if r.protocol=='B' else mask
 ms=ms[ms.run_id==key];l=ms.start_s.values;h=ms.end_s.values
 starts=np.arange(math.floor((min(l)-r.phi_s)/r.T_s)-1,math.ceil((max(h)-r.phi_s)/r.T_s)+1)*r.T_s+r.phi_s
 ends=starts+r.T_s*r.D;errs=[]
 for z in vv.itertuples():
  i=np.searchsorted(h,z.bin_start_s,side='right');j=np.searchsorted(l,z.bin_end_s)
  dur=0.
  for u,w in zip(l[i:j],h[i:j]):
   a1=max(z.bin_start_s,u);b1=min(z.bin_end_s,w)
   i1=ends.searchsorted(a1,side='right');j1=starts.searchsorted(b1)
   dur+=np.maximum(0,np.minimum(b1,ends[i1:j1])-np.maximum(a1,starts[i1:j1])).sum()
  errs.append(abs(r.PL_W*z.valid_s+dur*(r.PH_W-r.PL_W)-z.reconstructed_kWh*3.6e6))
 chk('P06',r.source,pid,'高段逐交集裁切最大差','J',0,max(errs),.03,'windows','逐个高段与有效块、单双尺度时间箱求交')
# Score every support independently. Ensure same observed mask even for baselines.
assert not win.duplicated(['run_id','protocol','scale_s','origin_s','bin_start_s','method']).any()
w=win.assign(scenario=win.scored.str.split('|',regex=False)).explode('scenario')
w=w[w.scenario.notna()].copy()
w['error']=w.reconstructed_W-w.actual_W;w['abs_J']=w.error.abs()*w.valid_s
w['J']=w.error*w.valid_s
w['support_id']=w.run_id+'-'+w.protocol+'-'+w.scenario+'-'+w.scale_s.astype(str)
key=['support_id','method']
u=w.groupby(key).agg(sec=('valid_s','sum'),n=('valid_s','size'),absJ=('abs_J','sum'),J=('J','sum'),h=('actual_W','max'),l=('actual_W','min'),ph=('reconstructed_W','max'),pl=('reconstructed_W','min')).reset_index()
t=scores.merge(u,on=key,how='outer',validate='1:1');assert len(t)==len(scores)==len(u)
for (source,protocol,meth),g in t.groupby(['source','protocol','method']):
 for name,xx,yy,unit,tol in [('mae',g.error_mae_W,g.absJ/g.sec,'W',1e-5),('seconds',g.valid_s,g.sec,'s',1e-5),('counts',g.n_bins,g.n,'箱',0),('peak',g.peak_bias_W,g.ph-g.h,'W',1e-5),('swing',g.swing_error_W,g.ph-g.pl-g.h+g.l,'W',1e-5),('signed',g.energy_bias_kWh,g.J/3.6e6,'kWh',1e-7),('abs',g.abs_bin_kWh,g.absJ/3.6e6,'kWh',1e-7)]:
  chk('P06',source,protocol+'-'+meth,name,unit,0,max(abs(xx-yy)),tol,'scores')
# Quarter-hour and constituent minute energy must agree for all paired methods.
y=t[t.scenario=='common'].pivot(index=['source','run_id','protocol','method'],columns='scale_s',values=['J','sec','n'])
for source,z in y.groupby(level=0):
 for var,tol in [('n',0),('J',.005),('sec',1e-5)]:
  chk('P06',source,'两尺度同域',var,var,0,max(abs(z[var][60]-z[var][900]*(15 if var=='n' else 1))),tol,'windows')
# Independently enumerate M3 seeds and compare arithmetic mean and per-draw errors.
sim=read('sim_windows');ref=win[(win.method=='M3')&(win.origin_s==0)][['support_id','bin_start_s','valid_s','actual_W','reconstructed_W','scored','run_id','protocol','scale_s']].rename(columns={'bin_start_s':'start_s','reconstructed_W':'avg'})
g=sim.merge(ref,on=['run_id','support_id','start_s'],validate='m:1');assert len(g)==len(sim)
chk('P06','两源','M3','逐箱模拟平均','W',0,max(abs(g.groupby(['support_id','start_s']).reconstructed_W.transform('mean')-g.avg)),1e-5,'sim_windows')
v=g.assign(scenario=g.scored.str.split('|',regex=False)).explode('scenario')
v=v[v.scenario.isin(['common','native'])].copy()
v['ae']=(v.actual_W-v.reconstructed_W).abs()*v.valid_s
j=['run_id','protocol','scale_s','scenario','seed']
u=v.groupby(j).agg(w=('valid_s','sum'),e=('ae','sum')).reset_index()
k=read('sim_scores').merge(u,on=j,how='outer',validate='1:1');assert k.e.notna().all() and k.error_mae_W.notna().all()
chk('P06','两源','M3','全部模拟逐次误差','W',0,max(abs(k.e/k.w-k.error_mae_W)),1e-5,'sim_scores')
# Original count vs strict cross-boundary masks, each run and main scale.
outcov=[]
for key,r in cuts.iterrows():
 g=obs[(obs.run_id==key)&(obs.protocol=='B')&(obs.origin_s==0)&(obs.scale_s==60)]
 src=mask[mask.run_id==key];st=src.start_s.values;en=src.end_s.values
 d=g[~g.cross&~g['tail']].copy()
 d['old_s']=[np.maximum(0,np.minimum(en,h)-np.maximum(st,l)).sum() for l,h in zip(d.start_s,d.end_s)]
 d['q']=np.floor(d.start_s/900)
 before=d[d.old_s>=57-1e-7].groupby('q').size();after=d[d.valid_s>=57-1e-7].groupby('q').size()
 outcov.append(dict(run_id=key,source=r.source,formerly_full=int((before==15).sum()),now_full=int((after==15).sum()),lost_valid_s=sum(d.old_s-d.valid_s),first_after_s=r.score_start_s,cut_s=r.cut_s))
write('support_delta',outcov)
write('check_numeric',out)
bad=[r for r in out if r['verdict']!='PASS'];print(len(out),len(bad),bad[:2]);assert not bad
