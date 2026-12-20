"""Deterministic print figures, raster previews, and the exact plotting tables."""
from base import *
os.environ['MPLCONFIGDIR']=str(ROOT/'.runtime/matplotlib')
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
from matplotlib.patches import Rectangle
from matplotlib.ticker import FixedLocator
from PIL import Image
import numpy as np
ink='#122F46';muted='#48667D';fade='#DDE7EC';teal='#00796F';gold='#AE601A'
blue='#255F9C';rose='#AE4344';light='#EFF4F6'
fonts=['Microsoft YaHei','Noto Sans CJK SC','Source Han Sans SC','PingFang SC','SimHei']
installed={q.name for q in fm.fontManager.ttflist}
font=next((f for f in fonts if f in installed),None)
if not font:raise RuntimeError('请安装微软雅黑、思源黑体或Noto Sans CJK SC')
mpl.rcParams.update({'font.family':font,'axes.unicode_minus':False,'axes.labelcolor':muted,'xtick.color':muted,'ytick.color':ink,'font.size':11,'axes.spines.top':False,'axes.spines.left':False,'axes.spines.right':False,'axes.spines.bottom':False,'axes.titleweight':'bold','axes.titlecolor':ink,'text.color':ink,'svg.hashsalt':'node-step2-v11','figure.facecolor':'white','axes.facecolor':'white','savefig.dpi':190,'xtick.major.size':0,'ytick.major.size':0})
def canvas(i,title,subtitle,width=15,height=8.4):
    f=plt.figure(figsize=(width,height))
    f.text(.046,.939,'NODE   /   02     '+str(i).zfill(2),fontsize=11,fontweight='bold',color=teal,va='center')
    f.text(.952,.939,'算电协同    ·    空闲功率参数研究',ha='right',va='center',fontsize=11,color=muted)
    h=height
    f.text(.045,.94-.55/h,title,fontsize=20.5,fontweight='bold',va='center')
    f.text(.046,.94-.99/h,subtitle,fontsize=11.2,color=muted,va='center')
    return f
def finish(f,stem,note,source,points):
    dump('figures/data/'+stem+'.csv',points)
    h=f.get_figheight()
    f.text(.046,.59/h,note,fontsize=10.25,color=ink,va='center')
    f.text(.046,.285/h,source,fontsize=9.4,color=muted,va='center')
    p=OUT/'figures'/stem
    f.savefig(p.with_suffix('.png'),dpi=190,metadata={'Software':'Node step2 v1.1'})
    f.savefig(p.with_suffix('.svg'),metadata={'Date':None,'Creator':'Node step2 v1.1'})
    plt.close(f)
    q=ROOT/'.runtime'/('preview_'+stem+'.png')
    q.parent.mkdir(exist_ok=True,parents=True)
    with Image.open(p.with_suffix('.png')) as im:
        im.thumbnail((1080,880));im.save(q)
def axes(f,rect,title,grid='x'):
    a=f.add_axes(rect)
    a.set_title(title,loc='left',fontsize=13,pad=16)
    a.set_axisbelow(True);a.grid(axis=grid,color=fade,lw=.85)
    a.tick_params(labelsize=10.2,pad=5)
    return a
def coverage():
    m=[x for x in get('coverage_matrix.csv') if x['denominator']=='core']
    i=csvindex(m,'target_id')
    f=canvas(1,'43 个设备方向中，23 个至少有一种状态可估','每格显示最高可用档位和一个具体配置的取整值（W/卡或完整模块）。计入类比后有值 47 / 172，限 A 和 B 时为 37 / 172。',16.8,12)
    color=dict(A=teal,B='#CFE1EF',C='#FFE0AE',D=light)
    for j,(k,label) in enumerate(zip('ABCD',['A  同条件实测','B  近似参考','C  类比估算','D  缺可用值'])):
        x=.047+j*.167
        f.add_artist(Rectangle((x,.818),.013,.018,facecolor=color[k],transform=f.transFigure))
        f.text(x+.019,.827,label,va='center',fontsize=10.8)
    cut={'P24':'RTX PRO 6000 服务器版','P31':'Intel Max 1100','P32':'Intel Max 1550'}
    for col,ids in enumerate([list(range(1,23)),list(range(23,44))]):
        a=f.add_axes([.041+.477*col,.088,.447,.702])
        a.set_xlim(0,9.9);a.set_ylim(22.5,-1.35);a.axis('off')
        a.text(.08,-.73,'设备及板型',fontsize=11.5,fontweight='bold',va='center')
        for j,state in enumerate(CORE):a.text(4.25+1.41*(j+.5),-.73,state,ha='center',va='center',fontweight='bold')
        for pos,nn in enumerate(ids):
            code=sid(nn);y=pos+.34;x=i[code+'_S0'];label=cut.get(code,x['normalized'])
            if nn in (25,31,33,40):a.axhline(y-.51,color=muted,lw=.85,zorder=4)
            a.text(.07,y,code,va='center',fontsize=9.35,color=muted)
            a.text(.74,y,label,va='center',fontsize=10.15,color=ink)
            for j,state in enumerate(CORE):
                item=i[code+'_'+state];g=item['grade']
                xp=4.25+1.41*j
                a.add_patch(Rectangle((xp,y-.465),1.35,.93,color=color[g],lw=0))
                v='D' if not item['mid_W'] else g+'  '+str(math.floor(float(item['mid_W'])+.5))
                a.text(xp+.675,y,v,ha='center',va='center',fontsize=10.5,color='white'if g=='A' else '#839BAA'if g=='D'else ink,fontweight='bold' if g!='D' else 'normal')
    finish(f,'01_coverage','S0 为裸空闲或未分配，S1 为在线清醒待机，M-post 为任务后持模，M-engine 为离线引擎静置。每格只需一种配置有值，不代表全平台覆盖。','来源  coverage_matrix.csv。D 不等于零。跨列数值不保证同卡，计算增量请查 analysis_pairs.csv。',m)
def paired_and_post():
    pairs=csvindex(get('analysis_pairs.csv'),'pair_id')
    post=[r for r in get('analysis_parameters.csv') if r['parameter_id'].startswith('A4post_')]
    f=canvas(2,'同卡待机增量与任务后驻留功率要分别查','左图连接相同设备组的两个状态。右图是另一项持模试验，标出三次约 600 秒窗口的平均值和最小至最大值。',16,8.5)
    a=axes(f,[.157,.194,.305,.512],'同组 S0 → S1   ·   W/卡')
    points=[]
    cat=[('H100  TP1','A1_perf_boost_h100_sxm_vllm_baseline'),('H100  TP2','A1_multi_gpu_tp2_baseline'),('H100  TP4','A1_multi_gpu_tp4_baseline'),('H100  DP2','A1_multi_gpu_dp2_baseline'),('H100  TP2 × DP2','A1_multi_gpu_tpdp_baseline'),('A100 80G  TP1','A1_perf_boost_a100_sxm4_vllm_baseline'),('A10  单卡','A10-stop'),('V100  双卡','V100-warm')]
    for j,(lab,key) in enumerate(cat):
        d=pairs[key];low=float(d['S0_W'])/int(d['cards']);high=float(d['S1_W'])/int(d['cards'])
        c=teal if d['grade']=='A' else blue
        a.plot([low,high],[j,j],lw=3.2,color=c);a.scatter([low],[j],s=66,color='white',edgecolors=c,lw=2,zorder=3);a.scatter([high],[j],s=72,color=c,zorder=4)
        a.text(low-4,j,f'{low:.1f}',ha='right',va='center',fontsize=10.5);a.text(high+4,j,f'{high:.1f}',va='center',fontsize=10.5,color=c,fontweight='bold')
        points.append(dict(panel='pair',label=lab,**d))
    a.set_yticks(range(len(cat)),[lab+'   '+pairs[key]['grade'] for lab,key in cat]);a.set_ylim(len(cat)-.5,-.5);a.set_xlim(0,154);a.set_xticks(range(0,151,30))
    b=axes(f,[.613,.194,.332,.512],'任务后持模 M-post   ·   W/卡')
    order=sorted(post,key=lambda t:-float(t['mid_W']))
    names=dict(P06='B200',P04='H200 SXM',P01='H100 SXM',P09='A100 40G',P17='L4',P18='A10',P22='T4')
    for j,d in enumerate(order):
        low,mid,hi=[float(d[k])for k in ('low_W','mid_W','high_W')]
        b.hlines(j,0,mid,color='#DAE6E9',lw=4)
        b.plot([low,hi],[j,j],lw=2,color=teal,marker='|',ms=13,mew=1.8);b.scatter([mid],[j],color=teal,s=39,zorder=3)
        b.text(mid+6,j,f'{mid:.1f}',va='center',fontsize=10.5,fontweight='bold')
        points.append(dict(panel='post',label=names[d['device_id']],device_id=d['device_id'],parameter_id=d['parameter_id'],low_W=low,mid_W=mid,high_W=hi))
    b.set_xlim(0,280);b.set_xticks(range(0,251,50));b.set_ylim(len(order)-.5,-.5);b.set_yticks(range(len(order)),[names[d['device_id']]+'   A'for d in order])
    finish(f,'02_state_power','空心点表示未分配或未加载，实心点表示在线待机。左图 A 使用 Qwen2.5-7B 默认策略，B 为其他模型的运维报告。右图每型号只有一张实体卡。','来源  Vadari、A10 与 V100 运维记录、MLSys·im。右图 Qwen2.5-1.5B-Instruct、FP16、批量 1。短线可能被点覆盖，详细范围见图源数据。',points)
def propagation():
    q=get('analysis_sensitivity.csv');p=[r for r in get('analysis_scenarios.csv') if r['scenario_id'].startswith('12-')]
    f=canvas(3,'同样偏高 20 W/卡，基准的来源会改变偏差方向','假设情景。偏差统一按估计值减真实值。左图按受影响卡数放大，右图先消去已经进入整机基准的共同项。',15.6)
    a=axes(f,[.09,.205,.355,.495],'同向偏差的功率影响   ·   kW','y')
    for count,color in [(2000,teal),(1000,blue),(100,gold)]:
        vals=[i for i in q if int(i['affected_cards'])==count and float(i['bias_W_card'])>0]
        a.plot([0]+vec(vals,'bias_W_card'),[0]+vec(vals,'power_kW'),color=color,marker='o',ms=5,lw=2.5)
        a.text(51.8,count*.05,f'{count:,} 卡',color=color,va='center',fontsize=10.5,fontweight='bold')
    a.scatter([20],[40],s=130,color='white',edgecolors=teal,lw=2.4,zorder=4)
    a.annotate('2,000 卡 × 20 W\n= 40 kW',xy=(20,40),xytext=(7,68),fontsize=11,ha='left',color=teal,arrowprops={'arrowstyle':'-','color':teal})
    a.set_xlim(0,63);a.set_ylim(0,107);a.set_xlabel('单卡假设偏差（W）',labelpad=9);a.set_xticks([0,10,20,30,40,50])
    b=axes(f,[.624,.205,.313,.495],'混合算例中的净偏差   ·   kW')
    for off,g,col,name in [(-.145,p[:4],blue,'独立实测基准'),(.145,p[4:],teal,'由同一 S0 推算基准')]:
        vals=vec(g,'mid');b.barh(np.arange(4)+off,vals,height=.235,color=col,label=name)
        for j,v in enumerate(vals):b.text(v+(.52 if v>=0 else -.52),j+off,f'{v:+.0f}',va='center',ha='left' if v>=0 else 'right',fontsize=11,fontweight='bold',color=col)
    b.set_ylim(3.55,-.77);b.set_xlim(-22,10);b.set_xticks([-20,-15,-10,-5,0,5,10]);b.set_yticks(range(4),['仅 S0 高估','仅 S1 高估','两项均高估','S0 高估、S1 低估'])
    b.axvline(0,color=ink,lw=.9)
    b.legend(ncol=2,frameon=False,fontsize=9.8,loc='upper left',bbox_to_anchor=(-.01,1.048),handlelength=1.1)
    finish(f,'03_impact','右图按 500 卡工作、200 卡待机、100 卡裸空闲计算。独立基准下 S0 的系数为 −700，关联基准下为 +100。S1 的系数均为 +200。','来源  analysis_sensitivity.csv、analysis_scenarios.csv。若左图 40 kW 持续 8,760 小时，年差为 350.4 MWh。未假定这是项目负荷。',q+p)
def conflict():
    raw=csvindex(get('analysis_parameters.csv'),'parameter_id')
    spec=[('S0','无驻留程序 · 论文图读','E18'),('S0','受控试验 · 默认板','A1_b200_dose_response_bare_idle'),('C-ctx','0 GB 目标 · 默认','A1_b200_dose_response_vram_0gb'),('C-ctx','0 GB 目标 · 禁用提升','A1_b200_dose_response_flag_vram_0gb'),('GAP','执行中间隙 · 论文图读','E19'),('M-post','任务后持模 · 约 600 秒','A4post_P06')]
    f=canvas(4,'B200 的裸空闲读数已相差约 47 W/卡','不同来源、功率策略和软件状态分别保留。横线表示该条件下的观测范围，点表示报告约数或计算均值。',15.4,8.6)
    a=axes(f,[.31,.194,.614,.537],'B200 板级功率   ·   W/卡')
    ys=[0,1,2.3,3.3,4.6,5.9]
    for i,(s,lab,k)in enumerate(spec):
        r=raw[k];y=ys[i];v=float(r['mid_W']);c=teal if s=='S0' else blue if s=='C-ctx' else gold
        if r['low_W']:
            lo,hi=float(r['low_W']),float(r['high_W'])
            a.plot([lo,hi],[y,y],color=c,marker='|',ms=15,mew=1.8,lw=2.8)
        a.scatter([v],[y],s=85,color=c,edgecolors='white',lw=.8,zorder=3,marker='D'if r['grade']=='B'else'o')
        a.text(v-6,y,f'{v:.1f}',ha='right',va='center',fontweight='bold',color=c)
    a.set_yticks(ys+[7.2],[x[0]+'   '+x[1] for x in spec]+['S1   在线服务无请求'])
    a.add_patch(Rectangle((0,6.8),270,.8,fc=light,ec='none',zorder=2));a.text(7,7.2,'缺同状态证据，不采用其他行代填',color=ink,va='center',fontweight='bold')
    a.set_ylim(7.8,-.6);a.set_xlim(0,270);a.set_xticks([0,50,100,150,200,250])
    finish(f,'04_b200','默认板 S0 均值 184.9 W，原始 18 点中位数 181.7 W，最高 233.2 W。首两行差值折合 1,000 卡约 46.9 kW，未证明差异来自单一原因。','来源  Execution.pdf 图 4、Vadari B200 受控试验、MLSys·im。受控范围为单点极值，持模范围为三次全窗均值极值。', [raw[x[2]]for x in spec])

def holdout():
    rows=[t for t in get('analysis_holdouts.csv') if t['study']=='A4_post'and t['holdout']=='product_group']
    stats=[t for t in get('analysis_holdout_summary.csv') if t['study']=='A4_post' and t['holdout']=='product_group']
    names=dict(P06='B200',P04='H200 SXM',P01='H100 SXM',P18='A10',P09='A100 40G',P17='L4',P22='T4')
    f=canvas(5,'同一持模协议下，功率限额比例在 H100 上高估约 90 W/卡','轮流隐藏一个产品组，比较其余型号给出的预测与实测均值。负数为低估，正数为高估。每型号仅 1 张实体卡。',15.8,8.7)
    for j,(m,label) in enumerate([('median','供体功率中位数'),('cap_ratio','按实测功率限额比例'),('pair_slope','两两斜率中位数与截距')]):
        entry=next(t for t in stats if t['method']==m)
        a=axes(f,[.145+j*.285,.211,.24,.489],label)
        col=csvindex([x for x in rows if x['method']==m],'target')
        for y,k in enumerate(names):
            v=float(col[k]['bias_W']);c=teal if v<0 else gold
            a.hlines(y,0,v,lw=8,color=c)
            a.text(v+(9 if v>0 else -9),y,f'{v:+.1f}',ha='left' if v>0 else 'right',va='center',fontsize=10.5,color=c)
        a.axvline(0,lw=1,color=muted);a.set_ylim(6.55,-.58);a.set_xlim(-246,153);a.set_xticks([-200,-100,0,100]);a.set_yticks(range(7),list(names.values()) if j==0 else ['']*7)
        a.set_xlabel('MAE   %.1f W/卡     MAPE   %.1f%%'%(float(entry['MAE_W']),float(entry['MAPE_pct'])),labelpad=8,fontsize=10.6)
    finish(f,'05_holdout','横轴为反推偏差（W/卡）。若 1,000 张同型卡同时处于该状态，同向偏差数值即为 kW。误差差异很大，不能把比例推广到全部型号。','来源  MLSys·im 七型卡任务后持模数据，analysis_holdouts.csv。仅检验同协议下的反推方法，未验证 A800、H800 或 L40 的类比值。',rows)
def policy():
    raw=[r for r in get('audit/transition_points.csv') if r['condition'].startswith('tp4_')]
    lats=get('audit/latency.csv')
    f=canvas(6,'禁用性能提升后，H100 待机功率下降，首个请求可能更慢','左侧为四卡并行服务一次请求后的功率轨迹。右侧为不同实体卡上的单卡延迟复测，每种设置仅一次冷后请求。',16,8.6)
    a=axes(f,[.085,.204,.435,.501],'H100 TP4 逐卡等权平均   ·   W/卡','y')
    pts=[]
    for name,lab,c in [('tp4_baseline','默认',blue),('tp4_flag_on','禁用性能提升',teal)]:
        ss=groups([r for r in raw if r['condition']==name],'device_key')
        grid=np.arange(.5,295.5,.5)
        curves=[]
        for rr in ss.values():
            t=vec(rr,'sec_since_first_record');v=vec(rr,'power_W')
            check(min(t)<=grid[0] and max(t)>=grid[-1] and t==sorted(t))
            curves.append(np.interp(grid,t,v))
        check(len(curves)==4)
        mean=np.mean(curves,axis=0)
        a.plot(grid,mean,color=c,linewidth=1.75,label=lab)
        for t,y in zip(grid,mean):pts.append(dict(panel='TP4',condition=name,interpolated_s=t,mean_W=y,cards=4))
        a.text(298,np.mean(mean[-80:]),f'{np.mean(mean[-80:]):.1f}',fontsize=10.5,va='center',color=c,fontweight='bold')
    a.set_xlabel('起点为该组首个监测点（s）',labelpad=8);a.set_xlim(0,331);a.set_xticks([0,60,120,180,240,295]);a.legend(loc='upper right',frameon=False,ncol=2,fontsize=10.3)
    a.set_ylim(0,320)
    b=axes(f,[.664,.204,.265,.501],'单卡整次请求耗时   ·   ms')
    for i,token in enumerate(['H100','A100']):
        rows=csvindex([l for l in lats if token in l['gpu']],'condition')
        for j,key in enumerate(['first_request_ms','warm_50_median_ms']):
            y=2.6*i+j;v,w=[float(rows[k][key]) for k in ['baseline','flag_on']]
            b.hlines(y,min(w,v),max(w,v),color=muted,lw=2)
            b.scatter([v,w],[y,y],s=[70,42],c=[blue,teal],zorder=3)
            b.text(min(w,v)-21,y,f'{v:.1f}',ha='right',va='center',color=blue,fontweight='bold',fontsize=10)
            b.text(max(w,v)+21,y,f'{w:.1f}',va='center',color=teal,fontweight='bold',fontsize=10)
    b.set_xlim(340,1300);b.set_xticks([400,600,800,1000,1200]);b.set_yticks([0,1,2.6,3.6],['H100   首请求','热态中位','A100   首请求','热态中位']);b.set_ylim(4.3,-.69)
    finish(f,'06_policy','两图蓝色为默认，绿色为设置 CUDA_DISABLE_PERF_BOOST=1。左图按 0.5 秒插值，末端数字为最后 40 秒均值，含过渡的曲线不重计为 S1。','来源  Vadari 原始日志。右图为静置 60 秒后首请求及 50 次热请求中位数。非首 token 延迟，未测尾部风险。',pts+[dict(panel='latency',**r) for r in lats])

def server():
    bases=get('analysis_server_bases.csv')[:4];configs=get('audit/apa_counterfactual.csv')
    f=canvas(7,'同一节点的空闲差额取决于计量端口和装卡条件','左图仅比较各自来源中整机与卡侧的账面关系。右图在同一主机假设下分别加一个选项的填报差额。',16.1,8.6)
    for j,(x,w,data,k1,k2,labels,subtitle,legend,maxx) in enumerate([
        (.176,.335,bases,'GPU_all_W','non_GPU_W',['Perlmutter 1   PM','Perlmutter 2   PM','Vinnana   功率计','KIT   IPMI'],'原文空闲状态 b   ·   W/节点',['GPU 合计','节点减 GPU'],770),
        (.677,.26,configs,'host_W','increment_reported_W',['选配 H100','选配 L40S'],'认证 3722090 配置假设   ·   W/节点',['典型配置','选项差额'],225)]):
        a=axes(f,[x,.223,w,.449],subtitle)
        for i,t in enumerate(data):
            v,z=float(t[k1]),float(t[k2]);y=i
            for k,(base,width,c) in enumerate([(0,v,blue if not j else muted),(v,z,teal if not j else gold)]):
                a.barh(y,width,left=base,height=.56 if not j else .305,color=c,label=legend[k] if not i else '')
                a.text(base+width/2,y,str(round(width,1)),ha='center',va='center',color='white',fontweight='bold',fontsize=10.2 if width/maxx>.09 else 8)
            a.text(v+z+.016*maxx,y,f'{v+z:.1f}',va='center',fontweight='bold',fontsize=11)
        a.set_xlim(0,maxx);a.set_ylim(len(data)-.44,-.94 if not j else -.63);a.set_yticks(range(len(data)),labels);a.legend(loc='upper left',bbox_to_anchor=(-.02,1.055),frameon=False,ncol=2,fontsize=10.5,handlelength=1.1)
    finish(f,'07_server','左图差额可能包含处理器、内存、风扇及不同端口间的损耗。右图未披露选项装卡数，两个假设互斥，均不能作为已验证全卡裸空闲 N0。','来源  Perlmutter 表Ⅱ、Koszczał 表 3、KIT、ENERGY STAR。分项与总量均按原数取整到小数点后一位。',bases+configs)
def engine():
    raw=get('audit/engine_boards.csv');pts=[]
    f=canvas(8,'离线引擎静置约 5 秒，同型卡的功率也有差异','每个点是一张实体卡在 6 个配置、60 次试验中的等配置平均值。各次为单卡部署，不能用卡数推断并行度。',15.9,8.6)
    a=axes(f,[.23,.196,.697,.528],'vLLM 0.6.4.post1   ·   Llama 3.1 8B   ·   W/卡')
    specs=[('gpu-energy-boards','P08',400,'A100 80G    400 W'),('gpu-energy-boards','P01',700,'H100    700 W'),('gpu-energy-boards','P04',700,'H200    700 W'),('gpu-energy','P08',400,'A100 80G    400 W'),('gpu-energy','P08',500,'A100 80G    500 W'),('gpu-energy','P01',700,'H100    700 W')]
    loc=[0,1,2,3.55,4.55,5.55]
    for i,(study,dev,cap,lab) in enumerate(specs):
        rows=[r for r in raw if (r['study'],r['device_id'],float(r['cap_W']))==(study,dev,cap)]
        pts.extend(rows);v=vec(rows,'mean_W');m=st.mean(v);y=loc[i];c=teal if i<3 else blue
        a.hlines(y,min(v),max(v),lw=3,color=c,alpha=.55)
        off=np.linspace(-.115,.115,len(v)) if len(v)>1 else np.zeros(1)
        a.scatter(sorted(v),y+off,s=59,color=c,edgecolors='white',zorder=3)
        a.text(max(v)+2,y,f'{m:.1f}   ({len(v)} 卡)',va='center',color=c,fontweight='bold',fontsize=10)
    a.axhline(2.78,color=muted,lw=.85)
    a.set_xlim(60,175);a.set_xticks(range(60,171,10));a.set_ylim(6.1,-.64);a.set_yticks(loc,[('多板组  'if j<3 else '初始组  ')+s[3] for j,s in enumerate(specs)])
    finish(f,'08_engine','标注按卡均值及卡数，横线为卡均值的最小至最大。初始组两张 A100 的限额不同，同一个合并均值 84.0 W 会掩盖两卡相差 14.1 W。','来源  MLSys·im，audit/engine_boards.csv。标题所指为短窗，不折算到在线服务。限额与实体卡同时改变，差异不能解释为限额的因果效果。',pts)
def response():
    raw=get('audit/context_response.csv')
    f=canvas(9,'建立上下文后的功率变化，远大于继续分配显存的变化','左侧比较同一张卡的裸空闲和已有上下文、目标分配 0 GB 两个时点。右侧把 0 GB 档作为起点放大观察，按各自的分配上限截止。',16,8.6)
    a=axes(f,[.161,.201,.327,.504],'起始功率与跃升   ·   W/卡')
    b=axes(f,[.592,.201,.35,.504],'各档相对 0 GB 的功率差   ·   W/卡','both')
    labels=[]
    for j,((name,),rows) in enumerate(groups(raw,'device').items()):
        x=rows[0];labels.append(name)
        c=[teal,blue,gold,rose][j]
        v,w=float(x['bare_W']),float(x['zero_target_W'])
        a.plot([v,w],[j,j],color=c,lw=2.6);a.scatter([v],[j],s=70,color='white',edgecolors=c,lw=1.8,zorder=3);a.scatter([w],[j],s=61,color=c,zorder=4)
        a.text(v-6,j,f'{v:.1f}',ha='right',va='center',fontsize=10.4)
        a.text(w+6,j,f'{w:.1f}',color=c,va='center',fontsize=10.4,fontweight='bold')
        a.text((v+w)/2,j-.22,f'+{w-v:.1f}',color=c,va='center',ha='center',fontsize=10)
        b.plot(vec(rows,'target_GB'),vec(rows,'difference_from_zero_W'),label=name,color=c,marker=['o','s','^','D'][j],markersize=5,lw=1.9)
    a.set_yticks(range(4),labels);a.set_ylim(3.48,-.66);a.set_xlim(0,275)
    b.set_xticks(range(0,73,8));b.set_ylim(-.38,.94);b.set_xlim(-1,73);b.set_xlabel('合成目标分配量（GB）',labelpad=7)
    b.legend(loc='upper right',frameon=False,ncol=2,fontsize=10,handlelength=1.4);b.axhline(0,color=muted,lw=.85,zorder=0)
    finish(f,'09_context','四个默认条件下，0 GB 至最高档的各档均值极差为 0.11–0.66 W。目标为 0 GB 仍有上下文和运行库占用，空心点才表示未加载。','来源  Vadari 的显存分档实验。每型一张实体卡，顺序测量。未隔离进程、时钟等变化，不能由此推定所有显存负载或真实模型均无影响。',raw)
def run():
    for fn in [coverage,paired_and_post,propagation,conflict,holdout,policy,server,engine,response]:fn()
if __name__=='__main__':run()
