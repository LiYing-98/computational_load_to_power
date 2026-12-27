"""Publication plates. Each panel consumes an archived table rather than precomputed artwork."""
from chart import *
from matplotlib import patches
from matplotlib.lines import Line2D
from collections import defaultdict
from pathlib import Path
from itertools import groupby
import sys
def res(n):return table('results/'+n+'.csv')
def sub(rows,**kw):return [r for r in rows if all(r[k]==str(v)for k,v in kw.items())]
def one(rows,**kw):
    v,=sub(rows,**kw);return v
def grid(a,which='y'):
    a.grid(axis=which,lw=.7);a.tick_params(length=0,pad=7)
def txt(a,x,y,t,c=navy,**kw):
    a.text(x,y,t,color=c,va='center',**kw)
def label(a,text):
    a.set_title(text,fontsize=11.5,loc='left',pad=13)
def zone(a,xy,w,h,c,line=None):
    a.add_patch(patches.Rectangle(xy,w,h,fc=c,ec=line or 'none',lw=.7))
light='#ecf6f4';rose='#fbedec';mist='#eef3f8';sand='#fdf2e8'
names={'frozen':'冻结均值','full':'含尾有效段','hour':'对齐小时','rolling':'滑动小时','q15':'前 24 刻钟','all_q':'全部满刻钟'}
nums=[1,5,30,105,120,135]
def zoom():
    t=[z for z in table('figures/raw10.csv')if z['run_id']=='N10742933'and int(z['relative_s'])<7200]
    q=[z for z in res('scale_windows')if z['run_id']=='N10742933'and z['scale']=='q15' and int(z['start_q'])<8]
    f=plate('首两小时反复出现高平台与回落','SD-01   /   N10742933   /   实测分项   /   横轴为作业相对时间，竖线为 15 分钟分界','02',6.5)
    for j,(k,name,c,lim)in enumerate([('G_W','全部四卡 G  /  W',teal,(0,2800)),('Cp_W','双路代理 Cp  /  W',blue,(150,335))]):
        a=f.add_axes([.094,[.536,.189][j],.848,.257]);label(a,name)
        x=(np.array([int(r['relative_s'])for r in t])+5)/60;y=np.array([float(r[k]or'nan')for r in t])
        good=np.array([r['nominal_us']==r['valid_us']for r in t])
        a.set(xlim=(0,120),xticks=range(0,121,15),ylim=lim)
        a.plot(x,np.where(good,y,np.nan),color=c,lw=.92,label='10 秒共同有效均值')
        a.scatter(x[~good],y[~good],s=9,color=amber,zorder=5,label='含缺口的 10 秒格')
        for i,row in enumerate(q):
            a.hlines(float(row[k]),15*i,15*(i+1),lw=1.5,ls='--',color=navy,label='刻钟加权均值' if not i else None)
        grid(a,'both')
        if j:a.set_xlabel('作业相对时间  /  min')
        else:
            a.tick_params(labelbottom=False);a.legend(bbox_to_anchor=(1,1.25),loc='upper right',ncol=3,frameon=False,fontsize=9)
    done(f,'F02_zoom.png','数据来自 raw10.csv 和 scale_windows.csv。含缺口格只用有效秒，以点标示，不跨缺口连线。两图纵轴不同。\n没有任务事件记录，不能把回落指定为检查点、优化器更新或某种通信事件。')
def boundary():
    f=plate('整机测点决定能够分离的功率','单台物理机   /   同一有效时间掩码   /   N 覆盖全部交流有功进线，包括备用与独立辅助输入','03',6.5)
    a=f.add_axes([.045,.145,.91,.66]);a.set_xlim(0,100);a.set_ylim(0,100);a.axis('off')
    zone(a,(0,78),100,22,navy)
    txt(a,2,91,'服务器交流输入 N',c='white',weight='bold',size=13)
    txt(a,98,91,'46 次目标训练均未取得合格 N',c='#f4c194',ha='right',weight='bold',size=12)
    txt(a,2,83,'从有功表计向内追溯，同机覆盖，机内损耗只计一次。',c='#ccdee9',size=10)
    for y,tag,need1,expr,note,shade,col in [(58,'只有 N、G','同机全部实装 GPU','B = N − G','已含 CPU 与转换损耗。先保留 B。',light,teal),
        (39,'补完整封装 C','重新取三组共同秒','R = N − G − C','必须与完整封装搭配。',mist,blue),
        (20,'仅有代理 Cp 和 N、G','顶层 0+2 代理','Rp = N − G − Cp','包含代理未覆盖部分。不能和 R 混用。',mist,blue),
        (1,'本批只有 G、Cp','未测到 N','K = G + Cp','仅给已知分项和预算余量。',sand,amber)]:
        zone(a,(0,y),100,17,shade);zone(a,(0,y),.45,17,col)
        txt(a,2,y+8.5,tag,c=col,weight='bold',size=11);txt(a,25,y+8.5,need1,c=dim,size=10.2)
        txt(a,45,y+8.5,expr,weight='bold',size=11.7);txt(a,66,y+8.5,note,size=10.4)
    done(f,'F03_domains.png','不含上游 UPS、变压器、机外网络和外冷。仪表名称不证明测点。若 C 或 Cp 加入后覆盖改变，先重新积分 N 与 G。\n定义与核查依据见 protocol.md、labels.csv 和 raw_jobs.csv。图中分区不表示功率占比。')
def paper():
    d=[r for r in res('external_intervals')if r['included']=='true']
    gname={'base':'默认','UEFI':'固件模式','CPU_scaling':'CPU 调频','GPU_limit':'GPU 限功率','GPU_frequency':'GPU 调频','batch':'批量'}
    f=plate('同一型号服务器的表内差额随设置变化','Hodak 等，SR670 四张 V100   /   表 1、3–7 的单机工况，重复默认格只计一次   /   不是 Kestrel 参数','04',6.7)
    a=f.add_axes([.179,.21,.736,.577]);grid(a,'x');a.set(xlim=(288,535),ylim=(-.54,5.54))
    ave=float(one(res('external_stats'),arm='unique_single')['mean_W'])
    a.axvline(ave,ls='--',lw=1.15,color=dim)
    for i,(key,n)in enumerate(gname.items()):
        v=sorted(sub(d,group=key),key=lambda r:float(r['gap_W']));y=5-i
        x=np.asarray([float(r['gap_W'])for r in v])
        yy=np.linspace(-.2,.2,len(x))+y if len(x)>1 else [y]
        a.hlines(y,min(x),max(x),lw=1.7,color=gray)
        for z,k,u in zip(v,x,yy):
            a.plot([float(z['rounding_lo_W']),float(z['rounding_hi_W'])],[u,u],color=navy,lw=1.3)
            a.scatter(k,u,c=teal,s=37,edgecolor='white',lw=.45,zorder=3)
        txt(a,532,y,f'{len(v)} 格',ha='right',c=dim,size=9)
    a.set_yticks(range(5,-1,-1),list(gname.values()))
    a.set_xlabel('表列交流电量减 GPU 电量后按时长折算  /  W')
    txt(a,ave,5.82,'工况等权均值  %.2f W'%ave,c=dim,size=10,ha='center')
    done(f,'F04_external.png','每点一格，错开纵向位置便于辨认。横线只考虑表内电量与时长的显示分辨率。数据见 external_intervals.csv。\n20 格共用一个来源族，无全进线和有效秒证明。单机功率表 469 W 与相同默认格的电量法 470.21 W 不重复计数。')
def profileplot():
    f=plate('同一业务的每机分项随作业规模变化','46 次训练，九档   /   空心点为冻结 G + Cp，实心点为一次作业的有效段均值   /   取消也只计实际覆盖','05',7)
    a=f.add_axes([.144,.184,.755,.643]);s=res('runs');k0=res('frozen');cfs=['SD-01','SD-02','SD-04','SD-08','SD-16','LoRA-02','LoRA-04','LoRA-08','LoRA-16']
    a.set(xlim=(1660,2990),ylim=(-.55,8.65),xticks=range(1800,3000,200))
    grid(a,'x')
    for y,cf in zip(reversed(range(9)),cfs):
        d=sub(s,configuration=cf);x=float(one(k0,configuration=cf)['K_W']);v=sorted(float(t['K_W_per_node'])for t in d)
        cancel=d[0]['terminal']=='CANCELLED';cc=amber if cancel else teal
        if cancel:a.axhspan(y-.45,y+.45,facecolor=sand,zorder=-3)
        a.plot([min(v),max(v)],[y,y],color=cc,alpha=.34)
        a.scatter(v,y+np.linspace(-.23,.23,len(v)),s=21,c=cc,zorder=3)
        a.scatter(x,y,s=86,facecolor='none',edgecolor=navy,lw=1.4,zorder=4)
        txt(a,2982,y,f'{len(v)} 次'+('取消'if cancel else '完成'),ha='right',c=cc,size=10)
    a.axhline(3.5,lw=.8,color=gray);a.set_yticks(range(8,-1,-1),cfs)
    a.set_xlabel('每台 GPU 板与 CPU 代理的已知合计 K  /  W')
    done(f,'F05_profiles.png','每作业按同组有效秒汇总再除节点数，点在纵向略错开。数据来自 runs.csv 和 frozen.csv，均为已暴露资料。\n2 台及 8 台 LoRA 未观测到正常完成。横向离散不代表整机误差，也不用于推断本机占卡比例。')
def equipment():
    f=plate('单一候选盘组和两张网卡只能解释部分直流负荷','双 SA210S 各按 18 W 典型，盘按 Micron 7450 PRO PS0 条件值   /   每行只选择一种盘组   /   C 级','06',6.55)
    a=f.add_axes([.238,.213,.685,.554]);r=res('bundles')
    keys=['K384.S38','K768.S38','K1536.S15a','K1536.S15b','K1536.S76','K1536.S38']
    labels=['384 GB    1 × 3.84 TB','768 GB    1 × 3.84 TB','1.5 TB    1 × 15.36 TB  薄','1.5 TB    1 × 15.36 TB  厚','1.5 TB    2 × 7.68 TB','1.5 TB    4 × 3.84 TB']
    y=np.arange(6)[::-1]
    def val(mode):return np.array([float(one(r,branch_id=k+'.'+mode+'.typical')['U0_W'])for k in keys])
    a.barh(y,36,color=blue,height=.52,label='两张网卡')
    a.barh(y,val('idle')-36,left=36,color=teal,height=.52,label='盘组空闲')
    a.barh(y,val('seq_write')-val('idle'),left=val('idle'),color='#e3a270',height=.52,label='顺序写相对空闲增量')
    for j,x,x1 in zip(y,val('idle'),val('seq_write')):txt(a,x1+1.2,j,'%g → %g'%(x,x1),size=10)
    a.set_yticks(y,labels);a.set_xlim(0,103);a.set_xlabel('U0 仅含网卡与盘组  /  W DC 等效');grid(a,'x')
    a.legend(loc='lower left',bbox_to_anchor=(-.02,1.016),frameon=False,ncol=3)
    done(f,'F06_parts.png','数据来自 module_points.csv 与 bundles.csv。薄与厚分别指 7 mm、15 mm。网卡典型值不是下界，盘表为参考 RMS。\n未知 X 包括内存、主板管理、未计互连和机内散热等，另有带正负号的桥接量。各行均未证实装，不按库存比例加权。')
if __name__=='__main__':
    for fun in (zoom,boundary,paper,profileplot,equipment):fun()
