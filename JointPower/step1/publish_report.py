"""Produce the Chinese research report for the verified fixed cases only."""
from visuals import *
import re,sys,argparse,math
from reportlab.lib.utils import simpleSplit

def wrap(s,w,size,face):
    text=[]
    buff=''
    for tok in re.findall(r'[a-zA-Z0-9][a-zA-Z0-9_./:%+-]*|.',s):
        if pdfmetrics.stringWidth(buff+tok,face,size)>w:
            if tok in '。！？），、：」》”％℃。' and len(buff)>1:
                text.append(buff[:-1].rstrip());buff=buff[-1]+tok
            else:
                text.append(buff.rstrip());buff=tok.lstrip()
        else:buff+=tok
    if buff:text.append(buff)
    return text

class Report:
    def __init__(self,directory,charts):
        self.base=directory; self.c=canvas.Canvas(str(directory/'report.pdf'),pagesize=A4,invariant=True)
        self.c.setTitle('训练与在线推理混合业务下的智算中心全站功率预测')
        self.c.setAuthor('AI 算力功率建模研究  /  JointPower')
        self.c.setSubject('合成典型日  ·  配电变压器上游  ·  自然刻钟')
        self.p=Pen(self.c,H,L,0);self.charts=charts
        self.page=0;self.md=[];self.issues=[]
    def note(self,s):self.md.append(s+'\n')
    def close(self):
        if not self.page:return
        print('page',self.page,'bottom',round(self.y,1))
        if self.y>796:self.issues.append(('overflow',self.page,self.y))
        p=self.p
        p.line(0,801,B,801)
        p.text(0,817,'人工典型日    /    北京时间    /    自然刻钟平均有功功率',8.2,GRAY)
        p.text(B,817,f'JOINTPOWER    01      /      {self.page:02d}',8,TEAL,'Num','right')
        self.c.showPage()
    def begin(self,section,title):
        self.close();self.page+=1;p=self.p
        self.c.bookmarkPage('p'+str(self.page))
        self.c.addOutlineEntry(title,'p'+str(self.page),0)
        p.box(0,29,4,11,TEAL)
        p.text(11,38,'AI 算力功率建模研究     /     JointPower  第 1 阶段',9,TEAL,'Bold')
        p.text(B,38,section,9,GRAY,'Bold','right')
        p.line(0,50,B,50,LINE,.8)
        size=min(21, B/pdfmetrics.stringWidth(title,'Bold',1))
        p.text(0,84,title,size,NAVY,'Bold')
        self.y=102
        self.note(('# ' if self.page==1 else '## ')+title)
    def h(self,label):
        self.y+=14
        self.p.text(0,self.y,label,12.5,TEAL,'Bold');self.y+=10
        self.note('### '+label)
    def para(self,t,bold=False,gap=8,size=10.45):
        self.note(t)
        f='Bold' if bold else 'Regular';line=size*1.58
        for s in wrap(t,B-1,size,f):
            self.p.text(0,self.y+size,s,size,NAVY if bold else INK,f)
            self.y+=line
        self.y+=gap
    def math(self,t):
        self.note('**'+t+'**')
        self.p.box(0,self.y,B,25,PALE)
        self.p.text(9,self.y+16,t,10.3,NAVY,'Bold')
        self.y+=32
    def fig(self,key,txt):
        self.charts.draw(Pen(self.c,H,L,self.y),key)
        self.y+=HEIGHTS[key]
        self.p.text(0,self.y+9,txt,8.7,GRAY,'Bold')
        self.y+=23
        self.note('!['+txt+'](figures/'+key+'.png)\n\n'+txt+'　[矢量图](figures/'+key+'.pdf)')
    def grid(self,rows,widths,left=(0,),highlight=(),height=21,sz=9.35):
        cols=[v*B/sum(widths) for v in widths]
        md=[]
        for i,row in enumerate(rows):
            md.append('| '+' | '.join(row)+' |')
            if i==0:md.append('|'+'|'.join('---' if k in left else '---:' for k in range(len(widths)))+'|')
            bg=NAVY if not i else '#E0F2ED' if i in highlight else PALE if i%2==0 else WHITE
            p=self.p;p.box(0,self.y,B,height,bg)
            x=0
            for j,(a,w) in enumerate(zip(row,cols,strict=True)):
                f='Bold' if not i or i in highlight else 'Regular'
                z=min(sz,(w-11)/max(1,pdfmetrics.stringWidth(a,f,1)))
                if z<7.9:self.issues.append(('small',self.page,a,z))
                al='left' if j in left else 'right'
                p.text(x+6 if al=='left' else x+w-6,self.y+height/2+z*.34,a,z,WHITE if not i else TEAL if i in highlight else INK,f,al)
                x+=w
            self.y+=height
        self.p.line(0,self.y,B,self.y)
        self.y+=9;self.note('\n'.join(md))
    def finish(self):
        self.close()
        self.c.save()
        md='\n'.join(self.md)
        missing=set(c for c in md if ord(c)>127 and not pdfmetrics.getFont('Regular').face.charToGlyph.get(ord(c)))
        if missing:self.issues.append(('missing font',missing))
        (self.base/'report.md').write_text(md,encoding='utf8')
        print(self.issues)
        if self.issues:raise ValueError('Inspect layout')
def make(dest):
    run=STEP/'results/run_01'
    kit=STEP/'sources/execution/JointPower_step1'
    charts=Charts(run,kit)
    summary={r['case_id']:r for r in table(run/'daily.csv')}
    delta={r['comparison']:r for r in table(run/'differences.csv')}
    e3=summary['E3']
    assert json.loads((STEP/'review/accept_01.json').read_text('utf8'))['ok']
    assert abs(float(e3['center_kWh'])-17097.926909489)<1e-7 and float(e3['peak_kW'])>795.2195
    charts.export(dest/'figures')
    r=Report(dest,charts)
    f=r.fig;h=r.h;p=r.para;g=r.grid;eq=r.math
    r.begin('研究结论    /    E3 混合日','训练与在线推理混合业务下的智算中心全站功率预测')
    p('100 台推理机和 8 台训练机共用一套设施。配电变压器上游日电量为 17,097.93 kWh，最高自然刻钟为 13:15–13:30，平均功率 795.22 kW。供配电损耗为 759.77 kWh，日 PUE 为 1.2923。',True,size=11.35)
    p('加入四项训练作业，入口日电量比纯推理日增加 0.61%，最大需量增加 3.39%。其中两项作业与推理高负荷重合，影响集中在午间。将这两项作业移到凌晨，峰值回落 26.06 kW，日电量仅减少 2.87 kWh。')
    f('01_mix','图 1    混合日各项用电及入口功率。曲线顶端是六项同窗之和，横轴为当地时间。')
    h('13:15 这一刻钟的用电构成')
    fields=[('推理服务器','infer'),('训练服务器','train'),('机外共享 IT','shared'),('制冷整机','cooling'),('其他辅助','other_aux'),('供配电损耗','supply_loss'),('入口合计','center')]
    peak=max(charts.cases['E3'],key=lambda q:float(q['center_kW']))
    g([['计量项','峰窗功率 / kW','占入口功率','日电量 / kWh']]+[
      [label,f"{float(peak[k+'_kW']):,.3f}",f"{100*float(peak[k+'_kW'])/float(peak['center_kW']):.2f}%",f"{float(e3[k+'_kWh']):,.3f}"] for label,k in fields],
      [132,125,104,146],highlight=[7],height=19.5)
    p('峰窗内，推理的运行卡组、非运行卡、CPU 和机内剩余项分别为 484.342、28.000、28.150 和 25.350 kW。训练 GPU 与 CPU 代理分别为 17.865 和 2.007 kW。各项占比按未舍入值计算。',size=9.9)
    h('哪些近似会改变规划判断')
    p('全日室外气温升高或降低 3℃，入口日电量分别变化 +337.26 和 -333.30 kWh。训练在运机内差额从 0 调至 200 W/台，入口增加 8.29 kWh。按同日 PUE 反算虽能配平电量，仍低估峰值 23.52 kW。')
    p('若直接取 PUE 为 1.30，日电量高估 101.89 kWh，峰值却低估 18.93 kW。两种固定比值都把 12:45、13:00、13:15 判为并列峰。联合模型计入制冷效率随气温变化的影响，识别出唯一峰窗。')
    p('这些结果来自指定设备、人工日程和合成天气。计算未使用目标站点实测功率，现场精度尚未验证。',True,size=10)
    r.begin('业务输入    /    合成日','四项服务按各自需求运行，训练作业独占整机')
    p('以 2026 年 1 月 1 日为统一时标，全天划分 96 个左闭右开的 15 分钟窗口。推理部署与气象沿用已有演示日。训练作业的时长、数量和起止时刻均由外部指定，模型不推断到达过程或完工时间。')
    f('02_jobs','图 2    E3 的需求、机器占用与在运台数。灰色时段按状态表明确断电。')
    h('推理按服务算卡组，再按同质服务器组汇总')
    p('100 台服务器各有 8 张 B200。A、B 使用 Qwen3-235B-A22B-Thinking-2507，每实例 4 卡，各 80、30 个实例。C、D 使用 gpt-oss-120b，每实例 1 卡，各 60、120 个实例。290 个运行实例占 620 卡。余下 40 张裸空闲、110 张驻留、30 张未参与，合计 28 kW。')
    p('相对需求 ρ 表示给定部署相对请求充分工况的需求。GPU 利用率、吞吐量与功率比各有独立定义。单卡部署在 ρ 为 0.25、0.50、0.90 和 1.00 时的发布点分别为 604.35、581.29、706.62、635.19 W。程序保留峰后下降，未对需求取平均或对功率封顶。')
    h('训练按逐机日程核对 192 台时')
    g([['作业及档位','使用主机','基准时段','错峰时段','组功率 / kW'],
       ['S1   SD-04','T01–T04','08:00–10:00','08:00–10:00','9.577434'],
       ['L1   LoRA-04','T05–T08','09:00–11:00','09:00–11:00','10.295449'],
       ['S2   SD-04','T01–T04','12:00–14:00','02:00–04:00','9.577434'],
       ['L2   LoRA-04','T05–T08','12:45–14:45','02:45–04:45','10.295449']],
       [112,86,103,103,108],left=(0,1),height=19.5)
    p('每项作业独占 4 台双路 EPYC 9554 服务器，每台 4 张 H100 SXM 80 GB。全天在运 32 台时，明确断电 160 台时。忽略启停与待机。训练组功率为 M0 零差额下的情景近似。',size=10)
    r.begin('联合模型    /    设备与测点','从服务实例到变压器上游，每项用电只计一次')
    h('1    推理服务器')
    eq('推理功率 = [Σ 实例数 × 卡组功率 + 非运行卡总功率 + Σ 台数 × (C + R)] / 1,000')
    p('公式右侧设备输入以 W 计，输出为 kW。集群程序按服务、部署和窗口构造请求，精确读取支持点。参考组功率由 Step8 的 L1 以事前特征估计，乘以变负荷模型 B3 的相对功率 k。参考值已经覆盖实例卡组。缺少支持时保留原因和能算的分项。')
    p('C 为每台所有 CPU 封装的合计，R 包括机内存储、板卡、风扇、网卡及适用的内部供电损耗。本例按五个同质组汇总为 28.15 和 25.35 kW。它们来自部署参数，未用预测 GPU 功率回归 CPU。若未来改用非 GPU 合计 B，就应替换 C + R。本版只接受分项输入。')
    h('2    训练服务器')
    eq('在运单机 N = G + Cp + Rp       训练池功率 = Σ 在运 N / 1,000 + Σ 已知空闲功率')
    p('按 Training 第 7 步修订版调用 series。F 给出作业档位 GPU 功率，按主机取四卡合计 G。C1 提供双路 RAPL 顶层 0 与 2 的 CPU 代理 Cp。SD 和 LoRA 分别为 241.56 和 260.30 W/台。M0 的 Rp 覆盖未计机内负荷及损耗。仅在运主机使用 Rp，N 不再叠加内部电源损耗。')
    p('SD 为 Stable Diffusion v2 训练，LoRA 为 Llama-2 70B 微调。相同档位的 F 与 C1 在作业内恒定，起伏来自作业启停。联合层逐机核对作业、部署、四个槽位和库存状态。原模型未分配的 160 台时仍保留警告和空值，状态表另给明确断电证据。')
    h('3    共享机外 IT 与单区风冷')
    eq('完整 IT 功率 I = 推理功率 + 训练池功率 + 2.85866 × 向上取整(全站安装台数 / 32)')
    p('机外 IT v1.0.1 使用 demo32 模板。每组含共享网络 2.12746、独立存储 0.66200 和机柜设备 0.06920 kW。按安装清单确定组数，已覆盖的光模块与 PoE 不再追加。仅汇总同站交流输入，剔除重复机架行。')
    p('风冷 v1.0.2 将 I 全部转为区内热源。房间 1,000 m²、5,000 m³，等效热容取空气热容的 5 倍。热平衡计入围护、换气、日射、3 kW 照明和 1 kW 其他显热。每 5 秒按热负荷与温差控制移热量，结合当时能效比求得制冷电输入 C冷。保留窗末温度与上一控制步冷量。')
    eq('请求冷量 = 热负荷 + C热 × (室温 - 24) / 180       Δ室温 = (热负荷 - 实际移热功率) × 5 / C热')
    p('C热 = 30,150 kJ/K。按 800 kW 热的可用容量和每秒 30 kW 热的变化上限确定实际移热功率，再除以能效比。式中 180 秒为温度恢复时间常数。各情景独立初始化，同一日内不按刻钟重置。',size=10)
    h('4    辅助与供配电')
    eq('入口 P = I / 0.95 + (C冷 + A) / 0.98       供配电损耗 L = P - I - C冷 - A')
    p('辅助 v1.0.0 计入独立照明 200 盏 × 15 W、安防消防 0.6 kW 和动环 0.4 kW，合计 A = 4 kW。照明等发热已进热平衡。供配电 v1.0.0 在正常市电、无主动储能和本地发电条件下计入外部路径损耗。入口不再乘 PUE。')
    r.begin('业务叠加    /    E1、E2、E3','训练单独运行需 383.73 kWh，共站时只增加 103.01 kWh')
    p('比较新增训练业务的影响，应从混合日扣除纯推理日。两池共站时，原来服务 100 台推理机的四组机外设备已经覆盖 108 台的安装规模。房间、辅助清单和气象也保持不变。',True)
    f('03_increment','图 3    纯训练日的入口与共站增量。下图分解新增制冷及供电损耗，未重复计入训练功率。')
    h('共站后哪些电量发生变化')
    parts=[('推理服务器','infer'),('训练服务器','train'),('共享 IT','shared'),('制冷整机','cooling'),('其他辅助','other_aux'),('外部供电损耗','supply_loss'),('入口合计','center')]
    g([['日电量 / kWh','E1 纯推理','E2 纯训练','E3 混合日','E3 减 E1']]+[
        [s,*[f"{float(summary[c][k+'_kWh']):,.3f}" for c in ('E1','E2','E3')],f"{float(e3[k+'_kWh'])-float(summary['E1'][k+'_kWh']):,.3f}"] for s,k in parts],
        [111,103,100,103,100],height=20,highlight=[7])
    p('训练本身增加 79.492 kWh。制冷增加 18.947 kWh，供配电损耗增加 4.570 kWh。直接相加两个独立站的入口电量，会比共站多计 280.72 kWh，其中含多算的机外 IT、辅助、房间制冷和对应供电损耗。')
    h('纯训练日暴露了低负载假设的影响')
    p('E2 仅装 8 台训练机，仍保留一组共享 IT、整间机房和 4 kW 辅助。所有训练机同时断电共 18.25 小时，期间入口仍消耗 198.25 kWh。最高刻钟为 13:30，入口 41.897 kW。日 PUE 达 2.5910，主要受固定用电和很小的 IT 分母影响。')
    p('E2 需要的冷量仅为 9.23 至 53.68 kW 热，约占 800 kW 可用冷量的 1.15% 至 6.71%。模型部分负载修正系数取 1，缺少设备启停及低载实测曲线。该情景只检验极低负载下的计算与计量。',size=10)
    r.begin('作业时段与整机差额    /    E4、E6','提前两项作业后，入口峰值下降 3.28%')
    p('S2 和 L2 各提前 10 小时，推理、气象、主机和模型档位保持不变。两个日程均有 32 在运台时、128 在运卡时，训练均用电 79.492 kWh。日负荷率由 89.59% 上升至 92.61%。',True)
    f('04_shift','图 4    E3 和 E4 的峰窗相同。橙色柱为移入时段的增量，绿色柱为移出时段的减量。')
    p('作业移走后，13:15 的入口由 795.220 降至 769.157 kW。移入时段最高为 03:45 的 679.162 kW，未形成新的日峰。最大同窗降幅出现在 13:45，为 26.101 kW。当时室外更热，移走相同训练功率能少用更多制冷电力。')
    p('E4 的 IT 电量与总移热量不变。凌晨能效较高，少耗制冷电量 2.809 kWh，外部供电损耗少 0.057 kWh，合计只减少 0.017%。这项对照没有核实任务截止期、业务能否迁移或启停代价。')
    h('在运单机补入 200 W，入口多用 8.293 kWh')
    f('05_residual','图 5    E6 的增量构成。差额随在运台数计入，断电设备不计。')
    p('32 台时 × 0.2 kW 使 IT 增加 6.400 kWh，散热带来 1.525 kWh 制冷增量，另增 0.368 kWh 损耗。8 台重叠时 IT 同窗增量为 1.600 kW。入口峰值增加 2.098 kW，最大同窗增量为 2.101 kW。')
    p('差额占混合日总量很小，与训练规模有关。单看训练服务器，6.4 kWh 相当于原训练电量的 8.05%。0 和 200 W 均为假设，实际差额的大小和随负载的变化仍需同机实测。',size=10)
    r.begin('气温扰动    /    E5L、E3、E5H','室外升温使制冷需求增大，制冷效率同时下降')
    p('三条曲线的 IT 功率、日射、辅助功率和训练日程逐窗一致。室外温度整体改变 3℃，入口日电量变化约 2%。本日基准气温为 26 至 36℃，全部扰动仍在模型的室外温度范围内。',True)
    f('06_weather','图 6    三档气象分别驱动连续热过程。中图显示制冷用电，底图显示含供配电损耗的入口功率。')
    g([['气象','日移热量 / kWh 热','制冷电量 / kWh','损耗 / kWh','入口 / kWh','峰值 / kW']]+[
      [lab,f"{sum(charts.v(c,'Q_cool_kWth'))/4:,.2f}",*[f'{float(summary[c][k]):,.2f}' for k in ['cooling_kWh','supply_loss_kWh','center_kWh','peak_kW']]] for c,lab in (('E5L','降温 3℃'),('E3','基准'),('E5H','升温 3℃'))],
       [69,111,104,77,83,75],highlight=[2],height=21)
    h('同一热区中的两条作用路径')
    p('围护结构与换气合计传热系数为 1.185 kW/K。温差改变 3 K，每窗热负荷改变 3.555 kW 热，全天相差 85.32 kWh 热。在 13:15，降温、基准和升温对应的制冷能效比分别为 4.330、3.942、3.618，制冷电输入分别为 144.214、159.308、174.564 kW。')
    p('升温时，制冷多耗 330.516 kWh，损耗增加 6.745 kWh。降温时，两项分别减少 326.638 和 6.666 kWh。冷量需求和单位冷量耗电同时随气温改变，因此升降温对日电量的影响略不对称。')
    p('七个情景均从 24℃、初始冷量平衡开始。最大需求为 631.657 kW 热，最大相邻窗变化为 33.882 kW 热，均未触发容量或爬坡限制。室温始终为 24℃，这一结果依赖控制和容量假设。',size=10)
    r.begin('简化方法对照    /    E7','同日 PUE 能配平电量，仍会低估峰值 23.52 kW')
    p('用 E3 完整 IT 曲线分别乘 1.30 和同日入口电量与 IT 电量之比。前者为事前情景参数，后者需要先知道当天的入口电量。两种算法都遗漏了同一 IT 功率下随室外温度变化的制冷用电。',True)
    f('07_pue','图 7    上图为三条入口曲线，下图为两种简化算法相对联合计算的有符号同窗差。')
    g([['简化方法','日电量差 / kWh','峰值差 / kW','平均绝对差 / kW','最大绝对差 / kW'],
       ['固定 1.30','+101.894','-18.925','15.431','27.144'],
       ['同日匹配','0.000','-23.524','15.223','24.717']],
       [100,102,95,110,110],height=21.5)
    h('IT 连续三个刻钟并列，为什么入口只有一个峰')
    g([['起始时间','完整 IT / kW','室外温度 / ℃','制冷 / kW','入口 / kW']]+[
       [a['start'][11:16],*[f'{float(a[k]):.3f}' for k in ('it_kW','T_out_C','cooling_kW','center_kW')]]
        for a in charts.cases['E3'][51:55]],[84,106,108,104,106],height=19.5,highlight=[3])
    p('12:45 至 13:30 的三个刻钟，训练两组重叠，四项推理服务需求也都不变。气温逐窗升高，制冷功率增加 1.534 kW。13:30 起服务 D 的 ρ 从 0.90 降至 0.75，IT 功率下降 8.023 kW，入口随之回落。')
    p('两种固定比值法均在 12:45、13:00 和 13:15 并列达峰。若只报最早时刻，会提前 30 分钟。1.30 在 03:00 高估 27.144 kW，同日匹配在 14:30 低估 24.717 kW。这些偏差反映方法差异，未与现场实测比较。',size=10)
    r.begin('全量对照    /    自然刻钟','七个物理情景的用电特性与同窗差异')
    p('各情景均覆盖 86,400 秒。先汇总同站同窗的平均功率，再求日最大值。日负荷率为日均功率除以最大自然刻钟功率。各物理情景均为单一峰窗。表中峰时取起点，差值均用未舍入值计算。')
    g([['情景','日电量 / kWh','最小 / kW','日均 / kW','峰值 / kW','峰时','峰谷差 / kW','负荷率','日 PUE']]+[
       [c,f"{float(d['center_kWh']):,.2f}",*[f'{float(d[k]):.2f}' for k in ('min_kW','mean_kW','peak_kW')],d['peak_start'][11:16],
        f"{float(d['range_kW']):.2f}",f"{float(d['load_factor']):.2%}",f"{float(d['pue']):.4f}"] for c,d in summary.items()],
       [38,79,59,58,58,46,68,54,54],height=22,sz=8.8,highlight=[3])
    h('日峰变化和最大同窗变化分开计算')
    p('下表前三列差值分别为日电量之差、各自峰值之差和在原峰窗的变化。最后两列给出绝对同窗差的最大值及其时刻。最大幅度对应的正负方向、所有峰窗及相对差见 differences.csv。',size=10)
    g([['对照减基准','电量差 / kWh','峰值差 / kW','原峰窗差 / kW','最大绝对差 / kW','时刻']]+[
        [lab,f"{float(x['delta_kWh']):+.3f}",f"{float(x['delta_peak_kW']):+.3f}",
         f"{float(x['delta_at_base_peak_kW']):+.3f}",f"{float(x['max_abs_kW']):.3f}",x['max_abs_start'][11:16]]
        for lab,x in zip(['E3 减 E1','E4 减 E3','E5L 减 E3','E5H 减 E3','E6 减 E3','固定法减 E3','匹配法减 E3'],delta.values(),strict=True)],
        [89,87,84,90,107,60],height=21.5,sz=9.1)
    h('规划使用时分别看电量和需量')
    p('本次扰动中，改变气温带来的日电量差最大。移动训练时段对峰值的影响大于单向 3℃ 温差，但几乎不改变全天负荷所需电量。固定 PUE 在低温时段高估、在炎热的午间低估，正负差在日统计中部分抵消。')
    p('各对照的扰动尺度不同，不能据此排序一般性的参数敏感度。用 15 分钟平均值也不能推断瞬时冲击、任意连续 900 秒最大值或可靠供电容量。')
    eq('窗电量 = 平均功率 × 有效秒数 / 3,600       日 PUE = 入口日电量 / 完整 IT 日电量')
    p('并列峰容差为 0.00000001 kW。缺失窗口只汇总已知覆盖及对应电量。完整日峰值、日电量和 PUE 留空。相对差以基准量为分母，分母为零时留空。',size=9.8)
    r.begin('技术核验    /    证据与适用条件','已验证程序和情景对照，现场预测精度仍待验证')
    p('六个模块均使用本地原程序。两批从原始输入分别重建，各产生 672 个物理窗口、7 条日汇总和 96 个 PUE 对照窗。随包验收、28 项本地测试和额外分项复核均通过。相同输入的两批结果只用于复现性检查。',True)
    h('核验依据')
    g([['检查对象','对照与结果'],
       ['推理实调','发布点、冻结参考与完整模型三条路径的服务器功率在 96 窗一致。'],
       ['训练库存','按主机汇总。保留原未分配警告，缺少断电依据时整池不计零。'],
       ['全站分项','同窗及全天闭合。检查两批共 9,216 个逐机刻钟及 1,330 处热状态衔接。'],
       ['动态风冷','初温 24.25℃，两窗末温为 24.001569、24.000010℃，与连续计算相符。'],
       ['缺失传播','10:00 首缺 IT，前 40 窗制冷 1,063.183974 kWh，后续无独立初态则停算。'],
       ['计量与异常','覆盖跨站、重复、设备冲突、未知辅助、显式零、单位、并列峰和事件积分。']],
       [100,417],left=(0,1),height=23)
    p('在正常目标、负荷平衡且容量与爬坡约束未触发时，原验收器另以热平衡和额定修正能效比独立复算。预测使用 5 秒原生控制步。额外检查核对了窗口边界和步数，未独立重演所有 5 秒控制动作。',size=10)
    h('证据缺口与建议补测顺序')
    p('第一，取得同站同步的入口、IT 支路、制冷电表、辅助分表、室内外温度及日射。保留设备投切、供电拓扑和时钟信息，先核对损耗与电热归属。选取不同季节及负荷水平的留出日，分别评估刻钟功率、日电量及峰值误差。')
    p('第二，保持推理硬件、服务及并发上限固定，改变真实请求到达率，核实非单调响应能否迁移。同时测量训练节点全部交流进线、GPU 和 CPU 代理，补齐差额、开机空闲、启停与待机。SD-04 尚无联合历史回放，LoRA-04 仅覆盖 4 次完成作业的 13 个刻钟。')
    p('第三，对低负载风冷效率、机外共享设备数量、辅助清单与分支效率分档核实。接入业务专题还需逐服务时序需求与部署、作业起止及占机、卡槽、库存状态和空闲用电来源。年度总量不能唯一确定上述输入。')
    h('哪些数据支持这些判断')
    p('推理发布点与训练档位来自既有预测模型。CPU、机内剩余项、共享设备模板和支路效率是条件输入或工程估计。业务日程、气象、训练差额和断电状态是人工设定。全站曲线由本轮联算产生，平衡式用于核对。上述证据不能代替目标站的独立实测。',size=10)
    h('复核入口与资料来源')
    p('任务依据为 JointPower 第 1 阶段任务书 v1.0。历史模块以研究仓库 3b94d5d0 对应文件和本机实调记录定位。程序 V0.2 目前止于推理服务器交流输入，本研究独立提供 Python 联算接口。训练参数沿用 DOE / NLR / ALLIANCE 数据派生成果，来源 DOI 10.7799/3025227，完整声明见上游副本。',size=9.8)
    p('查看 README.md、audit/ 下三份模块说明、results/run_01/ 下的 evidence.csv 和 review/ 下两份验收回执。正文图件数据见 figures/。技术检查结果供独立科研审查，未作冻结决定。',size=9.8)
    r.finish()

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--out',type=Path,required=True)
    dest=ap.parse_args().out
    dest.mkdir(exist_ok=True,parents=True)
    if any((dest/f).exists() for f in ('report.pdf','report.md','figures')):raise FileExistsError('use a new report directory')
    make(dest)
