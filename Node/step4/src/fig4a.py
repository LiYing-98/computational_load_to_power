"""Node Step 4 research figures 02–04. Only derived CSVs, no raw telemetry."""
from common4 import *
os.environ['MPLCONFIGDIR']=str(R/'.runtime/figa')
import matplotlib as mpl
mpl.use('Agg')
from matplotlib import pyplot as plt
from matplotlib import font_manager as fm
from matplotlib.patches import Rectangle
from matplotlib.lines import Line2D
import numpy as np
for p in ('C:/Windows/Fonts/msyh.ttc','C:/Windows/Fonts/msyhbd.ttc'):
    if Path(p).exists():fm.fontManager.addfont(p)
face=next((s for s in ('Microsoft YaHei','Noto Sans CJK SC','Source Han Sans SC','PingFang SC','WenQuanYi Micro Hei') if s in {j.name for j in fm.fontManager.ttflist}),None)
if not face:raise RuntimeError('需中文字体')
ink='#142D43';muted='#4A6174';rule='#D9E3EB'
teal='#007B73';blue='#235AB3';gold='#BC5812';purple='#8050A9'
mpl.rcParams.update({'font.family':face,'font.size':11,'axes.unicode_minus':False,'axes.labelcolor':muted,
 'axes.spines.top':False,'axes.spines.right':False,'axes.spines.left':False,'axes.spines.bottom':False,'axes.edgecolor':rule,
 'xtick.color':muted,'ytick.color':muted,'text.color':ink,'axes.titlecolor':ink,
 'svg.fonttype':'path','svg.hashsalt':'node4a','figure.facecolor':'white','figure.dpi':100})
def frame(num,title,what):
    f=plt.figure(figsize=(15,8.6))
    f.text(.048,.934,'NODE 04    /    '+num,weight='bold',size=11,color=teal)
    f.text(.95,.934,'CPU 功率研究     ·     计量边界与同机对照',ha='right',size=11,color=muted)
    f.add_artist(Line2D([.048,.95],[.911,.911],lw=1,color=rule))
    f.text(.048,.839,title,size=24,weight='bold')
    f.text(.048,.788,what,size=13,color=muted)
    return f
def axes(f,box,t,subtitle,grid='y'):
    x,y,w,h=box
    f.text(x,y+h+.080,t,weight='bold',size=15)
    f.text(x,y+h+.039,subtitle,color=muted,size=11.3)
    a=f.add_axes(box)
    a.set_axisbelow(True);a.tick_params(length=0,pad=7)
    if grid:a.grid(axis=grid,color=rule,lw=.9)
    return a
def note(f,t,b):
    f.add_artist(Line2D([.048,.95],[.112,.112],lw=1,color=rule))
    f.text(.048,.069,t,color=ink,size=11.5)
    f.text(.048,.030,b,color=muted,size=10)
def export(f,name,rows):
    out('figures/'+name+'.csv',rows)
    f.savefig(R/f'figures/{name}.svg',metadata={'Date':None})
    f.savefig(R/f'figures/{name}.png',dpi=175)
    f.savefig(R/f'.runtime/figa/{name}.png',dpi=64)
    plt.close(f)
    print(name,len(rows))
def idle():
    f=frame('02','同一颗处理器在不同闲核策略下，零活跃核读数相差约 54 W',
       '左图按整台列示 4 个独立平台的空闲证据。右图固定同一颗处理器，改变允许的硬件休眠状态。')
    a=axes(f,[.062,.23,.397,.39],'不同平台的原报或复算值','CPU 功率（W/台）   ·   每个平台 1 台，只有首行确认裸空闲','x')
    rows=[]
    inputs=[('IJAVA_0','双路 E5-2630 v4','裸空闲，600 秒',teal),('IVAR1_0','单路 E5-2680 v3','SERT Idle，120 秒',blue),
            ('I7313_0','单路 EPYC 7313P','近空载低点，时长未知',gold),('IN03_anchor','双路 Xeon Silver 4210','原报空闲，时长未知',purple)]
    anchors={r['case_id']:r for r in read('idle/anchors.csv')}
    for i,(key,model,stat,col)in enumerate(inputs):
        z=anchors[key];val=float(z['total_W']);y=3-i
        rows.append(dict(panel='platform',label=stat,**z))
        a.text(0,y+.16,model,weight='bold',size=11.3)
        a.text(54,y+.16,stat,ha='right',size=10.6,color=col)
        a.barh(y-.13,val,height=.19,color=col)
        a.text(val+.9,y-.13,f'{val:.2f}',size=11.5,va='center',color=col,weight='bold')
    a.set(xlim=(0,54),ylim=(-.6,3.7),yticks=[],xticks=range(0,51,10))
    ax=axes(f,[.542,.23,.392,.39],'同一颗 10 核 Xeon 的策略干预','RAPL（W/颗）   ·   每点原测 300 秒，44 个图读点，4 种策略')
    pol=read('idle/policy.csv')
    for k,col,m in zip(('C0','C1','C3','C6'),[gold,purple,blue,teal],('s','D','^','o')):
        g=[v for v in pol if v['c_state']==k]
        rows.extend(dict(panel='hardware_policy',**z)for z in g)
        x=[int(z['active_cores'])for z in g];y=[float(z['estimated_W'])for z in g]
        ax.plot(x,y,marker=m,color=col,ms=6,lw=1.9,alpha=.93,label=k)
        ax.text(-.18,y[0]+(2 if k=='C3'else -2 if k=='C6'else 0),f'{y[0]:.1f}',ha='right',va='center',size=10.5,color=col,weight='bold')
    ax.set(xticks=range(11),xlim=(-1.2,10.25),ylim=(0,70),xlabel='活跃物理核数')
    ax.legend(loc='lower right',ncols=2,frameon=False,fontsize=10.5)
    note(f,'双路读数按台相加，单路按实装一颗。策略试验只确认一颗 E5-2680，型号后缀及整机路数未知。硬件 C0 与服务状态 S0 含义不同。',
      '来源   Brunnert 表 1、v. Kistowski 第 4 页、Balci 的 PkgWatt、vinnana 表 3、TS-BatPro 图 1。测点和状态各异，不据此排列硬件能效。')
    export(f,'02_idle',rows)
def candidates():
    f=frame('03','运行段与短时静置段存在功率差，持续就绪仍缺证据',
      'Kestrel 两台在线服务器分别有 191 和 1,022 组后置短窗。所有短窗都与客户端调用交叠，无法确认稳态待机。')
    a=axes(f,[.05,.212,.367,.40],'同机三态证据缺口','所选平台各 1 台或 1 套配置，不跨行配对',None)
    a.axis('off');a.set_xlim(0,4.8);a.set_ylim(-.5,5.05)
    rows=[]
    names=[('IJAVA','普通服务器',('已确认','无','无')),('K_rate','Kestrel 定时',('无','8 秒候选','代理')),
        ('K_finite','Kestrel 有限',('无','8 秒候选','代理')),('J1','P100 服务器',('无','短尾候选','代理')),('J3','i7 桌面机',('无','持模候选','代理'))]
    for i,txt in enumerate(('S0 裸空闲','S1 就绪','S2 运行')):
        a.text(1.88+1.16*i,4.64,txt,weight='bold',ha='center',size=11)
    for i,(key,name,fields)in enumerate(names):
        rows.append(dict(panel='states',key=key,label=name,S0=fields[0],S1=fields[1],S2=fields[2]))
        y=3.79-i*.87;a.text(.01,y,name,size=11.1,va='center')
        for j,v in enumerate(fields):
            bg,col=('#EAF0F4',muted)if v=='无'else ('#D4F1E8',teal)if v=='已确认'else ('#DDE9FC',blue)if v=='代理'else ('#FFEDD6',gold)
            x=1.88+j*1.16
            a.add_patch(Rectangle((x-.545,y-.36),1.09,.72,color=bg,lw=0))
            a.text(x,y,v,ha='center',va='center',size=10.6,color=col,weight='bold')
    ax=axes(f,[.536,.225,.398,.387],'运行减相邻或同块的静置参考','CPU 代理功率差（W/台）   ·   各行的基准定义不同','x')
    ax.axvline(0,color=ink,lw=1.2)
    vals=[r for r in read('kestrel/quiet_summary.csv')if r['subset']=='main'and r['field']=='active_minus_post_W']
    for z in vals:
        y=3 if z['mode']=='rate'else 2
        rows.append(dict(panel='quiet',**z))
        v=float(z['median'])
        ax.plot([float(z['p10']),float(z['p90'])],[y,y],lw=5,color='#92D1C9',solid_capstyle='round')
        ax.scatter([v],[y],s=103,c=teal,zorder=3,edgecolor='white')
        ax.text(v,y+.23,f'{v:.2f} W',ha='center',color=teal,weight='bold')
        ax.text(12.4,y,f"{z['supported']} 对",ha='right',color=muted,va='center')
    for source,y,col in [('J1',1,blue),('J3',0,purple)]:
        vals=[r for r in read('newpairs/contrasts.csv') if r['source_id']==source]
        rows.extend(dict(panel='other',**z) for z in vals)
        x=sorted(float(z['change_W'])for z in vals)
        ax.scatter(x,[y+(.07 if j%2 else -.07)for j in range(len(x))],s=72,color=col,edgecolor='white',zorder=3)
        ax.text(.33,y,f'{len(x)}'+(' 个策略块'if y else ' 个部署'),color=col,va='center',size=10.5)
    ax.set(yticks=[0,1,2,3],yticklabels=['桌面机','P100','有限','定时'],xlim=(-.6,12.7),ylim=(-.52,3.72))
    f.text(.536,.152,'前两行标中位数和 P10–P90，后两行逐组列点。',color=muted,size=10.8)
    note(f,'“无”表示缺少该状态的推理证据。桌面机六个部署各 11 次，P100 四个策略块各 1 次。短窗、持模与排空证据不等同于服务持续就绪。',
      '来源   NLR 312 两路顶层 RAPL 之和、CloudLab J1 双封装、桌面机 J3 单一封装通道。数值仅用于诊断，不能当作停止接单后的可兑现降幅。')
    export(f,'03_candidates',rows)
def scans():
    f=frame('04','比较相邻负荷档位时，要同时看相同条件下的重复波动',
      'Kestrel 共 2,424 个执行窗。每种模式仅 1 台主机、1 次会话，三列纵轴范围不同，无法把跨列差异单独归因于服务模式。')
    rows=[]
    for j,(mode,name,xlab)in enumerate(zip(('rate','finite','offline'),('在线定时','有限请求','离线批量'),('计划请求率（次/秒）','计划请求率（次/秒）','批量（条）'))):
        left=.064+j*.31
        lv=[r for r in read('kestrel/levels.csv')if r['mode']==mode]
        s=len({r['scan']for r in lv});n=sum(int(r['n_windows'])for r in lv)
        rows.extend(dict(panel='levels',**z)for z in lv)
        ax=axes(f,[left,.357,.262,.266],name+f'   /   {n:,} 窗',f'{s} 组扫描，{len(lv)} 个档位点   ·   CPU 代理（W/台）')
        types=('InstructCoder','MLPerf')if j<2 else ('L512','L1024')
        for g,col,m in zip(types,(blue,teal),('o','^')):
            group=[r for r in lv if g in r['scan']]
            xx=[float(z['level'])for z in group];yy=[float(z['CPU_proxy_W'])for z in group]
            ax.scatter(xx,yy,c=col,alpha=.66,marker=m,s=20 if j<2 else 30,edgecolor='none',label=g)
        ax.set_xlabel(xlab,labelpad=7)
        ax.legend(loc='upper center',bbox_to_anchor=(.48,1.03),frameon=False,ncol=2,fontsize=9.7,handletextpad=.05,columnspacing=1.1)
        ax.set_ylim(*[(225,239),(241,247.8),(247.7,250)][j])
        for idx,(file,col,title) in enumerate([('adjacent','proxy_delta_W','相邻档绝差'),('repeats','rep_second_minus_first_W','同档重复绝差')]):
            data=[z for z in read('kestrel/'+file+'.csv')if z['mode']==mode]
            rows.extend(dict(panel=file,**z)for z in data)
            y=.208-idx*.049
            nums=[abs(float(z[col]))for z in data if z[col]]
            f.text(left,y,title,size=10.8,color=muted)
            txt=f'{st.median(nums):.2f}  /  {pct(nums,.9):.2f} W    ({len(nums)})'if nums else '没有同档重复'
            f.text(left+.26,y,txt,size=11.2,color=ink if nums else gold,weight='bold',ha='right')
    note(f,'统计量为中位数 / P90，括号内为配对数。相邻档比较同组档位的汇总值，同档比较同种子的第 2 次与第 1 次。未将重复切片视作独立主机。',
      '来源   NLR 312 顶层 RAPL 0 + 1。有限请求按语料着色，含多个长度和种子，离线按计划长度着色。定时任务按顺序增负荷，时间漂移可能影响趋势。')
    export(f,'04_scans',rows)
if __name__=='__main__':
    idle();candidates();scans()
