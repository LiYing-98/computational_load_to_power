"""Generate the Chinese report from audited outputs. Use a Python environment with ReportLab."""
from pathlib import Path
import os,csv,json,math,textwrap
H=Path(__file__).resolve().parent;N=H.parent
R=lambda p:json.loads((N/p).read_bytes())
def rows(p):
    with (N/p).open(encoding='utf-8-sig') as f:yield from csv.DictReader(f)
def summary(c,run='base'):return R(f'results/{c}/{run}/summary.json')
A,B,C,D=[summary(k) for k in 'ABCD']
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase import pdfmetrics as pm
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import ImageReader
pm.registerFont(TTFont('ZH',os.environ.get('JP_FONT',str(Path(os.environ.get('WINDIR','.'))/'Fonts/msyh.ttc')),subfontIndex=0))
pdf=Canvas(str(H/'JointPower_step2.pdf'),pagesize=(595,842),pageCompression=1)
pdf.setTitle('年度算力业务驱动的智算中心连续功率预测与联合验证')
pdf.setAuthor('算电协同 · JointPower')
navy='#173653';teal='#007B79';dim='#54677C';paper='#EDF4F6';ink='#233B4D';accent='#AD511E'
md=['# 年度算力业务驱动的智算中心连续功率预测与联合验证','JointPower_step2　｜　独立科研复审稿　｜　未冻结　｜　合成规划情景，formal=false']
def label(x,y,text,size=10,color=ink,align='left'):
    pdf.setFont('ZH',size);pdf.setFillColor(HexColor(color))
    (pdf.drawRightString if align=='right' else pdf.drawString)(x,y,str(text))
def bar(x,y,w,h,col):
    pdf.setFillColor(HexColor(col));pdf.rect(x,y,w,h,fill=1,stroke=0)
pages=[]
def page(title,sub):
    global y
    if pages:
        if y<37:raise ValueError((pages[-1],y))
        pdf.showPage()
    pages.append(title)
    bar(39,794,26,4,teal)
    label(39,773,'算电协同    /    JOINTPOWER    +    STEP 2',10,teal);label(556,773,'研究复审稿     /     规划情景',9,dim,'right')
    label(39,729,title,21,navy);label(40,704,sub,11,teal)
    bar(39,39,517,.7,'#CAD8DB');label(39,22,'合成业务与气象    ·    北京时间    /    现场预测精度未验证',8,dim)
    label(555,22,'%02d'%len(pages),9,navy,'right');y=678
    md.extend(['## '+title,'**'+sub+'**'])
def para(s,sz=10.25,col=ink):
    global y
    md.append(s);line=''
    for ch in s:
        if pm.stringWidth(line+ch,'ZH',sz)>508 and ch not in '。，、）％。':
            label(40,y,line,sz,col);line='';y-=sz*1.63
        line+=ch
    label(40,y,line,sz,col);y-=sz*1.63+8
def topic(s):
    global y
    md.append('### '+s);y-=4;label(39,y,s,12,teal);y-=21
def table(header,lines,width=None,sz=9):
    global y
    if width is None:width=[517/len(header)]*len(header)
    mm=[]
    for i,row in enumerate([header]+list(lines)):
        h=sz+11
        bar(39,y-h+6,517,h,navy if i==0 else paper if i%2 else '#F7FAFB')
        x=39
        for j,w in enumerate(width):
            s=str(row[j]);v=min(sz,(w-10)*sz/max(1,pm.stringWidth(s,'ZH',sz)))
            if v<6:raise ValueError(('cell',s,w,v))
            label(x+5 if not j else x+w-6,y-h+13,s,v,'#FFFFFF' if not i else ink,'left' if not j else 'right');x+=w
        mm.append('| '+' | '.join(map(str,row))+' |')
        if not i:mm.append('|'+'---|'*len(row))
        y-=h
    y-=13;md.append('\n'.join(mm))
def pic(name):
    global y
    path='figures/'+name+'.png';im=ImageReader(str(H/path));w,h=im.getSize();h=h*518/w
    pdf.drawImage(im,38,y-h,width=518,height=h);y-=h+12;md.append('!['+pages[-1]+']('+path+')')
def fmt(x,n=3):return f'{x:,.{n}f}'
def stamp(t):return t[:16].replace('T',' ')
def data(c,run='base'):return R(f'results/{c}/{run}/training.json')['statistics']
page('年度连续功率预测与联合验证','已排定业务进入全站计量的两条全年实算和两组短窗验证')
para('以冻结的 JP-1.3.2 为只读基线，读取续7给定的作业、物理分配和执行份额。从真实事件秒连续推进热态，再形成刻钟、小时、日、月、年电量。A 和 B 各执行连续、独立进程恢复及两条超档压力轨迹。未重抽业务、重排作业或重新拟合专业模型。')
table(['工程情景','小时','入口 GWh','刻钟峰值 MW','PUE','负荷率'],[[c,x['hours'],fmt(x['center_kWh']/1e6,6),fmt(x['peak_15m_kW']/1000,6),fmt(x['pue'],5),f"{x['load_factor']:.2%}"] for c,x in [('A  平年 2025',A),('B  闰年 2040',B)]],[119,58,91,99,74,76])
topic('规划结论')
para('A 最大刻钟出现在 7 月 29 日 14:45，单窗平均 19.454 MW。B 在 7 月 28 日 14:00 首次达到 1.403 MW，同一小时的四个刻钟并列。两者业务规模、年份和资源池不同，差额不能解释成闰日效应。C 跨日联调 1,083.302 kWh，D 仅开年三日实调 5,818.712 kWh。')
para('两年度入口均完整，室温均无越带。B 有 40 次各一秒供冷请求未完全满足，合计差 1.263 kWh 热量。受限点为原生控制步内的爬坡约束，不能宣称全年全部冷量请求均满足。',10.5,accent)
topic('影响结果最大的已测假设')
para('约九成训练卡时依赖 64 卡上界的单卡功率借用。A 在下调 10% 时入口年电量减少 2.984 GWh，上调 10% 时增加 1.461 GWh。逐卡 750 W 假设压缩了上行影响。这里固定完工时间与业务量，不能据此估计调节能力或实际节能。')
topic('复核边界')
para('只确认给定规划条件下的接口、计量和数值一致性。原始站点和模板待配，合成设备、气象、模板迁移和初态未经现场核定。实调依赖本地可信工件，压缩包可独立复算计量与回执。研究阶段保持未冻结，提交审查。')
page('从业务占用到入口电量','约束来自原始物理执行记录，设备与设施参数另立版本')
table(['业务','实装机 × 卡','实例数 × 卡','训练作业','报告范围'],[['A','2,304 × 8','1,613 × 8','38,930','8,760 小时'],['B','162 × 8','3 × 4','4,863','8,784 小时'],['C','5 × 4','4 × 2','3','跨日 72 小时'],['D','100 × 4','6 × 2','727，窗内 8','结构全年 / 实调 72 小时']],[50,104,92,103,168])
para('四套清单和九个业务原件逐件核对。保留 JP-annual-1.0、JP-rho-1、planning、900 秒窗口及原布局。逐主机读取长表，记录原行号、槽位掩码和事件索引，时刻相同先释放后占用。活动槽位和整机状态互斥，A 的空余卡表仅表头，B 四张余卡全期计一次。')
para('A 有 14 项跨年续作和 1 项在零时开工。年末在运 22 项余 570,445,280 卡秒，另有 147 项尚未启动，这部分不计当年运行电量。D 有 189 项被拒，另有 719 项不在三日窗口内。C 的期初年龄 3,600 秒与 24 ℃ 热初态独立确定。')
topic('业务与设备的连接')
para('站点原样输入无完整功率。C 错配站点被原入口拒绝。生效映射逐项绑定场景、布局、硬件、模板、气象和控制。假设 B200 额定 1,000 W、实际限值 750 W，双路 EPYC9554 各 360 W。用原 P0016、P0010、P0399 的前置资料，依次对应 8、4、2 卡。两卡仅选资料支持的 L1+B3，四卡和八卡选 L3+B3。')
para('在线和批量的执行量在同基准按十进制精确相加，再对每个实例调用一次。A 的 254 个在线为零小时均有 0.2 批量执行。驻留为零时仍调用，精确满载在 B 调用后把系数置 1。A 有 142 个满载组时。模型输出先按实例卡数均分，再逐槽截顶。')
para('训练采用 S01 F 混合 B0 与 C0。按真实 N 查档或插值，单卡迁移系数为 1,000/700，CPU 双路比为 1。非 GPU 仅按主机计一次，训练 Rp 借同型推理 R。A/B 的推理 C/R 为 320/280 W，C/D 为 200/150 W。裸卡和 inactive 各 60 W，整机空闲、待机与断电分别取 300、170 与 0 W。')
page('跨日切换不能整刻钟取样','C   /   两处切换以作业执行秒积分，首尾保留原始作业身份')
pic('C_events')
lines=[]
for i in (116,236):
    for v in rows(f'audit/cross/window{i}.csv'):
        lines.append([i,v['job'],v['seconds'],v['age'],v['nodes'],v['N'],v['bare_count'],fmt(float(v['center']),6)])
table(['窗号','作业','持续 s','年龄 s','台数','卡数','余卡','入口 kW'],lines,[52,50,66,78,58,58,58,97])
para('第 116 窗由 77 秒的 5 卡和 823 秒的 6 卡组成，训练占用 1,800 台秒、5,323 卡秒。第 236 窗由 172 秒的 6 卡与 728 秒的 3 卡组成，H02 转待机，训练占用 1,072 台秒、3,216 卡秒。C1 的实配为 4+1，不能用抽样布局替代。C3 年龄连续，报告期外尚余 18,199 秒、54,597 卡秒。')
para('共机的 H03 和 H04 各只计一次非 GPU。H05 全期待机。C 工况下推理和训练活动卡全程均触限，零需求驻留亦然。零需求不是零电量，且当前限值掩盖了该场景变负荷系数的差异。首日去训练与全空多态派生情景分别为 251.956、77.317 kWh。')
para('五个冻结入口均已实调。无额外切点 290 段，不规则切点 297 段；3×24 小时及多次跨进程恢复均与同切点整算严格一致。跨进程按 JSON 比较，仅跳过命中标记。另一个年度断点测试成功恢复未完窗口的前 76 秒。')
for c,z in [('A',A),('B',B)]:
    page(c+'   /   逐时负荷与分月电量',f"{z['hours']:,} 小时    ·    {z['quarters']:,} 刻钟    ·    最大整点小时均值 {z['peak_hour_kW']/1000:.4f} MW")
    pic(c+'_hours');pic(c+'_months')
    para('A 的 2 月电量最低 9.671 GWh，7 月最高 12.761 GWh。月度 PUE 从 1 月 1.122 升至 7 月 1.321。月长、任务占用与冷源变化共同影响电量。全年负荷以推理为主，入夏后机械制冷抬高入口。' if c=='A' else 'B 主要由训练业务驱动。1 月最低 0.242 GWh，8 月最高 0.641 GWh。7 月 PUE 达 1.338，2 月为 1.134。最低入口出现在 2 月 1 日零时。闰日 24 小时、96 个刻钟均计入，3 月 1 日重新按月日对齐。')
    para('小时曲线绘出全部小时，入口峰值另按完整刻钟统计。小时与刻钟的时间戳均指左端点。月度 PUE 取当月入口与 IT 电量之比。')
    page(c+'   /   峰谷及训练暴露','上界借档对训练业务影响显著，扰动只作用于限功前的单卡估计')
    pic(c+'_duration');pic(c+'_bands')
    stats=data(c);a=stats['above'];q=stats['all']
    para(f"最小刻钟 {z['min_15m_kW']/1000:.4f} MW。P50、P95 和 P99 分别为 {z['p50_15m_kW']/1000:.4f}、{z['p95_15m_kW']/1000:.4f}、{z['p99_15m_kW']/1000:.4f} MW。采用从零起算的 (样本数−1)×概率位置，相邻顺序统计量线性插值。")
    para(f"超过 64 卡且实际借上档的作业 {a['jobs']:,} 项，最大 1,024 卡。影响 {a['card_s']/3600:,.2f} 卡时，占训练卡时 {a['card_s']/q['card_s']:.4%}，对应训练 GPU 电量 {a['kWh']/1e6:.6f} GWh，占 {a['kWh']/q['kWh']:.4%}。图中橙色柱为上界外卡档。")
page('全站分项与热电边界','电量单位 MWh，先按实际秒数积分，展示值独立舍入')
names='推理 GPU|训练 GPU|活动余卡|CPU 分项|Residual 分项|直接非 GPU|整机状态|服务器合计|机外共享 IT|全部 IT|制冷|辅助|外部供配电损耗|入口'.split('|')
keys='infer_gpu train_gpu bare cpu_split residual_split direct whole server shared it cooling aux loss center'.split()
table(['分项','A 平年','B 闰年','C 跨日','D 三日'],[[title]+[fmt(x[k+'_kWh']/1000,5) for x in (A,B,C,D)] for k,title in zip(keys,names)],[147,105,97,84,84],8.7)
para('入口功率等于 IT、制冷、辅助和损耗之和。独立核对第二式为 IT / 0.95 + (制冷 + 辅助) / 0.98。共享 IT 只加入一次。机内风扇与电源差额留在服务器边界，照明用电进辅助、散热进热平衡。direct 与 split 互斥，此方案无 direct 路径。未知值不补零。')
para('A 以 36 个 50 m × 20 m × 5 m 模块构成等效单区，热容 1,085,400 kJ/K。保守服务器包络 23.04 MW，加共享设备约 23.293 MW。按室外 38 ℃、辐照 600 W/m² 上界核查，需求 24.320 MW 热量，冷源总上限 28.8 MW，余量 4.480 MW。不能把本组合的结论用于保证续7另设的 49.131 MW 预算。')
para(f'主算固定温域切换，两年各切换 72 次。A 的自然与机械制冷分别为 4,080、4,680 小时，B 分别为 {B["FC_s"]/3600:,.3f}、4,680 小时。B 另有无请求停冷 75.995 小时，保留有效入口电量。')
page('A 峰值与谷值的业务追溯','以冻结专业预测回执独立还原，表中功率为刻钟均值，单位 MW')
traces=list(rows('reports/A_trace.csv'));panel=[]
for label0 in ['peak1','peak2','peak3','peak4','peak5','minimum','first_switch']:
    xx=[x for x in traces if x['label']==label0]
    def mw(k):return fmt(sum(float(x[k+'_kW'])*int(x['duration_s']) for x in xx)/900000,3)
    panel.append([xx[0]['quarter'][5:16].replace('T',' '),len(xx),fmt(float(xx[0]['rho']),4),*[mw(k) for k in ['infer_gpu','train_gpu','server','cooling','center']]])
table(['月日及起点','段数','执行量','推理卡','训练卡','服务器','制冷','入口'],panel,[94,44,60,63,63,70,60,63])
para('按入口平均功率降序取前五窗，附全年低谷和第一次模式切换。7 月 29 日 14:45，1,613 个常驻实例的原始合并执行份额约 0.856952，单实例计量 5,473.245 W。首段 22 个训练作业贡献训练 GPU 约 3.924 MW。共享设备加入后，机械制冷约 4.129 MW，最终入口约 19.454 MW。')
para('A 的最低刻钟有两个业务片段。4 月 5 日 14:00 首次切换时外温约 14.091 ℃，即使自然冷却可供能力仍高于需求，也会因温域控制退出。这些窗口的时标、作业编号、卡数、实际比例、设施前后态与分项均见 A_trace.csv。可再查 audit/expand/A 的 slots 和 hosts 逐卡逐机证据。')
topic('同一功率边界下的卡位约束')
para('对比试验按真实逐卡向量截顶。相同总上限下，只要部分卡的限值低于平均单卡估计，其余卡的富余上限就不能转移给这些卡。缓存按原始特征、层级、模型工件与比例复用专业预测，实体计量保留有序限值及来源，跨场景同名组不互认。')
para('B 的峰窗首段仅有 2 个训练作业，训练 GPU 合计约 915.189 kW，远超同窗三个推理实例合计的 8.610 kW。全站活动台数、进出作业和非 GPU 状态是解释高峰的重要条件。')
page('热态连续与供冷短缺','所有主算均连续保持原点、锁态、模式、出力及控制步相位')
para('采用续4合成气象年，按北京时间月、日、小时映射。外温 −7.999 至 38 ℃，辐照 0 至 600 W/m²。B 的 2 月 29 日以 2 月 28 日及 3 月 1 日同小时两变量分别均值。保持相同闰日零时热前态，改用 2 月 28 日后当日入口减少 1.634 kWh，两个情景各自峰值差 −0.133 kW。')
topic('入口有效不等于供冷请求全部满足')
para('两年均无室温越带。A 室温为 24 ℃，无未满足冷量。B 为 22.7521 至 24.0027 ℃，请求差累计 1.263089 kWh 热量，共 40 秒。40 次均处于原 5 秒控制步已经过去 4 秒时的负荷突升，剩余爬坡时间仅 1 秒。机械模式 28 次，自然模式 12 次，未涉及设备额定上限或动作电限值。')
para('B 最大单次缺口发生在 10 月 16 日 06:26:24。服务器从 284.886 升到 1,009.870 kW，热请求 1,008.132 kW，而前态约 283.142 kW，以 480 kW/s 爬坡后可供 763.142 kW，尚缺 244.989 kW 持续一秒。热惯性缓和了室温响应。1 月 12 日最低温段无训练、无需供冷，未把停冷时间判成缺测。')
topic('策略复测与失效边界')
para('两种控制策略身份不同，因此各代表日用同一设计初态独立重演。相同业务下 A 的 10 月 1 日能力切换比固定温域增加入口 10.004 MWh。低温差时自然冷却的风机电耗可以高于机械制冷。B 同日增加 0.975 MWh，其余三个代表日两站均无差异。这是独立日比较，不能作全年收益推算。')
para('专业异常测试保存 446.724 秒有效前缀，未核定部分留空。热态失效不自动重建，从最后可信热态修复重放后相同。辅助电量未知而热输入完整时，热状态仍可延续。正式年度入口覆盖率和热工评价分别保留。')
page('上界借档压力测试','原业务、卡位、工期、CPU、Rp、气象、控制和初态保持不变')
lines=[]
for c in 'AB':
    for run,title in [('low','低'),('base','基准'),('high','高')]:
        v=summary(c,run)
        lines.append([c+' '+title,fmt(v['train_gpu_kWh']/1e6,4),fmt(v['server_kWh']/1e6,4),fmt(v['center_kWh']/1e6,4),fmt(v['peak_15m_kW']/1000,4),v['peak_15m_at'][5:16].replace('T',' '),fmt(v['pue'],5)])
table(['情景','训练 GWh','服务器 GWh','入口 GWh','峰 MW','首次峰时','PUE'],lines,[54,79,87,85,62,84,66],8.7)
para('仅在实际借上档且 N>64 时将迁移后的未限功单卡估计乘 0.90 或 1.10，再逐卡限功并从原初态重跑设施。64 卡为精确档，65、128、1,024 卡均只借单卡估计，执行卡数不截成 64。源档 500.494 W 迁移后 714.991 W，上调后达 786.490 W，高于限值。')
for c in 'AB':
    m,l,h=summary(c),summary(c,'low'),summary(c,'high')
    para(f"{c} 下调和上调时，年入口分别变化 {l['center_kWh']/m['center_kWh']-1:+.4%}、{h['center_kWh']/m['center_kWh']-1:+.4%}。上调后逐卡截去的训练 GPU 模型电量为 {(h['train_pre_kWh']-h['train_gpu_kWh'])/1e6:.6f} GWh，上调触限 {h['train_capped_s']/3600:,.1f} 卡时。主情景推理触限 {m['infer_capped_s']/3600:,.1f} 卡时，推理截差 {m['infer_pre_kWh']-m['infer_gpu_kWh']:,.3f} kWh。两条扰动轨迹未满足供冷请求时间依次为 {l['unmet_s']:g}、{h['unmet_s']:g} 秒。")
para('A 各自刻钟峰值变化 −466.438 和 +228.386 kW，同窗差绝对值最大处在 8 月 3 日 17:15，变化 −501.326 和 +245.468 kW。指定 7 月 1 日 14:00 对应 −211.279 和 +103.450 kW。双年三种口径见 audit/stress。')
para('B 各自峰值变化 −96.608 和 +59.531 kW，低情景首次峰时移至 8 月 6 日 15:00。7 月 28 日 15:00 同窗最大绝对差对应 −121.677 和 +59.578 kW。7 月 1 日 14:00 的差为 −72.597 和 +35.546 kW。')
para('C 首刻钟由原借用 Rp 换到另一 250 W 档，入口由 3.7513 增至 3.8067 kWh，训练改 TDP 回退则为 3.9247 kWh。差值仅量化参数依赖。')
page('计算可扩展性与独立复现','实耗含模型装载后的输入、预处理、调用、计算和主要结果写盘')
lines=[]
for c in 'AB':
    p=R(f'results/{c}/base/timing_0.json');v=p['progress'][-1]
    lines.append([c,v['events'],*[fmt(x['estimated_full_s'],1) for x in p['progress'][:3]],fmt(p['total_s'],1),fmt(p['peak_RSS']/2**20,1),fmt(p['disk_bytes']/2**20,1)])
table(['场景','事件段','3日外推 s','7日外推 s','首月外推 s','全年实耗 s','RSS MiB','盘 MiB'],lines,[47,62,68,68,75,74,66,57],8.5)
para('冷建物理索引单列。逐段读取气象，增量更新活动作业，按完整静态投影和原比例共用冻结专业预测，仍按实际逐槽限值计量。A 的 14,129,880 个实例小时只需 817 个不同原始比例输入，B 的 26,352 个实例小时对应 1,200 个。固定训练模板按 39 和 38 个 N 档实调。')
para('实耗受并行实验和内存压力影响。A 与 B 主算设施分别用时约 118 和 726 秒。B 的冷却状态更常进入原控制子步，事件段较少仍可能更慢。加速只复用静态站点校验及只读型谱，保留原程序和控制方程。4×432 段全字段对照一致，不据此外推固定加速倍数。')
topic('独立验收证据')
para('执行包逐件校验，原模型精度 22 项、断点 19 项和跨机实调通过，98 例为冻结结果归档比较。36 对组合用五种比例实调。P0010 在 5% 下未规范 BF16 的 B3 系数 0.911734，按白名单恢复 bfloat16 后为 0.860344。专业词表与外部标签不能仅凭位数拼接。')
para('A、B 的整年与重启轨迹逐事件及各级窗口一致。按原工件重新展开 27 个实际刻钟，对应 487,120 个活动槽次。所有时间和身份必须一致。浮点差取绝对 1e-6 或相对 1e-9 中较大者，PUE 和比例各 1e-10。逐量纲误差及位置见 audit/independent_*.json。')
para('独立复算中，A 主算分项的最大逐段差约 7.28e-12 kW。主算推理 GPU 年电量逐段顺加与分层积分的绝对差 0.000001624 kWh，相对差约 2.3e-14。两年均无整秒、首次峰时和占用差异。')
para('复查从 README.md、acceptance_matrix.csv、A_trace.csv 和 B_trace.csv 开始。未提交、未冻结。续7需核定站点和部署、真实作业类别与限功后的工期反馈；续4需复核局部气流、动态爬坡及同站气象。建议补充高卡档遥测与同步交流计量后再评估预测误差。')
if y<37:raise ValueError(y)
pdf.save()
(H/'report.md').write_text('\n\n'.join(md)+'\n','utf8')
print(len(pages),'pages')

