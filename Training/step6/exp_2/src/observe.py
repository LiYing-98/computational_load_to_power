"""Make the complete-trajectory plot before reductions. No AC trace is inferred."""
from chart import *
from itertools import groupby
records=table('figures/raw10.csv')
f=plate('单机扩散训练的五次完整观测','NLR 312 v2    /    4 × H100 SXM    /    横轴为各次共同起点后的时间，灰色区域保留 6 小时后的尾段','01',8.5)
ax=f.subplots(5,2,sharex=True,gridspec_kw={'width_ratios':[3,1.35]})
f.subplots_adjust(left=.142,right=.949,bottom=.149,top=.838,hspace=.28,wspace=.14)
for i,(run,block)in enumerate(groupby(records,key=lambda r:r['run_id'])):
    rows=list(block)
    t=np.array([float(r['relative_s'])/3600 for r in rows])
    good=np.array([int(r['valid_us'])>=.95*int(r['nominal_us']) for r in rows])
    for j,(name,cl,lims)in enumerate([('G_W',teal,(0,2860)),('Cp_W',blue,(0,340))]):
        y=np.array([float(r[name] or 'nan') for r in rows])
        valid=y[good]; low=min(lims[0],np.min(valid));hi=max(lims[1],np.max(valid)*1.03)
        a=ax[i,j]; a.set_xlim(0,7);a.set_ylim(low,hi)
        a.axvspan(6,7,color='#edf1f3')
        for x in t[~good]:a.axvline(x,color='#b2b8be',lw=.45,alpha=.65)
        a.plot(t[good],y[good],'.',markersize=.81,color=cl)
        a.plot(t,np.where(good,y,np.nan),lw=.42,color=cl)
        a.grid(axis='y',lw=.55);a.tick_params(length=2,labelsize=9)
        if j==0:a.text(-.103,.48,run,ha='right',va='center',transform=a.transAxes,fontsize=10,weight='bold')
        if i==0:a.set_title('全卡 G  /  W' if not j else '双路顶层代理 Cp  /  W',loc='left',fontsize=11)
        if i==4:a.set_xlabel('相对时间  /  h')
done(f,'F01_traces.png','每 10 秒对共同有效段积分，末段按实际跨度。有效覆盖不足 95% 的格子断线，未补零。横轴为相对时间，不能视作同步并发。\n两列纵轴不同。图中只有分项，没有交流整机观测。数据见 raw10.csv。')
