"""Node 5 figures. Derived, inspectable tables only. No live or random inputs."""
from common5 import *
os.environ['MPLCONFIGDIR']=str(R/'.runtime/fig5')
import matplotlib as mpl
mpl.use('Agg')
from matplotlib import pyplot as plt
from matplotlib import font_manager as fm
from matplotlib.patches import Rectangle
from matplotlib.lines import Line2D
import numpy as np

for p in ('C:/Windows/Fonts/msyh.ttc','C:/Windows/Fonts/msyhbd.ttc'):
 if Path(p).exists():fm.fontManager.addfont(p)
face=next((s for s in ('Microsoft YaHei','Noto Sans CJK SC','Source Han Sans SC','PingFang SC','WenQuanYi Micro Hei')if s in {j.name for j in fm.fontManager.ttflist}),None)
if not face:raise RuntimeError('需中文字体')
ink='#142D43';muted='#4A6174';rule='#D9E3EB'
teal='#007B73';blue='#235AB3';gold='#B65313';purple='#8050A9'
mpl.rcParams.update({'font.family':face,'font.size':11,'axes.unicode_minus':False,'axes.labelcolor':muted,
 'axes.spines.top':False,'axes.spines.right':False,'axes.spines.left':False,'axes.spines.bottom':False,'axes.edgecolor':rule,
 'xtick.color':muted,'ytick.color':muted,'text.color':ink,'axes.titlecolor':ink,
 'svg.fonttype':'path','svg.hashsalt':'node-step5-v1','figure.facecolor':'white','figure.dpi':100})
def frame(num,title,what):
 f=plt.figure(figsize=(15,8.6))
 f.text(.048,.934,'NODE 05    /    '+num,weight='bold',size=11,color=teal)
 f.text(.95,.934,'节点 IT 功率研究     ·     非 GPU 合计与剩余项',ha='right',size=11,color=muted)
 f.add_artist(Line2D([.048,.95],[.911,.911],lw=1,color=rule))
 f.text(.048,.839,title,size=23,weight='bold')
 f.text(.048,.788,what,size=13,color=muted)
 return f
def axes(f,box,t,subtitle,grid='y'):
 x,y,w,h=box
 f.text(x,y+h+.080,t,weight='bold',size=15)
 f.text(x,y+h+.039,subtitle,color=muted,size=11)
 a=f.add_axes(box);a.set_axisbelow(True);a.tick_params(length=0,pad=7)
 if grid:a.grid(axis=grid,color=rule,lw=.9)
 return a
def note(f,t,b):
 f.add_artist(Line2D([.048,.95],[.112,.112],lw=1,color=rule))
 f.text(.048,.069,t,color=ink,size=11.4)
 f.text(.048,.030,b,color=muted,size=10)
def export(f,name,rows):
 out('figures/'+name+'.csv',rows)
 f.savefig(R/f'figures/{name}.svg',metadata={'Date':None})
 f.savefig(R/f'figures/{name}.png',dpi=175)
 f.savefig(R/f'.runtime/fig5/{name}.png',dpi=72)
 plt.close(f)
 print(name,len(rows))
def coverage():
 regs=read('scope/targets_v1.csv')
 fn=R/'parameters/coverage.csv'
 if fn.exists():data=read(fn)
 else:
  data=[dict(mode=m,quantity=q,total=len(rs),applicable=sum(yes(x['applicable'])for x in rs))
        for (m,q),rs in groups(regs,'usage_mode','quantity').items()]
 m={(r['mode'],r['quantity']):r for r in data}
 n=len({x['group_id']for x in regs})
 f=frame('01','预登记需求中，哪些已有线索，哪些能按要求计算',f'每种信息模式纳入 {n} 组需求。各行分母剔除不适用项，单位为需求组。B 包含 CPU，R 另扣全部 CPU 封装。')
 terms=[('0','裸空闲'),('1','服务待机'),('2','推理运行'),('01','加载前后'),('12','待机至运行'),('02','空闲至运行'),('22','两档运行')]
 cols=[('applicable','适用'),('clue','线索'),('calculable','可算'),('formal','正式'),('refused','拒答')]
 for jj,(q,title)in enumerate([('B','非 GPU 合计 B'),('R','剩余项 R')]):
  x=.048+jj*.468
  a=axes(f,[x,.157,.436,.475],title,'P 事前规划     K 独立标定     X 事后诊断',None)
  a.set_xlim(-3.55,15.2);a.set_ylim(7,-.9);a.set_axis_off()
  for c,mode in enumerate(('P','K','X')):
   for k,(name,cap)in enumerate(cols):
    xx=c*5+k
    a.text(xx+.46,-.46,cap,ha='center',va='center',size=9,color=muted)
    for j,(suffix,descr)in enumerate(terms):
     row=m[mode,q+suffix]
     val=row.get(name,'')
     if mode=='P'and k==0:a.text(-3.50,j+.49,q+suffix+'  '+descr,ha='left',va='center',size=9.7,weight='bold')
     if val=='':bg='#F5F7FA';fg=muted;label='—'
     else:
      v=int(float(val));label=str(v)
      bg=('#E6EDF5'if k==0 else'#E9F5F4'if k in (1,2)else'#007B73'if k==3 else'#F7E9DD')if v>0 else'#F5F7FA'
      fg='white'if k==3 and v>0 else(gold if k==4 and v>0 else ink if v else muted)
     a.add_patch(Rectangle((xx,j+.06),.92,.87,color=bg,lw=0))
     a.text(xx+.46,j+.49,label,color=fg,ha='center',va='center',size=10)
   a.text(c*5+2.42,-.89,mode,ha='center',va='bottom',size=11,weight='bold',color=teal)
   if c:a.axvline(c*5-.04,color=rule,lw=1)
 note(f,'同一需求可能同时有资料线索和拒答记录。计量、状态、部署或独立验证缺证时，不能据此承诺规划精度。',
      '底表据 parameters/coverage.csv。0 表示已核无相应组，横线表示未核。各状态与模式反复引用同一组，不能按独立主机累加。'if fn.exists()else'仅展示 scope/targets_v1.csv 的适用组，横线表示待核。')
 export(f,'01_coverage',data)

def states():
 rows=[x for x in read('trace/windows.csv')if x['window_id']in ('T5_LL_pre','T5_LL_run','T5_LL_post')]
 assert len(rows)==3
 f=frame('02','双卡实验台只用一张卡推理，另一张仍消耗约 26 W','同一次 OPT-1.3B 离线运行，按进程显存平台截取中段。墙表只保留最近邻合并值，各项均为事后诊断。')
 labels=['启动前','运行中段','退出后'];idx=np.array([2,1,0])
 a=axes(f,[.095,.235,.444,.387],'双卡合计与非 GPU 分项','墙表功率分解（W / 台）     其中 R 含内存和未拆项','x')
 left=np.zeros(3)
 for k,label,col in [('G0_W','卡 0',blue),('G1_W','卡 1',purple),('C_W','CPU',gold),('R_W','R',teal)]:
  val=np.array([float(r[k])for r in rows])
  a.barh(idx,val,left=left,color=col,height=.55,label=label)
  for i,v in enumerate(val):a.text(left[i]+v/2,idx[i],f'{v:.1f}',color='white',weight='bold',size=10,va='center',ha='center')
  left+=val
 for i,v in enumerate(left):a.text(v+2,idx[i],f'{v:.1f}',weight='bold',size=11,va='center')
 a.set_yticks(idx,labels);a.set_xlim(0,205);a.set_xticks([0,50,100,150,200])
 a.legend(frameon=False,ncol=4,loc='upper left',bbox_to_anchor=(-.02,-.105),fontsize=10.2)
 b=axes(f,[.633,.235,.305,.387],'从启动前到运行中段','中段减启动前（W / 台）     同一次运行的端点差','x')
 delta=[float(rows[1][k+'_W'])-float(rows[0][k+'_W'])for k in ['N','G','B','C','R']]
 yy=np.arange(4,-1,-1)
 b.barh(yy,delta,color=[ink,blue,teal,gold,purple],height=.55)
 for y,v in zip(yy,delta):b.text(v+1,y,f'{v:+.2f}',va='center',size=11,weight='bold')
 b.set_yticks(yy,['墙表 N','全卡 G','合计 B','封装 C','余项 R']);b.set_xlim(0,61)
 b.text(0,-.20,'各项有包含关系，不能将五根柱相加。',transform=b.transAxes,color=muted,fontsize=10)
 note(f,'若只扣参与卡，运行中段的 B 会高估 26.08 W。启动前与退出后缺就绪和队列记录，无法认定为服务待机。',
      '来源  Team37 公开合并记录，单台实验设备。三段为 5–25、65–140、155–175 秒。物理卡号、供电范围和原始同步未核，仅作代理。')
 export(f,'02_states',rows)

def levels():
 rows=read('evidence/bw_windows.csv')
 f=frame('03','同机两种部署，非 GPU 合计随请求率的变化方向不同','两张实装 RTX PRO 6000 Blackwell 均计入 GPU 功率。Qwen3.8-27B 用两卡，gpt-oss-20b 用一卡。')
 for j,(q,title,lo,hi)in enumerate([('B','非 GPU 合计 B',505,645),('R','扣除 CPU 封装后的剩余项 R',205,287)]):
  a=axes(f,[.082+j*.468,.232,.387,.383],title,'原报均值相减（W / 台）     纵轴局部放大')
  for dp,name,c,dy,m in [('BWQ','Qwen3.8-27B',teal,8,'o'),('BWG','gpt-oss-20b',blue,-16,'s')]:
   r=sorted([x for x in rows if x['deployment_id']==dp],key=lambda v:float(v['plan_req_s']))
   y=[float(x[q+'_W'])for x in r];x=np.arange(len(r))
   a.plot(x,y,color=c,lw=2.3,marker=m,markersize=7,markeredgewidth=1,markeredgecolor='white',label=name)
   for k,v in enumerate(y):a.annotate(f'{v:.0f}',(k,v),xytext=(0,dy),textcoords='offset points',ha='center',weight='bold',color=c,size=11)
  a.set_xticks(x,[z['plan_req_s']for z in r]);a.set_xlim(-.25,4.25);a.set_ylim(lo,hi)
  a.set_xlabel('计划请求率（请求 / 秒，逐档翻倍）',labelpad=8)
  a.legend(frameon=False,loc='upper center',ncol=2,bbox_to_anchor=(.5,1.01),fontsize=10.3)
 note(f,'从 8 到 16 请求 / 秒，Qwen 的 B 下降 18 W，gpt-oss 上升 32 W。部署同时改变了模型与参与卡数，不能归因于单一因素。',
      '来源  Blackwell 论文 v2 表 III，共 1 台、10 个原报均值。每档三次各 300 秒，逐次值未公开。连接线仅标示档序。')
 export(f,'03_levels',rows)

def variation():
 repeat=[r for r in read('orfeo/summary.csv')if r['mask']=='NGC'and r['host'].startswith('dgx')and r['width']in ('60','900')]
 dyn=read('evidence/bw_pairs.csv')
 f=frame('04','跨窗波动与相邻档位差回答不同问题','左图同一主机的窗口随时间变化，右图比较同一部署的两个计划档位。两侧来源独立，不能用左图替代右图的重复误差。')
 a=axes(f,[.08,.239,.386,.381],'ORFEO 观测窗内的 R 波动','日内窗口均值的样本标准差（W / 台）     作业未知')
 for i,(sec,name,c)in enumerate([('60','1 分钟',teal),('900','15 分钟',blue)]):
  rr=sorted([r for r in repeat if r['width']==sec],key=lambda r:r['host']);x=np.arange(len(rr))+(i-.5)*.33
  y=[float(r['sd'])for r in rr]
  a.bar(x,y,.29,color=c,label=name)
  for u,v in zip(x,y):a.text(u,v+1,f'{v:.1f}',ha='center',weight='bold',size=11,color=c)
 a.set_xticks(np.arange(len(rr)),[r['host']for r in rr]);a.set_ylim(0,49);a.legend(frameon=False,loc='upper right',ncol=2)
 a.text(0,-.215,'每台可用 102–120 个 1 分钟窗、7–8 个 15 分钟窗。',transform=a.transAxes,color=muted,fontsize=10)
 b=axes(f,[.556,.239,.386,.381],'Blackwell 原报相邻档的 R 变化','高请求率减低请求率（W / 台）     端点比较')
 for i,(dep,name,c)in enumerate([('BWQ','Qwen3.8-27B',teal),('BWG','gpt-oss-20b',blue)]):
  rr=sorted([r for r in dyn if r['deployment_id']==dep],key=lambda r:float(r['from_rate']))
  x=np.arange(len(rr))+(i-.5)*.33;y=[float(r['deltaR_W'])for r in rr]
  b.bar(x,y,.29,color=c,label=name)
  for u,v in zip(x,y):b.text(u,v+(1 if v>=0 else -1),f'{v:+.0f}',va='bottom'if v>=0 else'top',ha='center',weight='bold',size=11,color=c)
 b.set_ylim(-19,41);b.axhline(0,color=ink,lw=1)
 b.set_xticks(np.arange(len(rr)),[r['from_rate']+'→'+r['to_rate']for r in rr]);b.set_xlabel('计划请求率变化（请求 / 秒）',labelpad=9)
 b.legend(frameon=False,loc='upper left',ncol=2,fontsize=10.3)
 note(f,'右图最大相邻差为 +31 W。没有同档逐次值、同步原始记录和响应过程，无法判定变化是否超过重复波动，或能否按时兑现。',
      '来源  ORFEO 3 月 2 日遥测，按 N、G、C 交集积分。Blackwell v2 表 III 共 8 对，整数舍入可使每个 R 差变化至多 3 W。')
 export(f,'04_variation',[dict(panel='ORFEO',**r)for r in repeat]+[dict(panel='Blackwell',**r)for r in dyn])

def routes():
 rows=[r for r in read('validation/bw_metrics.csv')if r['deployment_id']=='ALL']
 f=frame('05','同一批留出档位上，拆分计算未显示稳定优势','直接预测 B 与分别预测 C、R 后相加使用相同测试样本。下图展示 Blackwell 同机两部署的平均绝对误差，数值越小越好。')
 plan=[('B_mean','B 均值'),('CR_mean','C、R 均值'),('B_median','B 中位数'),('CR_median','C、R 中位数'),
       ('B_linear','B 线性'),('CR_linear','C、R 线性'),('B_log','B 对数'),('CR_log','C、R 对数'),
       ('Clog_Rmean','C 对数 + R 均值'),('Cmean_Rlog','C 均值 + R 对数')]
 for j,(r,title,sub)in enumerate([('level','运行值留出','留一档，合计 10 个均值'),('adjacent','相邻变化留出','同时留两端，合计 8 对')]):
  a=axes(f,[.136+.463*j,.181,.342,.435],title,'MAE（W / 台）     '+sub,'x')
  ss={q['model_id']:q for q in rows if q['regime']==r}
  ypos=np.arange(len(plan))[::-1]
  for k,(model,desc)in enumerate(plan):
   v=float(ss[model]['MAE_W']);c=teal if ss[model]['route']=='direct'else blue
   a.barh(ypos[k],v,.63,color=c);a.text(v+.4,ypos[k],f'{v:.2f}',va='center',size=10.7,color=c,weight='bold')
  a.set_xlim(0,27);a.set_xticks([0,5,10,15,20,25]);a.set_ylim(-.55,9.55)
  a.set_yticks(ypos,[d for _,d in plan],fontsize=10.1)
  for tick,(k,_)in zip(a.get_yticklabels(),plan):tick.set_color(teal if k.startswith('B_')else blue)
 f.text(.774,.697,'■  直接法',color=teal,weight='bold',size=11)
 f.text(.866,.697,'■  分项法',color=blue,weight='bold',size=11)
 note(f,'同一设计的均值和线性拟合满足加法恒等。原尺度线性法在运行值上误差较小，在相邻变化上误差较大。',
      '来源  validation/bw_metrics.csv。对数指请求率取对数。1 台、2 个部署，原报均值反复跨折使用，仅作已见文献诊断。')
 export(f,'05_routes',rows)

def scale():
 pairs=read('evidence/bw_pairs.csv')
 f=frame('06','每台同向偏差 10 W，千台持续一年相差 87.6 MWh','左图把原报的非 GPU 档位差等比例放大。右图固定单台偏差，比较同时开机 100 台与 1,000 台的影响。')
 a=axes(f,[.086,.223,.392,.395],'若把 B 固定，千台漏计的负荷变化','高档减低档的非 GPU 差额（kW）     保留方向')
 rows=[]
 for i,(dep,name,c)in enumerate([('BWQ','Qwen3.8-27B',teal),('BWG','gpt-oss-20b',blue)]):
  rr=sorted([r for r in pairs if r['deployment_id']==dep],key=lambda r:float(r['from_rate']))
  yy=[float(r['deltaB_W'])for r in rr]
  for r,y in zip(rr,yy):
   rows.append(dict(panel='endpoint',source=r['pair_id'],nodes=1000,single_W=y,delta_kW=y*1000/1000))
  x=np.arange(len(rr))+(i-.5)*.33;a.bar(x,yy,.29,color=c,label=name)
  for u,v in zip(x,yy):a.text(u,v+(1 if v>=0 else -1),f'{v:+.0f}',va='bottom'if v>=0 else'top',ha='center',weight='bold',size=11,color=c)
 a.set_xticks(np.arange(len(rr)),[r['from_rate']+'→'+r['to_rate']for r in rr]);a.set_xlabel('计划请求率变化（请求 / 秒）',labelpad=8)
 a.axhline(0,color=ink,lw=1);a.set_ylim(-27,44);a.legend(frameon=False,loc='upper left',ncol=2,fontsize=10)
 b=axes(f,[.607,.223,.321,.395],'系统偏差及其对削减量的影响','节点功率或削减量偏差（kW）     显式情景','x')
 scenarios=[('绝对功率',10,None),('两端同偏',10,10),('两端反偏',10,-10)]
 for i,(n,c)in enumerate([(100,teal),(1000,blue)]):
  pos=np.arange(3)[::-1]+(.5-i)*.31
  for y,(nm,start,end)in zip(pos,scenarios):
   err=start if end is None else start-end
   value=n*err/1000
   b.barh(y,value,.26,color=c,label=f'{n:,} 台'if nm=='绝对功率'else None)
   b.text(value+.4,y,f'{value:g}',color=c,va='center',weight='bold')
   rows.append(dict(panel='scenario',source=nm,nodes=n,before_W=start,after_W=end,single_W=err,delta_kW=value,annual_MWh=value*8760/1000 if end is None else''))
 b.set_yticks([2,1,0],[x[0]for x in scenarios]);b.set_xlim(0,23);b.set_ylim(-.45,2.63);b.legend(loc='upper right',frameon=False,ncol=2,fontsize=10.4)
 b.text(0,-.18,'削减偏差 = 调节前偏差 − 调节后偏差',transform=b.transAxes,color=muted,fontsize=10.5)
 note(f,'两端同为 +10 W 时，削减量偏差抵消。调节前 +10 W、调节后 −10 W 时，千台削减量会被高估 20 kW。',
      '来源  Blackwell v2 表 III 端点差与假设情景。按开机台数线性折算，年电量只对持续 8,760 小时的绝对偏差计算。')
 export(f,'06_scale',rows)


def repeats():
 rows=[]
 for r in read('extra/pairs.csv'):
  if not r.get('B_inside_observed_range_or_lag'):continue
  assert r['source_id']=='J3' and yes(r['passed95']) and float(r['fixed_min_coverage'])>=.95
  z={k:r[k]for k in ['pair_id','model','prompt','rep','shared_baseline_id','from_window','to_window','min_coverage','fixed_min_coverage','unit','boundary']}
  for k in ('B','R_proxy'):
   z[k+'_range_W']=float(r[k+'_range95_W'])
   z[k+'_lag_span_W']=float(r[k+'_align_span_W'])
   z[k+'_max_W']=max(z[k+'_range_W'],z[k+'_lag_span_W'])
   z[k+'_delta_W']=float(r['delta'+k+'_W'])
   z[k+'_abs_delta_W']=abs(z[k+'_delta_W'])
   z[k+'_within']=z[k+'_abs_delta_W']<=z[k+'_max_W']
   assert z[k+'_within']==yes(r[k+'_inside_observed_range_or_lag'])
  rows.append(z)
 assert len(rows)==75 and len({r['shared_baseline_id']for r in rows})==4
 f=frame('07','同一台桌面机上，部分短任务变化落在重复或校时波动范围内','J3 的 75 对短任务与预热静置记录共用 4 个基线。横轴取三次重复极差与时标偏移试验跨度中的较大值。')
 for j,(k,label)in enumerate([('B','墙表减 GPU 的差额 B'),('R_proxy','再扣软件封装读数的 R 代理')]):
  within=sum(r[k+'_within']for r in rows)
  a=axes(f,[.085+.472*j,.245,.377,.365],label,f'有 {within} / {len(rows)} 对变化未超过横轴所示波动范围')
  a.fill_between([0,50],[0,50],0,color='#FFF1E5',zorder=0)
  a.plot([0,50],[0,50],color=muted,ls='--',lw=1.35,zorder=1)
  for flag,col,pos in [(False,teal,'超过'),(True,gold,'未超过')]:
   sub=[r for r in rows if r[k+'_within']==flag]
   a.scatter([r[k+'_max_W']for r in sub],[r[k+'_abs_delta_W']for r in sub],color=col,edgecolor='white',linewidth=.7,s=47,alpha=.85,zorder=2,label=pos)
  a.set_xlim(0,50);a.set_ylim(0,120);a.set_xlabel('重复极差与校时跨度的较大值（W）',labelpad=8)
  a.set_ylabel('任务与静置的绝对差（W）',labelpad=8)
  a.legend(loc='upper right',ncol=2,frameon=False)
 note(f,'虚线两侧只区分相对大小。生成长度与热历史也可能改变读数，超过该范围不能直接证明真实方向或统计显著性。',
      '来源  extra/pairs.csv。同模型与提示保留三次重复，前置基线及各延迟条件须通过 95% 覆盖检查。仅限桌面方法对照。')
 export(f,'07_repeats',rows)


def scatter():
 f=frame('08','直接线性法在高档外推时出现单点大误差','双卡 Blackwell  ·  横轴为原报整机减全卡，纵轴为训练折拟合值或完整留出档预测值。两轴比例一致。')
 rows=[]
 for j,(file,key) in enumerate([('bw_development','development'),('bw_predictions','holdout')]):
  v=[x for x in read('validation/'+file+'.csv') if x['regime']=='level'and x['model_id']=='B_linear']
  assert len(v)==(40 if j==0 else 10) and all((r['sample_id']in r['train_keys'].split())==(j==0)for r in v)
  rows.extend(v);a=axes(f,[.09+.475*j,.218,.331,.432],['开发折内拟合','每次留出一个完整档位'][j],['40 个折内点，10 条均值反复使用','10 个留出点，MAE 14.19 W'][j],'both')
  a.set(xlim=(510,665),ylim=(510,665),xlabel='原报差额 B（W）',ylabel='估计 B（W）');a.set_aspect('equal');a.set_xticks(range(520,661,20));a.set_yticks(range(520,661,20))
  a.plot([510,665],[510,665],ls='--',lw=1.4,color=muted,label='y = x')
  for dep,c,m,nm in [('BWG',blue,'o','gpt-oss-20b'),('BWQ',teal,'D','Qwen3.8-27B')]:
   g=[r for r in v if r['deployment_id']==dep]
   a.scatter([float(r['observed_W']) for r in g],[float(r['predicted_W'])for r in g],s=62,marker=m,c=c,alpha=.85,edgecolors='white',linewidths=.6,label=nm,zorder=3)
  a.legend(loc='lower right',frameon=False,fontsize=9.5)
  if j==1:a.annotate('Qwen 16 请求/秒\n高估 48.52 W',xy=(601,649.52),xytext=(515,642),fontsize=10.5,arrowprops={'arrowstyle':'->','color':teal},color=teal)
 note(f,'原报 10 个均值来自一台服务器。模型只用计划请求率，按部署拟合含截距直线。开发与留出不得合并计算样本量。','来源  validation/bw_development.csv 与 bw_predictions.csv。虚线为原报差额与模型估计相等的位置。仅作 X 层诊断。')
 export(f,'08_scatter',rows)
if __name__=='__main__':
 for fn in [coverage,states,levels,variation,routes,scale,repeats,scatter]:fn()
