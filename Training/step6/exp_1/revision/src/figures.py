"""Render every published chart from CSV tables. No screen captures or prior figures used as source data."""
from draw import *
from matplotlib.patches import Patch,Rectangle
from matplotlib.lines import Line2D
def readtab(n):return rows(at('results/'+n+'.csv'))
def diagram():
    x=countmap(readtab('reconciliation'),'route');a=x['synthetic'];b=x['same_N_proxy']
    v=[float(a['G_W']),float(a['C_or_proxy_W']),float(a['other_equivalent_dc_W']),float(a['loss_W'])]
    z=[float(b['G_W']),float(b['C_or_proxy_W']),float(b['other_equivalent_dc_W']),float(b['loss_W'])]
    fig=pp.figure(figsize=(13,7.5))
    heading(fig,'02    /    计量边界      •      合成核算','同一笔 3,125 W 交流输入，电源损耗只计一次','以单台服务器全部进线为界。两行采用同一 N 和 G，改变 CPU 扣减口径。图中单位为 W。')
    ax=fig.add_axes([.11,.40,.82,.29])
    for i,(name,values)in enumerate([('完整封装',v),('CPU 代理',z)]):
        pos=0;ax.text(-45,1-i,name,ha='right',va='center',weight='bold')
        for j,(val,col)in enumerate(zip(values,[blue,jade,'#d0e5e6',gold])):
            ax.barh(1-i,val,left=pos,height=.64,color=col,edgecolor='white',lw=1)
            ax.text(pos+val/2,1-i,f'{val:,.0f}',ha='center',va='center',color=ink if j==2 else 'white',fontsize=10 if j==3 else 12,weight='bold')
            pos+=val
        ax.text(3155,1-i,'3,125',ha='left',va='center',weight='bold',fontsize=13)
    ax.set(xlim=(0,3250),ylim=(-.66,1.66));ax.axis('off')
    fig.legend(handles=[Patch(color=c,label=t)for c,t in zip([blue,jade,'#d0e5e6',gold],['四卡 GPU','CPU 或代理','其余直流等效项','电源损耗'])],loc='center',bbox_to_anchor=(.5,.74),ncol=4,frameon=False)
    ax=fig.add_axes([.035,.15,.93,.22]);ax.axis('off')
    items=[('B　含 CPU','655 W','交流输入减去四卡'),('R　完整封装','415 W','290 W 直流余项 + 125 W 损耗'),('R_proxy　代理口径','425 W','比 R 多 10 W，来自 CPU 域差')]
    for i,(s,t,u)in enumerate(items):
        x=i/3;ax.add_patch(Rectangle((x,0),.317,1,fc='#edf4f5',ec='none'))
        ax.text(x+.017,.75,s,color=gray,fontsize=11);ax.text(x+.017,.43,t,color=ink,weight='bold',fontsize=18)
        ax.text(x+.017,.13,u,color=gray,fontsize=10)
    foot(fig,'直流合计 3,000 W，假设效率为 96%。下行的 300 W 包括 10 W 代理域差，不代表硬件增加。UPS、外供冷却及外部配电均在边界外。')
    finish(fig,'F02_boundary')
def curves():
    points=readtab('points');fig,axes=pp.subplots(1,2,figsize=(13.2,7.4));fig.subplots_adjust(left=.075,right=.956,top=.66,bottom=.19,wspace=.20)
    heading(fig,'03    /    候选电源      •      有效负载','两组候选曲线的低负载效率不同','横轴为单只直流输出。Delta 使用试验输出点，HPE 使用额定功率的 10%、20%、50%、100%。')
    for ax,rail in zip(axes,['12','54']):
        grid(ax);ax.set(xlim=(100,3120),ylim=(92,96.65),xticks=[300,600,1500,2250,3000],yticks=[92,93,94,95,96],xlabel='单只输出 / W')
        ax.set_ylabel('效率 / %')
        ax.set_title(rail+' V 类支路',loc='left',fontsize=13)
        for tag,col,marker in [('D'+rail,blue,'o'),('H665',jade,'s')]:
            z=[p for p in points if p['source']==tag and p['rail_V']==rail]
            x=[float(p['observed_dc_W']or p['declared_dc_W'])for p in z];y=[float(p['eff_pct'])for p in z]
            ax.plot(x,y,color=col,lw=2.2,marker=marker,ms=6,label='HPE XD665'if tag=='H665'else'Delta')
        ax.axvline(3000,ls=':',color=gray)
        ax.axvspan(100,300,color='#eff2f6')
        if rail=='12':
            ax.annotate('92.29%',(301.89,92.29),xytext=(540,92.48),color=blue)
            ax.annotate('94.12%',(300,94.12),xytext=(800,95.05),arrowprops=dict(arrowstyle='-',color=jade),color=jade)
        else:
            ax.annotate('3,003 W 试验锚点',(3003,93.70),xytext=(1580,92.7),arrowprops=dict(arrowstyle='->',color=gray),color=blue)
            ax.annotate('94.96%',(3000,94.96),xytext=(2490,95.7),color=jade)
    axes[0].legend(frameon=False,loc='lower right',fontsize=11)
    foot(fig,'输入条件为 230 V。灰底在两组起点以下。各支路按自身曲线判定，均不外推。54 V 试验末点保留原记录，运行上限仍为 3,000 W。\n原页见来源登记 D12、D54、H665。H12 和 H54 仅用于候选电压识别，未证明目标机实装和分担。')
    finish(fig,'F03_curves')
def coverage():
    data=[r for r in readtab('scales')if r['sample']=='front6'];modes=['Delta_min','Delta_150','HPE_150','Delta6_150','HPE6_150']
    labels=['Delta · U≈60.33 · 1+2','Delta · U=150 · 1+2','HPE · U=150 · 1+2','Delta · U=150 · 2+4','HPE · U=150 · 2+4']
    fig,axs=pp.subplots(1,2,figsize=(13.7,7.5))
    fig.subplots_adjust(left=.195,right=.963,top=.655,bottom=.17,wspace=.12)
    heading(fig,'04    /    逐窗核算      •      曲线覆盖','低负载时，大量窗口没有适用的效率点','每段数字为窗口数。以同窗分项均值计算，预算 3,000 W/台。U 是不含电源损耗的假设直流负载，单位为 W。')
    colors=[jade,red,'#dce4e9'];names=['可算且未超限','可算且超限','曲线不覆盖']
    for ax,sc,tt,total in zip(axs,['q','h'],['刻钟 · 120 窗','小时 · 30 窗'],[120,30]):
        pool={r['mode']:r for r in data if r['scale']==sc}
        for i,k in enumerate(modes):
            v=pool[k];off=0
            for j,name in enumerate(['within','over','unknown']):
                n=int(v[name]);ax.barh(4-i,n,left=off,height=.58,color=colors[j],edgecolor='white')
                if n:ax.text(off+n/2,4-i,str(n),ha='center',va='center',fontsize=11,weight='bold',color=ink if j==2 else 'white')
                off+=n
            assert off==total
        ax.set(xlim=(0,total),ylim=(-.55,4.55),yticks=list(range(4,-1,-1)),yticklabels=labels if sc=='q'else ['']*5,xticks=[])
        ax.spines['bottom'].set_visible(False);ax.set_title(tt,loc='left',fontsize=13)
    fig.legend(handles=[Patch(color=c,label=k)for c,k in zip(colors,names)],frameon=False,ncol=3,loc='center',bbox_to_anchor=(.50,.742))
    foot(fig,'“1+2” 表示一只 12 V、两只 54 V 电源投入，轨内均分。“2+4” 同理。灰色窗口均因 12 V 负载低于曲线起点而未知。\nmin_10 采用原始精度的 U。支持区间只说明能否条件计算，未覆盖部分不能当作未超限。')
    finish(fig,'F04_coverage')
def budget():
    fig,axs=pp.subplots(1,2,figsize=(14.1,7.5))
    fig.subplots_adjust(left=.15,right=.94,top=.665,bottom=.19,wspace=.47)
    heading(fig,'05    /    容量临界      •      同时同载假设','同一组分项与 150 W 直流余项，十台可以落在预算两侧','30 kW 供十个独立单机作业。左图看交流余量，右图反求容许的 U。分路均为 1+2 等分条件。')
    pool={r['model']:r for r in readtab('capacity_grid')if r['hosts']=='10'and r['allowance_ac_W']=='0'and r['count12']in ['','1']and D(r['U_W'])==150}
    names=['fixed_94','Delta','Delta_nominal','HPE','fixed_96']
    labels=['固定效率 94%','Delta 试验横轴','Delta 标称横轴','HPE 标称横轴','固定效率 96%']
    a,b=axs
    a.set(yticks=range(4,-1,-1),yticklabels=labels,xlim=(-610,320),ylim=(-.7,4.6),xticks=[-400,-200,0,200],xlabel='整批预算余量 / W')
    grid(a,'x');a.axvline(0,color=ink,lw=1.3)
    for i,key in enumerate(names):
        v=float(pool[key]['room_W']);col=jade if v>=0 else red
        a.barh(4-i,v,height=.5,color=col)
        a.text(v+(9 if v>0 else -9),4-i,f'{v:+.1f}',ha='left'if v>0 else'right',va='center',color=col,weight='bold',fontsize=10)
    a.set_title('不预留时，负值代表超出预算',loc='left',fontsize=13)
    b.set_title('每台再预留 40 W 后，临界值下移',loc='left',fontsize=13)
    cuts={(x['model'],x['reserve_W']):float(x['U_limit_W'])for x in readtab('cuts')if x['n']=='10'and x['count12']=='1'}
    b.set(yticks=[2,1,0],yticklabels=['Delta 试验','Delta 标称','HPE 标称'],xlim=(78,188),ylim=(-.68,2.7),xlabel='其他直流负载上限 / W 每台',xticks=[80,100,120,140,160,180])
    b.axvline(150,ymin=.16,color=gold,ls='--',lw=1.3)
    b.text(152,2.52,'U = 150',color=gold,fontsize=10);grid(b,'x')
    for i,tag in enumerate(names[1:4]):
        x=cuts[tag,'40'];y=cuts[tag,'0']
        b.plot([x,y],[2-i]*2,color='#a7bdc6',lw=3)
        for j,z in enumerate([x,y]):
            col=[blue,jade][j];b.plot(z,2-i,'o',ms=10,color=col)
            b.text(z,2-i+.19,f'{z:.2f}',color=col,ha='center',va='bottom',weight='bold')
    b.legend(handles=[Line2D([0],[0],ls='',marker='o',ms=8,color=c,label=t)for c,t in [(blue,'预留 40 W'),(jade,'无预留')]],frameon=False,loc='lower center',ncol=2,fontsize=10)
    foot(fig,'余量 = 30,000 W − 10 × 单机估算输入。预留仅从交流预算扣减。固定效率为简化假设，候选曲线不代表目标服务器的真实效率。\nU 不含转换损耗。左图的分路试算只改变效率依据，不改变 GPU、CPU 代理及 U。')
    finish(fig,'F05_budget')
def matrix():
    data=[r for r in readtab('windows')if r['mode']=='R240']
    runs=sorted({r['run_id']for r in data})
    fig,axs=pp.subplots(2,1,figsize=(14,8.4))
    fig.subplots_adjust(left=.13,right=.955,top=.705,bottom=.215,hspace=.5)
    heading(fig,'06    /    分辨率      •      相同有效时间','51 个刻钟超限，按小时加权后 30 个均值均未超限','色块标出单机功率距 3,000 W 预算的差值。正值代表超过预算。两个尺度累计试算电量均为 88.1096 kWh。')
    write_data=[]
    for ax,scale,n in zip(axs,['q','h'],[24,6]):
        z=np.array([[float(r['estimate_W'])-3000 for r in data if r['scale']==scale and r['run_id']==k]for k in runs])
        assert z.shape==(5,n) and np.isfinite(z).all() and (z>0).sum()==int(next(x['over'] for x in readtab('scales') if x['sample']=='front6' and x['mode']=='R240' and x['scale']==scale))
        for iy,k in enumerate(runs):
            for j,u in enumerate(z[iy]):
                if u>0:col=red if u>15 else '#d77046'
                else:col=jade if u<-80 else '#c6e2e1' if u<-20 else '#ebf3f3'
                ax.add_patch(Rectangle((6*j/n,4-iy),6/n,1,edgecolor='white',fc=col,lw=1.2))
                txt=f'{u:+.0f}' if abs(u)>=.5 else ('+<1'if u>0 else '−<1')
                ax.text(6*(j+.5)/n,4.5-iy,txt,ha='center',va='center',fontsize=9.4 if n==24 else 10.2,weight='bold'if u>0 else 'normal',
                    color='white' if u<-80 or u>15 else ink)
                write_data.append(dict(run_id=k,scale=scale,i=j,offset_W=u,shown=txt,excess=u>0))
        ax.set(xlim=(0,6),ylim=(0,5),yticks=np.arange(.5,5),yticklabels=runs[::-1],xticks=list(range(7)),xticklabels=[f'{i} h'for i in range(7)])
        ax.set_title(('刻钟   /   每格 15 分钟'if n==24 else'小时   /   每格 60 分钟'),loc='left',fontsize=12)
        ax.spines['bottom'].set_visible(False)
    fig.legend(handles=[Patch(color=k,label=l)for k,l in [(jade,'余量 > 80 W'),('#c6e2e1','余量 20 至 80 W'),('#ebf3f3','预算内 0 至 20 W'),('#d77046','超出 0 至 15 W'),(red,'超出 > 15 W')]],frameon=False,loc='center',bbox_to_anchor=(.5,.132),ncol=5,fontsize=10)
    foot(fig,'固定 R_proxy = 240 W，已经包含服务器电源损耗。显示值取整，判定使用未舍入功率。横轴为相对时刻，不代表同一绝对时间。\n没有跨机同时峰值或瞬时超限秒数的观测。')
    write('figures/matrix.csv',write_data)
    finish(fig,'F06_scale')
def compare():
    fig,axs=pp.subplots(1,2,figsize=(14,7.6),gridspec_kw={'width_ratios':[1.12,1]})
    fig.subplots_adjust(left=.156,right=.954,bottom=.2,top=.676,wspace=.52)
    heading(fig,'07    /    工程简化      •      历史条件诊断','替换 GPU 后不再超限，仅替换 CPU 代理时仍有 51 窗超限','左图每次作业内单独替换，保持各自电量。右图按 3,000 W 预算反推含损耗差额的可执行上限。')
    x,y=axs;sel={t['mode']:t for t in readtab('scales')if t['scale']=='q'and t['sample']=='front6'}
    data=['R240','flat_C','flat_G']
    x.set(yticks=[2,1,0],yticklabels=['同窗两项原值','仅替换 CPU 代理','仅替换四卡合计'],xlim=(0,120),ylim=(-.6,2.6),xticks=[0,30,60,90,120],xlabel='刻钟数')
    for i,k in enumerate(data):
        p=int(sel[k]['over']);q=120-p
        x.barh(2-i,q,height=.5,color='#cbe7e3')
        if p:x.barh(2-i,p,height=.5,left=q,color=red)
        x.text(q/2,2-i,str(q)+' 个未超',ha='center',va='center',weight='bold')
        if p:x.text(q+p/2,2-i,str(p)+' 个超限',color='white',ha='center',va='center',weight='bold')
    x.set_title('每台假设差额固定 240 W',fontsize=13,loc='left')
    y.set_title('时间尺度改变可用余量',fontsize=13,loc='left')
    trows={r['support']:r for r in readtab('scale_thresholds')if r['allowance_W']=='0'}
    y.set(xlim=(0,340),ylim=(-.6,3.6),xticks=[0,80,160,240,320],xlabel='向下取至 0.01 W 后的上限 / W 每台',
        yticks=[3,2,1,0],yticklabels=['冻结分项','30 个小时','120 个刻钟','135 个刻钟'])
    for i,k in enumerate(['frozen','front6_h','front6_q','all_candidates_q']):
        val=float(trows[k]['executed_W']);y.barh(3-i,val,height=.52,color=blue if val>=240 else gold)
        y.text(val+5,3-i,f'{val:.2f}',va='center',ha='left',weight='bold',fontsize=11)
    y.axvline(240,color=red,ls='--',lw=1);grid(y,'x')
    foot(fig,'仅替换一项时，采用该作业前六小时的共同有效秒加权均值。事后分解不证明事前预测精度或物理成因。\n右图为同一尺度内所有窗口均满足预算所需的上限。红虚线位于 240 W，未计额外预留。')
    finish(fig,'F07_effect')
def main():
    for f in (diagram,curves,coverage,budget,matrix,compare):f()
    specs=[('F01_windows','五次刻钟观察','figures/windows.csv','src/observe.py'),
      ('F02_boundary','合成计量边界','results/reconciliation.csv','src/figures.py'),
      ('F03_curves','候选曲线','results/points.csv','src/figures.py'),('F04_coverage','逐窗曲线支持','results/scales.csv','src/figures.py'),
      ('F05_budget','预算临界','results/capacity_grid.csv|results/cuts.csv','src/figures.py'),
      ('F06_scale','同窗分辨率','figures/matrix.csv|results/windows.csv','src/figures.py'),
      ('F07_effect','替换与门槛','results/scales.csv|results/scale_thresholds.csv','src/figures.py')]
    write('figures/index.csv',[dict(path='figures/'+name+'.png',title=cap,data=source,program=p,font=font,sha256=sha(at('figures/'+name+'.png')))for name,cap,source,p in specs])
    print('figures',len(specs))
if __name__=='__main__':main()
