"""Decision plots and their precise primary tables."""
from plates import *
def quota():
    f=plate('限额尺度越细，可回填的差额通常越小','SD-01 五次历史作业   /   30 kW 均分十台   /   同一个常值须满足所列每个窗口，向下保留 0.01 W','07',6.6)
    row=sub(res('allowance'),hosts=10)
    for i,(name,key,c,lim)in enumerate([('B  已含 CPU 和电源损耗','B_fill_W',blue,(375,560)),('Rp  还须配套同域 Cp','Rp_fill_W',teal,(130,320))]):
        a=f.add_axes([.18+i*.415,.202,.35,.544]);grid(a,'x');label(a,name+'   /   W 每台')
        a.set_xlim(lim);a.set_ylim(-.68,5.68);a.set_yticks(range(5,-1,-1))
        if i:a.set_yticklabels([])
        else:a.set_yticklabels([v+'  '+str(n)for v,n in zip(names.values(),nums)])
        for j,k in enumerate(names):
            y=5-j;t,q=(float(one(row,scale=k,reserve_W=v)[key]) for v in [40,0])
            a.hlines(y,t,q,color=gray,lw=4)
            for x,col,s,off,al in [(t,amber,'s',-4,'right'),(q,c,'o',4,'left')]:
                a.scatter(x,y,c=col,s=46,marker=s,zorder=4)
                txt(a,x+off,y,'%.2f'%x,c=col,size=9.7,ha=al,weight='bold')
    f.text(.18,.822,'左端方块  预留 40 W/台',color=amber,size=10);f.text(.44,.822,'右端圆点  零预留',color=navy,size=10)
    done(f,'F07_limits.png','两图刻度不同，左侧为每种尺度的窗口数。数据见 allowance.csv。含尾是各作业全部共同有效段，滚动小时步长为 15 分钟。\nB 与 Rp 的约束可能来自不同窗口，不能将两者相减反推 Cp。预算上限不代表实际用电量。')
def curves():
    f=plate('两组电源曲线给出的共同可行区间不同','SD-01 十台   /   230 V、1+2 均分、无独立辅助交流   /   每台同一个附加直流量 U，全部窗口同时满足   /   C 级','08',6.8)
    r=sub(res('intervals'),hosts=10,count12=1)
    for side,h in enumerate([0,40]):
        a=f.add_axes([.144+side*.434,.197,.388,.58]);label(a,'每台交流预留   %d W'%h);grid(a,'x')
        a.set(xlim=(46,205),ylim=(-.57,5.68),xticks=[60,90,120,150,180])
        a.set_yticks(range(5,-1,-1),list(names.values()) if not side else ['']*6);a.set_xlabel('U = U0 + X + Δ    /   W')
        for i,k in enumerate(names):
            for family,ofs,cc in [('HPE',.15,teal),('Delta',-.15,blue)]:
                z=one(r,scale=k,reserve_W=h,family=family);y=5-i+ofs
                if z['verdict']=='OK':
                    l,u=(float(z[v])for v in ('U_min_W','U_max_W'))
                    a.plot([l,u],[y,y],lw=4,solid_capstyle='round',c=cc)
                    txt(a,u+3.6,y,f'{l:.2f}–{u:.2f}',size=8.6,c=cc)
                else:
                    t='各窗有解，交集为空'if z['verdict']=='EMPTY_INTERSECTION'else '至少一窗无支持内解'
                    txt(a,62,y,family+'   '+t,c=cc,size=8.5)
    f.text(.63,.841,'上排  HPE 声明',size=10,color=teal);f.text(.8,.841,'下排  Delta 试验',size=10,color=blue)
    done(f,'F08_supply.png','下限由效率曲线最小支持点决定，不代表需要消耗的最小功率。无支持内解也不能推出设备在物理上不可用。\n数据见 intervals.csv。刻钟为各作业相对起点口径。2+4 低载越界、9 台和 11 台结果另见原表。')
def matrix():
    f=plate('冻结点相同，不保证每个小时的判断相同','SD-01 十台   /   每台 3,000 W，零预留   /   表中每格为越线窗口数与该尺度总数   /   全部为 C 级压力情景','09',6.5)
    a=f.add_axes([.043,.164,.912,.64]);a.set(xlim=(0,100),ylim=(0,100));a.axis('off')
    old=sub(res('anchor'),hosts=10,reserve_W=0);new=sub(res('pathways'),family='HPE',reserve_W=0)
    pairs=[('M0    Rp = 240 W',sub(old,model='M0')),('M3    B = 481.56 W',sub(old,model='M3'))]+[
        ('M2    U = '+v+' W',sub(new,U_W=v))for v in ('81','88.5','141')]
    width=12.6
    for i,k in enumerate(names):txt(a,23.4+width*(i+.5),94,names[k],size=10,weight='bold',ha='center')
    for j,(legend,d)in enumerate(pairs):
        y=81-j*17;txt(a,0,y,legend,size=11,weight='bold')
        for i,k in enumerate(names):
            z=one(d,scale=k);n=int(z['over']);tot=int(z['windows']);x=23.4+i*width
            shade=light if not n else rose if n/tot<=.2 else '#f5d3c6';col=teal if not n else red
            zone(a,(x,y-7.7),width-.66,15.2,shade)
            txt(a,x+(width-.66)/2,y,f'{n} / {tot}',size=11,c=col,weight='bold',ha='center')
    txt(a,0,1.0,'M1    无合格标签、独立重复或留出，未拟合负荷斜率。',c=dim,size=10.2)
    done(f,'F09_models.png','B 按冻结 Cp + 240 精确锚定，仅显示两位。M2 用 HPE 1+2 均分，Δ = 0，U 为显式探针。绿色表示该尺度未超，红色表示至少一窗超。\n数据见 anchor.csv 和 pathways.csv。各尺度支持重叠，不能跨列加总，也不能据此选择误差最小的预测模型。')
def skew():
    f=plate('临界方案的余量小于显示精度扰动的影响','SD-01 十台   /   前六小时 120 个刻钟   /   HPE 1+2，U = 81 W，无预留   /   逐项改变条件，C 级','10',6.1)
    a=f.add_axes([.251,.236,.666,.537]);grid(a,'x')
    order=['nominal','eff_up','eff_down','skew55','skew60']
    d=sub(res('precision'),family='HPE',scale='q15',U_W=81,reserve_W=0)
    labels=['原表效率、均分','效率加 0.005 个百分点','效率减 0.005 个百分点','54 V 分担 55% 与 45%','54 V 分担 60% 与 40%']
    a.set(xlim=(-2.3,2.75),ylim=(-.65,4.72));a.set_yticks(range(4,-1,-1),labels);a.axvline(0,c=navy,lw=1.3)
    for y,k in zip(range(4,-1,-1),order):
        z=one(d,mode=k);x=float(z['margin_batch_W']);col=teal if x>=0 else red
        a.barh(y,x,height=.46,color=col)
        txt(a,x+(.065 if x>0 else -.065),y,f'{x:+.3f}',c=col,ha='left'if x>0 else 'right',weight='bold',size=11)
    a.set_xlabel('整批最小余量  /  W     负数表示超限')
    done(f,'F10_rounding.png','效率扰动只取两位小数百分数末位的一半，表示显示灵敏度，并非计量误差范围。分担只改变两路 54 V 的输出比例。\n数据见 precision.csv。真实料号、辅助负荷、线路等效及分担未知，不能按此微小余量放行。')
def simultaneous():
    f=plate('批量合计合规时，个别主机仍可能超限','五个 SD-01 作业各复制一次   /   10 通道共同有效段   /   2025-09-20 日志钟假设同步   /   零预留，C 级','11',7.0)
    r=sub(res('clock_windows'),scale='civil_q15');x=np.arange(24)
    for j,(key,cap,t)in enumerate([('batch_W',30000,'整批  /  kW'),('max_node_W',3000,'同期最高单台  /  kW')]):
        a=f.add_axes([.106,[.545,.193][j],.828,.247]);grid(a);label(a,t)
        limits=[(25.4,31.15),(2.54,3.115)][j];a.set_ylim(limits)
        a.axhline(cap/1000,c=red,lw=1.2,ls='--')
        for cond,col,legend in [('Rp240',blue,'M0  Rp = 240 W'),('U88.5',teal,'M2  U = 88.5 W')]:
            p=np.array([float(z[key])/1000 for z in sub(r,condition=cond)])
            a.plot(x,p,c=col,lw=1.4,marker='o',ms=3.8,label=legend)
            a.scatter(x[p>cap/1000],p[p>cap/1000],s=43,facecolors='none',edgecolors=red,lw=1.1,zorder=4)
        a.set_xlim(-.45,23.5);a.set_xticks(x[::3],[z['start_civil'][11:16]for z in sub(r,condition='Rp240')][::3])
        if not j:a.legend(loc='lower right',bbox_to_anchor=(1.008,1.015),frameon=False,ncol=2);a.tick_params(labelbottom=False)
        else:a.set_xlabel('共同刻钟的起点  /  日志民用时间')
    done(f,'F11_joint.png','红虚线为 30 kW 或 3 kW 限额，红圈为超限。M2 用 HPE 1+2 均分。点只表示窗口均值，线段只引导阅读。\n同一作业集合 N10742933、35、37、38、39。非十台同时实测，不能同各自起点的 120 窗混计。数据见 clock_windows.csv。')
def schedule():
    f=plate('错峰改变同时功率，不改变给定占用电量','一个 SD-01 与一个 LoRA-02 各运行 900 秒   /   共三台   /   HPE 1+2，U = 141 W，每台预留 10 W   /   C 级','12',6.8)
    d=res('dispatch')
    for i,delay in enumerate([0,450,900]):
        a=f.add_axes([.188,.64-.205*i,.618,.148]);grid(a)
        t=sub(d,case_id='mixed_'+str(delay))
        for x in t:
            if not x['scenario_W']:continue
            l,r=float(x['start_s']),float(x['end_s']);p=float(x['scenario_W'])/1000
            a.bar(l,p,width=r-l,align='edge',color=blue if float(x['margin_W'])<0 else teal)
            a.hlines(p+float(x['expected'])*.01,l,r,color=navy,lw=1.35)
        a.axhline(8.65,color=red,ls='--',lw=1.2)
        a.set(xlim=(0,1800),ylim=(0,10),xticks=range(0,1801,300),yticks=[0,4,8])
        a.text(-.115,.54,('同时开始'if not delay else '错开 %d 秒'%delay),ha='right',va='center',transform=a.transAxes,weight='bold',fontsize=11)
        peak=max(float(x['scenario_W'])for x in t)/1000
        a.text(1.045,.51,'%.3f kW\n整批%s'%(peak,'超限'if any(x['within']=='false'for x in t)else '通过'),ha='left',va='center',
            transform=a.transAxes,color=red if peak>8.65 else teal,fontsize=11)
        if i==2:a.set_xlabel('外给日程相对时间  /  s')
        else:a.tick_params(labelbottom=False)
    f.text(.184,.825,'同时在运功率  /  kW',color=dim);f.text(.62,.825,'整批限额  8.65 kW',color=red)
    done(f,'F12_schedule.png','三种排布在运电量均为 2.186684 kWh。深色顶线表示含预留的约束用量，预留不入电量。未占用时段不估设备待机。\n即使整批通过，2.95 kW 单机限额仍有不满足。LoRA-02 仅为外给片段。数据见 dispatch.csv 和 mixed_0、450、900 的回执。')
if __name__=='__main__':
    for fun in (quota,curves,matrix,skew,simultaneous,schedule):fun()
