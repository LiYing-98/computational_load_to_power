from common_rev import *
import numpy as np,pandas as pd
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.collections import LineCollection
blue,red,grey,ink,teal='#1265A0','#CA512C','#567082','#12304B','#007E75'
plt.rcParams.update({'font.family':'Microsoft YaHei','axes.unicode_minus':False,'font.size':10.5,'axes.labelcolor':ink,'text.color':ink,'xtick.color':ink,'ytick.color':ink,'axes.spines.top':False,'axes.spines.right':False,'axes.spines.left':False,'axes.edgecolor':'#CCD6DE','axes.grid':True,'axes.axisbelow':True,'grid.color':'#E6EDF0','xtick.major.size':0,'ytick.major.size':0})
def get(n):return pd.read_csv(P/n,encoding='utf-8-sig')
def put(t,n):
 p=O/n;p.parent.mkdir(exist_ok=True,parents=True)
 t.to_csv(p,index=False,encoding='utf-8-sig',float_format='%.10f',lineterminator='\n')
def draw(f,id,title,note):
 d=O/'figures';d.mkdir(exist_ok=True,parents=True)
 f.text(.042,.943,id+'    '+title,fontsize=16,weight='bold')
 f.text(.042,.035,note,color=grey,fontsize=10)
 f.savefig(d/(id+'.png'),dpi=155);plt.close(f)
def stamp(t):return pd.Timestamp(t).value//1000
def run():
 sel=[18296,55830,47934,47996,54290];why=['最早有覆盖','时长中位','最长','覆盖最低','原负差反例']
 keys=get('audit/exposure_keys.csv').set_index('row_id').loc[sel]
 x=pd.concat([c[c.job.isin(keys.job)] for tag in 'ng' for c in pd.read_csv(H/f'.runtime/sources/eg_{tag}.csv',dtype={'channel':str},chunksize=160000)])
 x['ts']=pd.to_datetime(x.utc,utc=True).to_numpy('datetime64[us]').astype('i8')
 tags=[];ix=[];paired=get('results/diagnostic/alternative.csv')
 for j,(rid,r) in enumerate(keys.iterrows()):
  a=stamp(r.start_utc);b=stamp(r.end_utc);dur=(b-a)/6e7;units='分钟';tail=(b-a)%900000000/6e7
  vals={};edges=[a,b]
  for k in ('N','0','1'):
   part=x[(x.job==r.job)&(x.host==r.host)&(x.channel==k)].sort_values('ts')
   assert part.groupby('ts').W.nunique().max()==1
   part=part.drop_duplicates('ts')
   for h in ['L','Z']:
    t=part.ts.to_numpy()-(21600*1000000 if k!='N' and h=='Z' else 0)
    edges.extend(t[(t>a)&(t<b)])
    vals[k,h]=(t,part.W.to_numpy())
  t=np.unique(edges);l=t[:-1];e=t[1:];m={}
  for k,(u,w) in vals.items():
   q=u.searchsorted(l,'right')-1
   good=(q>=0)&(q<len(u)-1)&(np.diff(u,append=u[-1])[q]<=120000000)
   m[k]=np.where(good,w[q],np.nan)
  v={}
  for h in ['L','Z']:
   v[h]=[m['N',h],m['0',h]+m['1',h]];v[h].append(v[h][0]-v[h][1])
   tags.append(dict(row_id=rid,job=r.job,host=r.host,start=r.start_utc,end=r.end_utc,state=r.state,author_final=r.author_final,clock=h,seconds=(b-a)/1e6,tail_s=tail*60,display_N_s=sum((e-l)[np.isfinite(v[h][0])])/1e6,display_G_s=sum((e-l)[np.isfinite(v[h][1])])/1e6,display_B_s=sum((e-l)[np.isfinite(v[h][2])])/1e6))
   for rec in paired[paired.row_id==rid].itertuples():
    u0=a+rec.i*900000000;w=np.maximum(0,np.minimum(e,u0+900000000)-np.maximum(l,u0))
    assert w[np.isfinite(v[h][2])].sum()==900000000
    assert abs(np.nansum(w*v[h][2])/900000000-(rec.B_W if h=='L' else rec.B_W_Z))<1e-6
  fig,axs=plt.subplots(3,2,figsize=(12.6,7.4),sharex='col',sharey='row',gridspec_kw={'width_ratios':[1.6,1]})
  fig.subplots_adjust(left=.103,bottom=.157,top=.77,right=.968,hspace=.24,wspace=.08)
  fig.text(.042,.89,f"{r.host}    ·    {r.state}    ·    作者终表{'保留' if r.author_final else '未收录'}    ·    尾段 {tail*60:.2f} 秒    ·    原始快照条件保持，浅灰为该通道缺口")
  fig.legend([Line2D([],[],c=blue,lw=2),Line2D([],[],c=red,lw=2,ls='--')],['L   卡按当地钟','Z   卡按原始 Z'],loc='upper right',bbox_to_anchor=(.98,.889),frameon=False,ncol=2)
  left=(l-a)/6e7;end=(e-a)/6e7
  for i,label in enumerate(['iLO   N','两卡   G','差额   B*']):
   y=np.r_[v['L'][i],v['Z'][i]];gap=max(1,(np.nanmax(y)-np.nanmin(y))*.11) if np.isfinite(y).any() else 1
   for col,lim in enumerate([dur,min(15,dur)]):
    ax=axs[i,col];ax.set_xlim(0,lim)
    if np.isfinite(y).any():ax.set_ylim(np.nanmin(y)-gap,np.nanmax(y)+gap)
    if not col:ax.set_ylabel(label+'  (W)')
    if not i:ax.set_title('记录全程' if not col else '起始 15 分钟内',loc='left')
    if i==2:ax.set_xlabel('距子段记录起点（分钟）')
    if dur-tail>0 and dur-tail<lim:ax.axvspan(dur-tail,dur,color='#FFEBD1',alpha=.7)
    for h,c in [('L',blue),('Z',red)]:
     if i==0 and h=='Z':continue
     p=v[h][i];use=(left<lim)&np.isfinite(p)
     if use.any():
      lines=np.stack([np.c_[left[use],p[use]],np.c_[end[use],p[use]]],axis=1)
      ax.add_collection(LineCollection(lines,colors=c,linewidths=1.7 if h=='L' else 1.15,linestyles='solid' if h=='L' else 'dashed'))
     else:ax.text(.02,.85 if h=='Z' else .7,h+' 无支持',transform=ax.transAxes,color=c,fontsize=9)
    both=(~np.isfinite(v['L'][i]))&(~np.isfinite(v['Z'][i]))&(left<lim)
    for s,z in zip(left[both],end[both]):ax.axvspan(s,z,color='#DDE3E8',alpha=.8)
  nm='A0'+str(j+1)
  draw(fig,nm,f'Eagle 双时标  |  {why[j]}   ·   子段 {rid}','N 在两种假设下相同。卡时标仅按预案解释，缺口不延长。浅橙为实际刻钟尾段。单个子段不能确定时区或训练阶段。')
  ix.append(dict(figure=nm+'.png',target='N/G/B*',data='audit/visual_support.csv & Step6 eg_n/g via src/visual.py',keys=f'row_id={rid}',selection_rule=why[j],scale_s='原流及首900',coverage='2 hypotheses, one run',unit='W/node',limitation='瞬时快照保持假设'))
 put(pd.DataFrame(tags),'audit/visual_support.csv');table('audit/initial_figures.csv',ix)
if __name__=='__main__':run()
