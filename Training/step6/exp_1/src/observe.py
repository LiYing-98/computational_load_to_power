"""Inspect original channels BEFORE making new sample summaries."""
from plots import *
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from collections import defaultdict
from jobs import get_groups
def overlay(a,l,h,y,color=blue):
    # Each civil-hour here is relative to the observation anchor, not UTC midnight.
    a.hlines(y,l,h,colors=color,lw=1.65,zorder=4)
def coarse(a,x):
    for i,(l,r,y) in enumerate(x):
        overlay(a,l,r,y)
    by=defaultdict(list)
    for l,r,y in x:by[int(round(l*4))//4].append((l,r,y))
    for block,z in by.items():
        if len(z)==4:overlay(a,block,block+1,np.mean([u[2] for u in z]),amber)
def legend(f,labels):
    handles=[Line2D([],[],color=c,lw=w,ls=ls) for c,w,ls in [('#91AEC0',1.4,'-'),(blue,2,'-'),(amber,2,'-'),(teal,1.6,'--')]]
    f.legend(handles+[Patch(fc='#F6DBD1')],labels,ncol=5,frameon=False,bbox_to_anchor=(.966,.838),loc='upper right',fontsize=9.6)
def kestrel(out):
    ix={x['run_id']:x for x in get_groups()}
    w=pd.read_csv(S/'results/meter/host_windows.csv');ch=rows(S/'results/meter/channels.csv')
    masks=rows(S/'results/meter/masks.csv')
    for rid,tag,desc in [('N10742933','F04','首个单机案例'),('N10742939','F05','最长共同跨度'),('N10742971','F06','双机短尾超过 855 秒')]:
        rec=ix[rid];hosts=rec['host_set'].split('|')
        valid=[(int(u['start_us'])/3.6e9,int(u['end_us'])/3.6e9) for u in masks if u['mask']=='joint' and u['run_id']==rid]
        a,b=[int((datetime.datetime.fromisoformat(rec[x])-datetime.datetime(1970,1,1))//datetime.timedelta(microseconds=1)) for x in ['start_local','end_local']]
        h=(b-a)/3.6e9
        gaps=[(r,l)for r,l in zip([0]+[u[1]for u in valid],[u[0]for u in valid]+[h]) if l>r]
        f,axs=plt.subplots(3,1,figsize=(12.3,7.6),sharex=True,gridspec_kw={'height_ratios':[2,2,.66]})
        f.subplots_adjust(left=.105,right=.96,top=.764,bottom=.153,hspace=.18)
        left=np.array([z[0] for z in valid]);right=np.array([z[1]for z in valid])
        for j,(channel,col,lab) in enumerate([('nvml','gpu4_W','全卡 G'),('rapl','cpu_W','0+2 代理')]):
            ax=axs[j];ax.set_ylabel(lab+'（W）');ax.set_xlim(0,h)
            for host in hosts[:1]:
                v,=[u for u in ch if u['host_id']==host and u['run_id']==rid and u['channel']==channel]
                p=T/'step1/.runtime/nlr'/(v['channel_id']+'.npz');assert sha(p)==v['cache_sha']
                with np.load(p)as d:t=d['t'];x=d['v'][:,:4].astype(float)
                if j:
                    y=np.diff(x[:,0]+x[:,2])/np.diff(t);t=t[:-1]+np.diff(t)/2
                else:y=x.sum(axis=1)/1e3
                tt=(t-a)/3.6e9
                ix0=left.searchsorted(tt,'right')-1
                y[(ix0<0)|(tt>right[ix0])]=np.nan
                ax.plot(tt,y,color='#91AEC0',lw=.52)
                s=w[(w.run_id==rid)&(w.host_id==host)&(w.scale_s==900)].sort_values('start_s')
                mean=np.average(s[col],weights=s.valid_s)
                ax.axhline(mean,ls='--',color=teal,lw=1.2,zorder=3)
                q=s[(s.end_s-s.start_s==900)&(s.valid_s>=855)]
                overlay(ax,q.start_s/3600,q.end_s/3600,q[col])
                for i,u in q.groupby(q.start_s//3600):
                    if len(u)==4:overlay(ax,i,i+1,np.average(u[col],weights=u.valid_s),amber)
                out.append(dict(figure=tag,source='S01',key=rid,host_alias=host,trace=channel,span_s=(b-a)/1e6,valid_s=s.valid_s.sum(),tail_s=(b-a)%900000000/1e6,common_q=len(q),mean_W=mean,mean_support='joint incl partial tail',display='first sorted alias only'))
            ax.axvspan(h-h%.25,h,facecolor='#F6DBD1',alpha=.7)
        z=axs[2];z.set(ylim=(0,2),xlabel='自必要通道共同起点起（小时）',yticks=[.5,1.5],yticklabels=['整机 N','共同缺口'])
        z.axhspan(0,1,fc='#F6DBD1');z.text(h/2,.47,'无整机进线记录',ha='center',va='center',color=red)
        z.vlines([l for l,r in gaps],1.1,1.9,color=red,lw=.75)
        legend(f,['原采样 / 计数器差分','合格刻钟','连续四窗','含尾段有效均值','尾段或整机缺口'])
        draw(f,tag,'Kestrel    '+desc+'    ·    '+rid,'竖线标记剔除时段的起点，线宽放大。未跨失效间隔插值。图中没有 N，不能由此识别 R_proxy 或其峰值。',f'四卡扩散    /    {len(hosts)} 台中展示编号排序首台，全组共同掩码    /    原时标时区待核    /    尾段 {(b-a)%900000000/1e6:.2f} 秒')
def eagle(out):
    ids=[18296,47934,54290];fix=pd.read_csv(P/'audit/exposure_keys.csv').set_index('row_id').loc[ids]
    paired=pd.read_csv(Q/'results/eagle/paired900.csv')
    xx=pd.concat([v[v.job.isin(fix.job)]for letter in 'ng' for v in pd.read_csv(H/f'.runtime/sources/eg_{letter}.csv',dtype={'channel':str},chunksize=200000)])
    xx['t']=pd.to_datetime(xx.utc,utc=True).to_numpy('datetime64[us]').astype('i8')
    for (rid,r),tag,desc in zip(fix.iterrows(),['F07','F08','F09'],['最早可比','长记录','负差反例']):
        a,b=[pd.Timestamp(m).value//1000 for m in (r.start_utc,r.end_utc)]
        h=(b-a)/3.6e9;x=xx[(xx.job==r.job)&(xx.host==r.host)]
        f,ax=plt.subplots(3,2,sharex=True,sharey='row',figsize=(12.5,8.1))
        f.subplots_adjust(left=.10,right=.96,top=.731,bottom=.15,hspace=.2,wspace=.085)
        for j,cl in enumerate(['L','Z']):
            ed=[a,b];channels=[]
            for k in ('N','0','1'):
                q=x[x.channel==k].sort_values('t');assert q.groupby('t').W.nunique().max()==1
                q=q.drop_duplicates('t')
                u=q.t.to_numpy()-(21600000000 if k!='N' and cl=='Z' else 0)
                ed.extend(u[(u>a)&(u<b)]);channels.append((u,q.W.to_numpy()))
            edges=np.unique(ed);l=edges[:-1];w=np.diff(edges);m=[]
            for ts,v in channels:
                i=ts.searchsorted(l,'right')-1
                ok=(i>=0)&(i<len(ts)-1)&(np.diff(ts,append=ts[-1])[i]<=120000000)
                m.append(np.where(ok,v[i],np.nan))
            n,g=m[0],m[1]+m[2];d=n-g
            pair=paired[paired.row_id==rid].sort_values('i')
            assert len(pair)>0
            for k,(y,label) in enumerate(zip([n,g,d],['iLO  N*','两卡 G*','差额 B*'])):
                z=ax[k,j];z.set_xlim(0,h)
                z.stairs(y,(edges-a)/3.6e9,baseline=None,color='#91AEC0',lw=.7)
                ok=np.isfinite(y);miss=np.diff(np.r_[0,(~ok).astype(int),0])
                for il,ir in zip(np.flatnonzero(miss==1),np.flatnonzero(miss==-1)):
                    z.axvspan((edges[il]-a)/3.6e9,(edges[ir]-a)/3.6e9,fc='#F6DBD1')
                ave=np.average(y[ok],weights=w[ok]) if ok.any() else None
                if ave is not None:z.axhline(ave,ls='--',lw=1.35,color=teal,zorder=3)
                if j==0:z.set_ylabel(label+'（W）')
                if k==0:z.set_title('L    卡按山地当地时间' if not j else 'Z    卡按原始 Z 时间',fontsize=11,loc='left',weight='bold')
                if k==2:z.set_xlabel('自记录开始（小时）')
                if k==2 and (d<0).any():z.axhline(0,lw=.75,color=red)
                # The stored matched integrals have the exact same supports in both interpretations.
                values=[pair.N_W,pair.N_W-pair[cl],pair[cl]][k]
                coarse(z,[(i/4,(i+1)/4,y0) for i,y0 in zip(pair.i,values)])
                if k==2:
                    for i,x0 in zip(pair.i,values):
                        left=a+i*900000000
                        wt=np.maximum(0,np.minimum(edges[1:],left+900000000)-np.maximum(l,left))
                        assert wt[ok].sum()==900000000 and abs(np.nansum(y*wt)/9e8-x0)<1e-6
                out.append(dict(figure=tag,source='EGL',key=rid,host_alias=None,trace=cl+'_'+label.split()[-1],span_s=(b-a)/1e6,valid_s=w[ok].sum()/1e6,tail_s=(b-a)%900000000/1e6,common_q=len(pair),mean_W=ave,mean_support='per trace incl tail',display='ZOH max gap 120 s; author_final='+str(r.author_final)))
        legend(f,['原快照保持','双钟完整刻钟','连续四窗','各通道有效均值','未观测'])
        draw(f,tag,f'Eagle    {desc}    ·    记录 {rid}','* 诊断量。两卡相对时差 6 小时，间隔大于 120 秒或无下个点不保持。缺口着色，短缺口在全程图上可能不可见。',f'{r.state}    /    作者终表标志 {r.author_final}    /    记录跨度 {h:.2f} 小时，双钟共同 {len(pair)} 个完整刻钟    /    不由曲线形态选择时钟')
if __name__=='__main__':
    out=[];kestrel(out);eagle(out);table('audit/visual_support.csv',out)
