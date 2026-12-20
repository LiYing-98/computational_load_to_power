from fig4a import *
def coverage():
 r=read('parameters/coverage_counts.csv')
 f=frame('01','95 组服务器需求中，仍缺可直接移用的 CPU 封装参数','冻结 104 组 × 7 项，适用 659 项。扩展证据中只有 1 台普通服务器可确认裸空闲，无法匹配目标配置。')
 a=axes(f,[.15,.218,.676,.412],'原目标证据分布    /    项','浅灰为适用但缺少匹配条目，蓝色为已有同类平台线索，斜线为不适用。7 项正式覆盖均为 0。',None)
 labels=['裸空闲 C0','待机 C1','运行 C2','常驻增量 Δ01','请求增量 Δ12','总增量 Δ02','运行调档 Δ22']
 for i,x in enumerate(r):
  n=int(x['applicable']);j=int(x['clues'])
  a.barh(i,n,color='#e2eaf1',height=.67)
  a.barh(i,j,color=blue,height=.67)
  a.barh(i,104-n,left=n,color='#f6f6f6',edgecolor='#c8d2da',hatch='////',height=.67)
  a.text(107,i,f'{j} 条线索   /   {n} 项适用',va='center',fontsize=11.2)
 a.set(xlim=(0,104),yticks=range(7),yticklabels=labels,xticks=[]);a.invert_yaxis()
 note(f,'分母是需求组合。60 个设备入口、67 条参考记录和历史 CPU 配置已合并去重，不能将需求数当成实测主机数。','来源   scope/targets_v1.csv、parameters/coverage.csv。9 组共享、外置或集成设备分列，另有 2 组离线任务不涉及在线就绪状态。')
 export(f,'01_coverage',r)
def model():
 rows=[x for x in read('kestrel/joint_metrics.csv')if x['method']in ('M0','M3')]
 f=frame('05','计划负荷对运行均值的帮助有限，调档误差也未一致下降','同一批 494 个留出运行窗组成 247 对。每种服务模式各 1 台主机、1 次会话。数值越低越好。')
 for i,(key,title) in enumerate([('C2','运行绝对功率'),('dC22','运行档位变化')]):
  a=axes(f,[.095+.47*i,.226,.343,.404],title+'    /    MAE，W/台','同机标定    常量 M0  ▪  计划负荷 M3','x')
  for j,c in enumerate((blue,teal)):
   bar=a.barh(np.arange(3)+.31*(j-.5),[float(x[key+'_MAE_W'])for x in rows[j::2]],height=.272,color=c)
   a.bar_label(bar,fmt='%.3f',padding=5,color=c)
  a.set(xlim=(0,2.25),xticks=[0,.5,1,1.5,2],yticks=range(3),yticklabels=['在线定时','有限请求','离线批量']);a.invert_yaxis()
  if i==0:a.legend(['常量 M0','计划负荷 M3'],frameon=False,ncol=2,loc='lower right',bbox_to_anchor=(1.05,-.23))
  else:a.text(.98,-.184,'每种模式依次有 20、107、120 对',ha='right',transform=a.transAxes,color=muted)
 note(f,'M0 预测调档变化为零。加入计划负荷后，定时、有限、离线的调档 MAE 分别减少 0.008、减少 0.044、增加 0.019 W。','来源   NLR 312 双顶层代理。有限请求按 107 对复算调档 P90，M0 为 1.707 W，M3 为 1.649 W。端点差不能解释停接或卸载。')
 export(f,'05_models',rows)
def scale():
 r=read('results/scenarios_scale.csv')
 f=frame('06','每台同向偏差 10 W，在千台规模上相当于 10 kW','持续 8,760 小时，对应电量偏差 87.6 MWh。四档偏差均为敏感性假设，未计制冷及外部负载。')
 for i,k in enumerate(['kW','MWh']):
  a=axes(f,[.075+.475*i,.239,.37,.393],['总功率偏差    /    kW','持续全年电量偏差    /    MWh'][i],'全部开机，同向误差，不假定相互抵消')
  for j,n in enumerate((100,1000)):
   v=sorted([x for x in r if int(x['nodes'])==n],key=lambda x:float(x['error_per_node_W']))
   b=a.bar(np.arange(4)+.34*(j-.5),[float(x[k])for x in v],color=(blue,gold)[j],width=.31)
   a.bar_label(b,labels=[f'{p.get_height():g}'for p in b],padding=3)
  a.set(ylim=(0,60 if not i else 510),xticks=range(4),xticklabels=['5 W','10 W','20 W','50 W'],xlabel='每台 CPU 功率偏差')
  a.legend(['100 台','1,000 台'],frameon=False,loc='upper left')
 note(f,'若调节前后偏差相同，做差后抵消。若只在调节前偏高 10 W，千台削减量会高估 10 kW，两端偏差反向时可达 20 kW。','来源   results/scenarios_scale.csv。按开机物理节点计数，多任务共享同一节点只计一次基载。')
 export(f,'06_scale',r)
def paired():
 r=read('parameters/blackwell_curve.csv');o=read('parameters/orfeo_serving.csv')
 f=frame('07','同机观测能比较运行档位，改变用卡数还会牵动部署','两台双路 Xeon 各自内部比较。左侧原报双封装平均功率，右侧按每千输出词元能耗与速率折算。')
 a=axes(f,[.078,.236,.372,.39],'8558 × 2    /    固定部署，CPU W/台','双卡 RTX PRO 6000。10 个均值，各含 3 个 300 s 窗。')
 for i,(k,g) in enumerate(groups(r,'deployment_id').items()):
  a.plot(range(5),[float(x['C_W'])for x in g],marker='o',color=[blue,teal][i],lw=2,label=['Qwen · TP2','gpt-oss · TP1'][i])
  for j,z in enumerate(g):a.text(j,float(z['C_W'])+4,z['C_W'][:-2],color=[blue,teal][i],ha='center',fontsize=10)
 a.set(xticks=range(5),xticklabels=['1','2','4','8','16'],xlabel='计划请求率（次/秒，倍数刻度）',ylim=(280,370));a.legend(frameon=False,ncol=2,loc='center',bbox_to_anchor=(.52,.607))
 a=axes(f,[.565,.236,.362,.39],'8480+ × 2    /    不同部署，CPU W/台','八卡 H100。8 个条件估算，竖线仅表示取整范围。')
 for j,x in enumerate(o):
  p=float(x['CPU_est_W']);a.errorbar(j,p,[[p-float(x['CPU_lo_W'])],[float(x['CPU_hi_W'])-p]],capsize=5,color=(blue if j<3 else teal if j<6 else gold),fmt='o',ms=7)
 a.set(xticks=range(8),xticklabels=[x['active']+' 卡'for x in o],ylim=(425,535))
 for pos,t in [(1,'GPT-OSS'),(4,'Llama 4'),(6.5,'Qwen3-VL')]:a.text(pos,525,t,ha='center',size=10)
 for i in (2.5,5.5):a.axvline(i,color=rule)
 a.set_xlabel('参与推理的物理卡数，另有未参与卡')
 note(f,'双卡平台从 4 升至 8 次/秒，两个部署 CPU 均值变化分别为 0 和 28 W。八卡平台的相邻部署差值均未超出取整范围。','来源   arXiv 2609.29707v2 表 III 与 2611.22160 表 VI。坐标按各机读数范围显示，右图没有逐窗重复和置信区间。')
 export(f,'07_paired',[dict(x,measurement='原报'if 'deployment_id'in x else'估算') for x in r+o])
def scatter():
 data=[x for x in read('kestrel/predictions.csv') if x['evaluation_id']=='K_hold_load' and x['model_id']in ('M0','M3')]
 f=frame('08','同机标定后，仍有少数运行窗偏离预测','495 个整档留出窗，每个模式各 1 台主机和 1 次会话。横轴为双顶层 RAPL 实测代理，纵轴为模型预测，均为 W/台。')
 for i,(m,t) in enumerate(zip(['rate','finite','offline'],['在线定时','有限请求','离线批量'])):
  sub=[x for x in data if x['service_mode']==m]
  span=[float(x[k]) for x in sub for k in ('truth_W','prediction_W')]
  lo=math.floor(min(span))-.5;hi=math.ceil(max(span))+.5
  a=axes(f,[.065+i*.316,.222,.25,.436],t+'     /    '+str(len(sub)//2)+' 窗','M0 和 M3 共用留出集','both')
  a.plot([lo,hi],[lo,hi],ls='--',lw=1.4,c=muted,label='y = x')
  for key,c in [('M0',blue),('M3',gold)]:
   g=[x for x in sub if x['model_id']==key];a.scatter([float(x['truth_W'])for x in g],[float(x['prediction_W'])for x in g],marker='o'if key=='M3'else'|',s=31 if key=='M3'else 80,alpha=.72 if i==0 else .5,c=c,label=key)
  a.set(xlim=(lo,hi),ylim=(lo,hi),xlabel='实测代理（W/台）')
  a.set_aspect('equal',adjustable='box')
  if i==0:a.set_ylabel('预测（W/台）')
  a.legend(ncol=1,loc='upper left',frameon=False,fontsize=10)
 note(f,'M0 为同机常量，M3 加入计划负荷。离线有单窗实测代理超过 259 W，常量低估约 10.57 W。各面板量程随本机变化。','来源   NLR 312。K_hold_load 只绘留出窗，标定窗不参与评分。有限模式比成对比较多 1 窗。主机、模式和会话混杂，不能推断异机精度。')
 export(f,'08_holdout',data)
if __name__=='__main__':coverage();model();scale();paired();scatter()
