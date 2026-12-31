"""Generate the Chinese study, chart source and vector PDF from sealed receipts."""
from pathlib import Path
import csv,math,json,sys,textwrap,os,statistics
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics as pm
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
import pypdfium2 as pdfium
from PIL import Image
D=Path(__file__).resolve().parent;N=D.parent;A=N/'audit';R=N/'results'
def read(p):return json.loads(p.read_bytes())
def row(c,t='compat750'):return read(R/c/t/'summary.json')
def csvout(name,data):
    with (D/name).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,list(data[0]));w.writeheader();w.writerows(data)
def values(c):return row(c),row(c,'rated')
def pct(c):
    x,y=values(c);return 100*(y['center_kWh']/x['center_kWh']-1)
def diff(c,k):
    x,y=values(c);return y[k]-x[k]
def expo(c):
    v=read(R/c/'compat750/training.json')['statistics'];return 100*v['N>64']['card_s']/v['all']['card_s']
def allrows():
    rows=[]
    for p in sorted(R.glob('*/*/summary.json')):
        s=read(p);k=p.parent.parent.name
        e=read(p.parent/'training.json')['statistics']
        rows.append(dict(case=k,track=p.parent.name,**{name:s[name] for name in ['run_id','start','end','hours','limit_origin','limit_W','infer_gpu_kWh','train_gpu_kWh','cpu_split_kWh','residual_split_kWh','bare_kWh','whole_kWh','server_kWh','shared_kWh','it_kWh','cooling_kWh','aux_kWh','loss_kWh','center_kWh','peak_15m_kW','peak_15m_at','peak_15m_ties','pue','load_factor','unmet_s','shortfall_kWh','out_band_s']},over64_pct=100*e['N>64']['card_s']/e['all']['card_s'],infer_hit_h=s['infer_capped_s']/3600,train_hit_h=s['train_capped_s']/3600,clipped_kWh=sum(s[b+'_pre_kWh']-s[b+'_gpu_kWh'] for b in ('infer','train'))))
    assert len(rows)==16
    csvout('data.csv',rows)
    csvout('changes.csv',[dict(case=c,metric=k,original=x[k],rated=y[k],change=y[k]-x[k]) for c in 'ABCD' for x,y in [values(c)] for k in ('infer_gpu_kWh','train_gpu_kWh','cpu_split_kWh','residual_split_kWh','server_kWh','cooling_kWh','loss_kWh','center_kWh','pue','load_factor','peak_15m_kW','unmet_s')])
allrows()
a=read(N/'acceptance.json')
assert a['status']=='PASS'
q=a['scores'];index=read(A/'parameter_index.json')
days=read(A/'restart.json')
checks=[read(p) for p in sorted(A.glob('independent_*.json'))]
timings=[read(p) for p in R.glob('*/*/timing_*.json')]
assert len(checks)==16 and len(timings)==22
F='C:/Windows/Fonts/'
for k,n in [('c','msyh.ttc'),('b','msyhbd.ttc')]:pm.registerFont(TTFont(k,F+n,subfontIndex=0))
W,H=A4;navy='#13314B';green='#007D76';amber='#B35822';gray='#486078';pale='#E9F3F4'
target=D/'JointPower_step2_revision.pdf'
pdf=canvas.Canvas(str(target),pagesize=A4);pdf.setTitle('联合功率预测专项修订｜情景配置、分项计量与年度复核')
md=['# 联合功率预测专项修订','算电协同研究 · JointPower Step2 · 合成规划情景 · 提交科研复审，未冻结','']
number=0;charts=[]
def text(x,y,t,size=10,f='c',col=navy,right=False):
    pdf.setFont(f,size);pdf.setFillColor(HexColor(col));fn=pdf.drawRightString if right else pdf.drawString
    fn(x,H-y,str(t))
def rect(x,y,w,h,color):pdf.setFillColor(HexColor(color));pdf.rect(x,H-y-h,w,h,fill=1,stroke=0)
def page(title,lead):
    global number,y
    if number:
        assert y<793,(number,y)
        pdf.showPage()
    number+=1
    rect(0,0,W,6,green);text(40,40,'算电协同研究     /     JOINTPOWER     ·     STEP 2',10,'b',green)
    text(W-40,40,'专项修订     /     科研复审稿',10,'c',gray,True)
    text(40,90,title,22,'b');text(40,119,lead,11,'c',green)
    rect(40,137,W-80,1,'#BDCFD6')
    text(40,813,'2026.12.31     /     合成规划情景     ·     未冻结     ·     无现场精度结论',9,'c',gray)
    text(W-40,813,f'{number:02d}',11,'b',green,True)
    y=158
    md.extend(['## '+title,lead,''])
def para(s):
    global y
    md.extend([s,'']);line=''
    for ch in s:
        if pm.stringWidth(line+ch,'c',11.4)>W-85 and ch not in '，。；、）':
            text(40,y+11,line,11.4);y+=20;line=''
        line+=ch
    if line:text(40,y+11,line,11.4);y+=20
    y+=11
def h(s):
    global y
    y+=7;text(40,y+11,s,13,'b',green);y+=25;md.extend(['### '+s,''])
def table(header,rows,ws=None):
    global y
    data=[header]+[[str(x) for x in r] for r in rows]
    md.append('| '+' | '.join(header)+' |');md.append('|'+'---|'*len(header))
    for r in data[1:]:md.append('| '+' | '.join(r)+' |')
    md.append('')
    if not ws:ws=[max(pm.stringWidth(r[i],'c',9.2) for r in data)+18 for i in range(len(header))]
    ws=[(W-80)*u/sum(ws) for u in ws]
    for j,r in enumerate(data):
        rect(40,y,W-80,24,navy if not j else pale if j%2 else '#F5F8FA')
        x=40
        for i,v in enumerate(r):
            sz=min(9.4,(ws[i]-10)/max(.01,pm.stringWidth(v,'c',1)))
            assert sz>=7.2,(number,v,sz)
            text(x+5 if i==0 else x+ws[i]-5,y+16,v,sz,'c','#FFFFFF' if not j else navy,i>0)
            x+=ws[i]
        y+=24
    y+=15
def bars(title,labels,nums,fmt):
    global y
    start=y
    text(40,y+13,title,11,'b');y+=32
    xmin=min(0,min(nums));xmax=max(nums);w=302;zero=134+w*(-xmin)/(xmax-xmin)
    for lab,v in zip(labels,nums):
        width=abs(v)*w/(xmax-xmin)
        text(42,y+11,lab,9.6);rect(134,y,302,13,'#EDF2F6')
        rect(zero-width if v<0 else zero,y,width,13,green if v>=0 else amber)
        rect(zero,y-2,.75,17,gray);text(W-42,y+11,fmt(v),9.5,'b',navy,True);y+=23
    text(40,y+9,'数据来源    results 各轨汇总及 reports/data.csv',8.5,'c',gray)
    y+=23;charts.append((number,start,y));md.extend([f'![{title}](fig{number:02}.png)',''])
page('单卡限值如何影响全中心用电','四套业务共 16 条实算轨迹。运行安排与用电边界保持不变。')
para('同为 B200，放宽单卡限值的影响取决于单卡限功前的功率与任务暴露时长。A 全年没有卡触及 750 W，显式限功与额定回退给出相同电量。B 的少量推理卡被截顶，放宽后入口增加 171.261 kWh。C、D 的卡组与负荷不同，短窗差额更大。')
table(['场景','计算期','750 W 入口 kWh','额定入口 kWh','变化 %'],[[c,str(row(c)['hours'])+' h',f"{row(c)['center_kWh']:,.3f}",f"{row(c,'rated')['center_kWh']:,.3f}",f'{pct(c):+.5f}'] for c in 'ABCD'])
bars('图 1    取消显式限值后，入口电量相对 750 W 的变化',['A  平年','B  闰年','C  跨日','D  自定义'],[pct(c) for c in 'ABCD'],lambda x:f'{x:+.5f} %')
para('本轮使用续7已安排的实际执行时段，未改变作业完成时间，也未模拟限功引起的性能反馈。表中增量不代表现场能效、限电收益或节电潜力。C 和 D 的 72 小时不外推到全年。')
para(f"验收覆盖 {a['J']} 项 J、{a['R']} 项 R。按唯一用例统计，{q['passed']:,} 项通过，其中 {q['expected_rejections']:,} 项按预期拒绝。受保护基线与原专业模型另做摘要比对，最终归档回读结果见 review/receipt.json。")
page('从业务事实到中心入口','同一作业、实例或物理设备只在各自计量边界计一次。')
h('业务与专业模型')
para('输入为 Workload/step2 的 JP-annual-1.0 业务事实，按北京时间整秒、左闭右开推进。共享组先对同基准的在线和批量执行比例做十进制相加，再使用 S8R2.1 的 L 层总参考功率与 raw_ratio_v2 的 B 层比值。精确满载衔接到 1，中间点不人为裁剪或单调化。')
para('以实例卡数平均分解限前功率，每张卡按实际限值或其额定功率截顶后相加。CPU 与 Residual 各按运行主机计一次。活动机剩余卡与整机空闲、备用和断电状态互斥。机内供电与风扇不在外部重算。')
para('训练用 S01 F 全程单卡均值和 C0 主机代理，依目标与源额定值选择 keep 或 ratio。超出表界只借档，不缩减实际卡数。训练暂借同型推理 R，CPU 边界不同，不能视为整机交流实测标定。')
h('分项电量与统计')
para('服务器加机外共享构成 IT。中心入口同时按分项相加、双支路效率两种口径复算。每段入口电量等于 IT 电量除以 IT 效率，加上制冷与辅助电量之和除以设施效率。照明用电和室内显热分别进入电表和热方程。')
para('整期 PUE 取同期入口电量与 IT 电量之比。负荷率取平均入口功率除以完整刻钟峰值。并列峰按未舍入的数值识别。时标、计数和身份精确匹配，电量和功率容差取 10⁻⁶ 与相对 10⁻⁹ 较大者，比例使用 10⁻¹⁰。')
para('核查入口见 src/bridge.py、engine.py、windows.py，逐事件复核见 verify.py。各级窗口保留实际秒数和源业务版本。')
page('可改的参数与必须锁定的条件','输入路径、原值、采用值和真实消费者分别记录。')
para(f"14 份旧配置的 763 个叶路径包含场景与推理 164、主机 148、站点 440、全局设置 11。现有 {len(index)} 组语义记录，对应 {sum(len(x['after']) for x in index):,} 个配置路径。字段数会随模板重复出现，不能据此推断专业模型覆盖。")
table(['对象','可设置或推导','固定或拒绝'],[
['硬件','实际限值、额定值、各状态功率','年度不接逐卡向量、异构混排'],
['推理','组级 L/B、档案特征和有据精度','未知选择、双写冲突、错层'],
['训练','GPU 与 CPU 独立迁移','不改 N、作业时长或独立 Rp'],
['设施','几何、设备、初态、策略、效率','不接年度动作流与未来换天气'],
['试验','显式 low 或 high 和设计文件','常规运行隔离全局试验倍率']])
para('逐项规则见 audit/parameter_index.csv 和 contracts。每条轨迹以 effective.json 记录原值、用户输入、采用值、作用范围和证据位置。部署投影与派生链见 selection.json.gz，单卡限前后见 inference.csv.gz 和 training.json。')
h('授权、代理和条件触发')
para('P0399 并发从 128 改成 64 后，三个共用组的每卡并发从 64 降为 32，半载 B3 比值由 0.960649637 变为 0.959927975。原行仍登记 128。只覆盖一组时使用独立档案引用，避免污染其他组。')
para('Qwen3-14B 精度推导须满足固定版本、来源证据和明确授权。36 对组合各做五个合法点，另测 72 个越界请求。原档静态可选 A/B 各 30 对、C/D 各 15 对，不能据全信息样本的 36 对实调替代。')
para('旧运行入口会对精度直接取值，新入口先做有据推导。对只校验、不参与步进或未接入的字段单列说明。两轮审查的 17 个问题索引、处理结论和专业责任见 reports/issues.md。')
page('小场景的因果对照','C 业务期初。除标出的条件外，主机、排程与气象一致。')
user=read(A/'core/user.json')
table(['改动','服务器 kW','触限卡','共享 kW','入口 kW'],[[title,f"{user[k]['server']:.6f}",str(int(user[k]['hits'])),f"{user[k]['shared']:.5f}",f"{user[k]['center']:.6f}"] for title,k in [('显式 750 W','reference'),('显式 650 W','limit'),('省略限值','omit'),('R 增加 100 W','R'),('室温调至 25 ℃','initial'),('网络设备增至两台','network'),('两支路效率调低','eff'),('多因素组合','combined')]])
para('C 首窗 8 张推理卡和 5 张训练卡在 650 W 下同时触限，服务器侧减少 1.300 kW。省略、显式空值、显式填 1,000 W 三者结果相同，来源分别为 omitted、null 和 explicit。')
para('组合试验将目标 CPU 每路额定改为 300 W，GPU 和 CPU 都保持源值。训练卡单卡低于 650 W，只剩 8 张推理卡受限。初次测试把训练卡也按限值计，修正独立预期后用同配置重跑，切点恢复与换名换目录整算一致。')
para('推理 R 提高 100 W 时，两台推理机和两台训练机各类合计增加 200 W，服务器增加 400 W。入口还计制冷和供配电响应。只改 CPU 型号不重估非 GPU 功率。改目标 TDP 不会无依据改写推理代理。')
para('用户样例在 configs/研究园区.json。原参照和单因素证据见 audit/core/user.json，主机分项与迁移见 audit/host/check.json。')
page('兼容与额定回退的逐项差异','同业务比较。A 和 B 的配置及规模不同，不能相减解释年份效应。')
table(['场景及限值','15 分钟峰值 kW','PUE','负荷率 %','不足秒'],[[c+'  '+label,f"{s['peak_15m_kW']:,.4f}",f"{s['pue']:.7f}",f"{100*s['load_factor']:.4f}",f"{s['unmet_s']:.0f}"] for c in 'ABCD' for label,s in zip(['750 W','额定'],values(c))])
h('相对 750 W 的分项增量，单位 kWh')
table(['算例','推理 GPU','训练 GPU','制冷','外部损耗','入口'],[[c]+[f'{diff(c,k):+.4f}' for k in ['infer_gpu_kWh','train_gpu_kWh','cooling_kWh','loss_kWh','center_kWh']] for c in 'ABCD'])
para('两条路径采用同一设备额定、CPU、Residual、共享设备与气象，故四个算例 CPU 和 Residual 增量均为零。A 峰值首次出现在 7 月 29 日 14:45，B 首峰出现在 7 月 28 日 14:00，B 并列四个刻钟。B 触限时段的推理用电上升，但未抬升全年峰值。')
para('C 的推理与训练卡同时受限。D 的增量来自推理及设施响应。对这些档案，解除 750 W 截顶后限前值均低于 1,000 W。完整功率、触限卡时及截去电量见 data.csv，分项变化见 changes.csv。')
para('限前单卡最大值按各场景分别核算。推理与训练两类依次为 '+ '，'.join(f"{c} {v['infer']:.2f} 与 {v['train']:.2f} W" for c in 'ABCD' for v in [read(A/f'independent_{c}_compat750.json')['maximum_W']])+'。这些数值解释了 A 没有触限、B 只有推理受影响以及 C 的双侧响应。')
page('超档训练的敏感性','只对真实 N 超过 64 且借上界的作业，在迁移后、截顶前施加倍率。')
para(f"A、B 的超档训练卡时占比分别为 {expo('A'):.4f}%、{expo('B'):.4f}%。高暴露意味着借档假设对年度入口有实质影响。扰动幅度用于量级检验，没有赋予置信水平。")
table(['情景','入口 GWh','峰值 kW','训练 GPU GWh','不足秒'],[[c+'  '+label,f"{s['center_kWh']/1e6:.6f}",f"{s['peak_15m_kW']:,.3f}",f"{s['train_gpu_kWh']/1e6:.6f}",str(int(s['unmet_s']))] for c in 'AB' for label,v in [('低','stress_low750'),('基准','compat750'),('高','stress_high750')] for s in [row(c,v)]])
bars('图 2    超档倍率对全年入口电量的相对影响',['A  0.90','A  1.10','B  0.90','B  1.10'],[100*(row(c,v)['center_kWh']/row(c)['center_kWh']-1) for c in 'AB' for v in ('stress_low750','stress_high750')],lambda x:f'{x:+.3f} %')
para('超档基准约 714.991 W/卡。上调 10% 后超过 750 W，实际增幅被压缩。下调侧没有同样的保护，因而入口上下不对称。B 训练占比较高，相同倍率作用到入口的幅度更大。')
para('常规情景不读取压力文件。删除、破坏或写入 base、restart、改 high 的五组试验均比较首次运行和恢复。完整对照见 audit/effects。')
page('缺项后，电表还能说明什么','C 首小时的分项传播。已知电量只汇总可核定部分。')
m=read(A/'partial_windows.json')['cases']
table(['条件','已知 IT kWh','IT 完整秒','入口有效秒','已知入口 kWh'],[[label,f"{v['known_it_kWh']:.6f}",str(int(v['it_valid_s'])),f"{v['center_valid_s']:.3f}",f"{v['known_center_kWh']:.6f}"] for label,k in [('原配置','control'),('网络台数未知','unknown_count'),('网络零台','zero_count'),('后半小时缺失','mixed'),('网络未知且辅助零','aux_zero'),('辅助未知','aux_unknown'),('热有效前缀','thermal_prefix')] for v in [m[k]['hour']]])
para('网络台数未知时，服务器仍可计 11.600230 kWh，其他机外设备 0.696600 kWh。已知 IT 电量与明确零台对应值相同，但前者的完整 IT 电量为空，后者完整。入口已知小计为零且有效秒为零时，不能按零用电解释。')
para('混合窗的共同覆盖只有 1,800 秒，后半小时能确认的服务器和共享子项继续累计。各分项先在事件段求有效交集，再聚合到刻钟、小时、日、月和全期。有效前缀保留小数秒，不用各项累计时长的最小值替代交集。')
para('专业层动作 B、限制 0.1 kW 时只认 423.708733 秒前缀。后续状态不可用，不能用初温接算。修复输入后须从最近可靠点重放。年度接口拒绝该动作。未核定整期不出完整峰值、均值、PUE 和负荷率，只允许诊断查询。')
para('反查次序为 summary.json 的 missing、对应窗口、segments.csv.gz 的原因与热态、effective.json 和 binding.json 的实际参数。复验入口见 audit/partial_windows.json 与 contracts/site.md。')
page('供冷不足与入口完整性','B 闰年逐次回调原专业函数。热量和电量分表解释。')
table(['B 情景','不足秒','短缺 kWh 热','爬坡受限秒','越温秒'],[[name,str(int(z['unmet_s'])),f"{z['shortfall_kWhth']:.6f}",str(int(z['ramp_limited_within_unmet_s'])),str(int(z['out_band_s']))] for name,k in [('低倍率','stress_low750'),('兼容','compat750'),('高倍率','stress_high750'),('额定回退','rated')] for z in [read(A/'site/shortage'/k/'summary.json')]])
bars('图 3    B 年未满足供冷请求对应的热量',['低倍率','兼容','高倍率','额定回退'],[row('B',k)['shortfall_kWh'] for k in ('stress_low750','compat750','stress_high750','rated')],lambda x:f'{x:.4f} kWh')
para('第一处发生在 2040 年 1 月 31 日 04:39:14。服务器由 486.311 kW 跃至 1,009.915 kW，五秒控制步已走四秒。原制冷出力 421.670 kW 热，剩余一秒可增加 480 kW 热。请求 945.274 kW 热，实际交付 901.670 kW 热，短缺约 43.604 kW 热。')
para('兼容轨迹 40 次均只持续一秒，均为爬坡限制。热态可延续、室温未越带、入口电量完整，不支持单凭这一现象认定机组容量不足。单区模型不保证局部机架温度合规。')
para('续4可用 audit/site/shortage/compat750/minimal.json 复演首个事件。完整事件表在同目录 episodes.csv。专业控制逻辑、局部热点和供冷裕度留给设施专题。')
page('跨日、跨月和跨进程核对','业务事实、当前覆盖、热状态及已写历史同时进入恢复校验。')
para('A 核对 38,930 项作业，年初 14 项在运及 1 项零时开工，年末 22 项在运、147 项排队，剩余卡秒不提前计入。B 含 4,863 项，2 月 29 日逐时按相邻两日同小时均值映射，4 张余卡单计。D 全年结构 727 项，窗内 8 项，窗后 719 项，另有 189 项被拒绝。')
para('C 的第 116 窗首 77 秒用 5 卡，随后 823 秒用 6 卡，合计 5,323 卡秒、1,800 台秒。第 236 窗为 3,216 卡秒、1,072 台秒。两次事件与午夜均核查前一秒、当秒和后一秒。第 104,476 秒在途年龄为 108,076 秒，未完成窗口 76 秒，控制步相位 1 秒。')
h('恢复与计算性能')
para(f"共 {len(timings)} 个正式进程，逐轨独立重建 {sum(t['events'] for t in checks):,} 条事件。四组年度连续与恢复的物理流、各级窗口及热态一致。进程累计用时 {sum(t.get('total_s',t['progress'][-1]['elapsed_s']) for t in timings)/60:.1f} 分钟，单进程最高工作集 {max(t['progress'][-1]['peak_RSS'] for t in timings)/2**20:.1f} MiB。并行累计时间不等于自然耗时。")
para('每次加载均验证原表字节，只复用业务索引和本次计算内的等价投影。同切点 C 的 297 个事件与冻结原函数逐段相符。逐机明细、反序、关闭缓存另跑 290 段。A 至 D 逐卡展开共 49 段，说明等价范围限于已验证的同质配置。')
para('恢复读取已承诺的历史前缀和未闭合计量，未提交尾部经校验后再截断。JP132 可单独更换合法未来天气，本年度接口锁定整期气象，更新需要另建运行。')
page('如何审查与复用','核查参数先看台账，核查电量先看事件，核查通过结论先看逐例回执。')
para('旧程序可在训练回执已改至 700 W 的同时返回原五卡 3,750 W，也可把推理回执 1,500 W 改成 1,234 W 而混用旧事件。修订后先验证完成凭据、静态表和当前依赖。摘要只能检查通常的数据损坏，不能防范同时重写全部凭据。')
para('先读 acceptance_matrix.csv 和 audit/tests.json。J 项对应原项目要求，R 项覆盖此次修订。主机、站点、业务、参数与运行层各有独立回执。失败对照含空表、错版、篡改和退出码，旧版验收记录只作问题复现。')
para('研究复现需要原始业务、训练表和可信权重。归档离线程序则从封存输入、物理占用、预测回执、事件和窗口独立复核；不会重新生成缺少权重的模型功率。手工单元、专业试验、公开入口实调及归档复算分别标记。')
h('限定适用与后续责任')
para('续1维护推理档案、层级和适用域。续5优先补充超 64 卡实测及同步交流口径。续7负责执行安排和限功后的业务能力。续4复核控制和多区热环境。预测软件需保留拒绝原因、采用值、原始来源和有效覆盖。')
para('本次建议将同质设备、已排业务、明确档案、已核验策略和锁定合成气象下的年度后端提交限定范围冻结复审。真实站点、动态控制、异构混合、现场预测误差与交互调度均不在本次结论内。最后判断由科研复审作出。')
assert y<793,y
pdf.save()
doc=pdfium.PdfDocument(str(target));contact=Image.new('RGB',(3*262,4*374),'#dae2e7')
for i,p in enumerate(doc):
    im=p.render(scale=2).to_pil().convert('RGB')
    for pageNo,top,bottom in charts:
        if pageNo==i+1:im.crop((70,int(top*2)-6,im.width-70,int(bottom*2))).save(D/f'fig{pageNo:02}.png')
    im.thumbnail((258,370));contact.paste(im,(262*(i%3),374*(i//3)))
contact.save(N/'local/report_preview.png')
(D/'report.md').write_text('\n'.join(md)+'\n','utf8')
print('pages',len(doc),len(charts))

