"""Prepare a print-only A4 review digest. The report of record is reports/main.md."""
from common import *
from html import escape
import sys
def tab(cols,rows):
    return '<table><thead><tr>'+''.join('<th>'+a+'</th>' for a in cols.split('|'))+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+str(a)+'</td>' for a in row)+'</tr>' for row in rows)+'</tbody></table>'
def txt(num,dec=2,sign=False):
    return (format(float(num),('+' if sign else '')+'.'+str(dec)+'f')).replace('-','−')
def art(pic):
    return '<img src="'+(S/f'figures/{pic}.png').as_uri()+'" alt="'+pic+'">'
def main():
    html=[]
    def page(tag,title,body,src,extra=''):
        n=len(html)+1
        html.append(f"""<article class="{extra}"><header><span><b>算电协同</b>　 /　训练业务功率建模</span><span>第五阶段　·　科研审查稿</span></header>
        <main><div class="kicker">{n:02}　{tag}</div><h1>{title}</h1>{body}</main>
        <footer><span>{src}</span><b>{n:02}　/　06</b></footer></article>""")
    def select(g,**kw):
        found=[x for x in g if all(x[k]==v for k,v in kw.items())]
        assert len(found)==1,kw
        return found[0]
    stats=read(S/'results/scores.csv')
    gains=read(S/'results/gains.csv')
    values=read(S/'registry/candidates.csv')
    def param(m,b):return txt(select(values,model=m,business=b,parameter='full_W')['value'])
    def gain(c,b='all',sch='prior'):
        return select(gains,comparison=c,scheme=sch,period='q15',axis='all' if b=='all' else 'business',level=b,support_set='native')
    def score(m,t='q15',c='single',view='service'):
        return select(stats,comparison=c,scheme='prior',period=t,method=m,support_set=view)
    G=gain('C0-vs-C1')
    h=[]
    for term,code,b in [('业务类别','C0-vs-C1','all'),('　LoRA 子组','C0-vs-C1','LoRA'),('　扩散子组','C0-vs-C1','SD'),('增加节点规模','C1-vs-C2N','all'),('增加首五分钟','C1-vs-C3B300','all')]:
        z=gain(code,b)
        h.append([term,z['paired_jobs'],txt(z['A_W'],3),txt(z['B_W'],3),txt(z['gain_W'],3,True),' / '.join(z[k] for k in ['wins','ties','losses'])])
    cards=''.join(f'<div><span>{name}</span><b>{param(m,b)}</b><small>W / 在运节点</small></div>' for name,m,b in [
        ('平台常值 · 46 次','C0','pooled'),('LoRA 微调 · 21 次','C1','LoRA'),('扩散训练 · 25 次','C1','SD')])
    page('规划结论','估算训练 CPU 功率，先问业务类别',f"""
    <p class="lead">在本批两类训练及参考平台内，确认在运服务器数量就能先估 CPU 分项。若还能问一项，优先区分业务。训练总量和完工时间未知时，仍能按外部日程计算区间电量。</p>
    <div class="cards">{cards}</div>
    <p class="small">参考配置为 Kestrel，双路 AMD EPYC 9554，每机四张 H100 参与同一作业。上列参数取自全样本，用于条件试算。测量口径为双顶层 RAPL 代理，不能代表整机输入。</p>
    <h2>在相同作业上比较新增信息</h2>
    <p>只用目标观测开始前已结束的历史。两种基本方法均有直接历史的 <b>{G['paired_jobs']} 次作业、{G['windows']} 个刻钟</b>中，平均绝对误差从 <b>{txt(G['A_W'])} 降到 {txt(G['B_W'])} W/节点</b>，平均绝对相对误差从 4.70% 降到 2.45%。</p>
    {tab('新增信息|作业数|原 MAE|新 MAE|降幅|胜 / 平 / 负',h)}
    <p class="small">单位为 W/节点。每次作业内按有效秒加权，跨作业等权。每行只用两法直接可比作业。降幅为原 MAE 减新 MAE。其中两行子组按业务拆分，后两项均与业务常值比较。</p>
    <h2>如何选用</h2>
    <p>业务未指定时列业务情景或取平台平均。有业务时优先取相应常值。参与节点数用于合计，不默认修正每台功率。有可信开工时间的 LoRA 可另算首段。</p>
    <aside><b>审查状态　9 项通过，1 项受外部条件限制。</b> 缺真实可读历史、实物身份、开工与第二平台证据。研究结论待审，未冻结或部署。</aside>
    """,'数据源　DOE/NLR/ALLIANCE · S01　　详见 reports/main.md')
    grid=read(S/'results/factors/comparisons.csv')
    same=[[int(x['comparison'].split('_')[1])*4,x['right_jobs']+' / '+x['left_jobs'],x['shared_hosts'],txt(x['mean_diff_W']),txt(x['host_equal_diff_W'])] for x in grid if x['kind']=='business']
    page('计量与比较','不同业务的每机差距，不能当作每卡系数',f"""
    <p class="lead">46 次作业涉及 299 个作业与主机组合，只有 62 个源代号。固定每机四卡及相同总卡档，LoRA 的每节点 CPU 均值较扩散高 11.21 至 23.17 W。</p>
    {art('B04')}
    {tab('总卡数|LoRA / 扩散次数|共用代号数|组均值差 W|同代号差 W',same)}
    <p class="small">差值方向为 LoRA 减扩散。同代号差先在各业务内对同一代号取均值，再对共用代号等权。8 卡时只共用一个代号。不能由跨节点结果推断同机部分卡运行。</p>
    <h2>保留三个计量边界</h2>
    <p>两路顶层计数只相加一次，不叠加 core。全机 CPU 和四卡 GPU 取有效区间交集，分钟和刻钟均需至少 95% 覆盖。每次作业的节点同步求和，缺测不补零。</p>
    <aside>模型、数据管线、卸载策略和作业日期仍可能同时变化。跨业务组差支持分情景估计，不能从中识别卸载单项的因果效应。</aside>
    """,'依据　results/factors/comparisons.csv　·　results/meter/channels.csv')
    page('历史约束','排除重合主机代号后，业务信息仍有价值',f"""
    <p class="lead">先结束且无主机代号交集时，可直接比较 41 次作业，业务常值仍使刻钟 MAE 从 12.03 降到 6.91 W/节点。只看 LoRA 子组，增益变为 −0.11 W。</p>
    {art('C05')}
    <h2>先问这条历史当时是否可用</h2>
    <p>整组留一允许看到更晚的同源作业。严格先结束排除了未来、相等或相交的历史，仍不能证明当时已可读。源代号也不能替代实物资产核验。</p>
    <h2>回退之后的分母会变</h2>
    <p>第一次遇到扩散业务时仅有 5 次 LoRA 历史，回退平台均值。最早两次连平台历史也没有，明确返回未知。可服务的 44 次、323 个刻钟上，业务常值含回退 MAE 为 <b>6.27 W/节点</b>，平均绝对相对误差 2.55%，有符号偏差 +3.56 W/节点。</p>
    <p>实际观测时段内，有 278.67 节点小时可估，另有 6.19 节点小时缺少历史、1.59 节点小时缺同窗有效计量。缺失部分不提供完整合计。</p>
    <aside>加入规模档后，同档直接历史只够 22 次作业。留整档验证时没有原生参数，不列精度。只看可命中的少数样本会掩盖覆盖损失。</aside>
    """,'依据　audit/splits.csv　·　results/gains.csv　·　results/coverage.csv')
    page('反例与单机风险','作业均值接近，单台机器仍有高位风险',f"""
    <p class="lead">同样按业务分组、每折独立估参，对 N10742994 改善 12.57 W/节点，对 N10742981 却退化 8.05 W/节点。两次都属于扩散训练。</p>
    {art('C01')}
    <h2>第二个例子为什么失利</h2>
    <p>目标四台的全程均值为 257.59 W。代号 H24 为 304.63 W，其余三台平均只有 241.92 W。H24 在参与的 9 次多机作业中始终处于组内最高位。业务常值无法提前识别这次的主机组合风险。</p>
    <p>另有 5 次 64 卡 LoRA 作业，作业均值极差只有 1.79 W，作业内逐机极差中位却达 34.79 W。五次都使用了相同的 15 个代号。多次重复不能等同于在大量新机器上测试。</p>
    <h2>GPU 功率差也不能解释 CPU 的全部变化</h2>
    <p>两次 32 卡扩散训练 N10742993 与 N10742994 的第二个完整刻钟，每机四卡功率相差 327.35 W，CPU 仅差 0.20 W。另两次 16 卡扩散训练 N10742983 与 N10742988 的首窗，四卡差 3.93 W，CPU 却相差 21.49 W。</p>
    <aside><b>关注最差单机。</b> 在 43 次共同作业中，加业务后逐台刻钟 MAE 从 13.03 降到 7.70 W，但最差单台单窗绝对误差从 72.75 升到 84.27 W。应单独评价设备上限风险。</aside>
    """,'依据　audit/independent/example_steps.csv　·　results/factors/host_ranges.csv')
    m=[]
    for t,term in [('first','首刻钟'),('later','后续刻钟'),('hour','完整小时'),('full','全程均值')]:
        a,b=[score(k,t) for k in ['C1','C3B300']]
        m.append([term,a['paired_jobs'],txt(a['MAE_W'],3),txt(b['MAE_W'],3),txt(float(a['MAE_W'])-float(b['MAE_W']),3,True)])
    page('时间分辨率','若关心整段电量，不宜统一增加首段',f"""
    <p class="lead">在两法均直接命中的作业中，增加首五分钟分段，LoRA 受益，扩散训练的后续时段却更差。分段试算需要可信开工时间，跨午夜保留原起点。</p>
    {art('C06')}
    {tab('含回退的服务口径|作业数|业务常值 MAE|分段 MAE|降幅 W',m)}
    <p class="small">图中按同业务直接命中，表中为含回退的合计。先结束历史下，完整时段的整组净电量偏差由 +1.084 升到 +1.151 kWh，逐分钟绝差和由 2.181 降至 2.129 kWh。二者不能混用。</p>
    <h2>规划先守住物理边界</h2>
    <p>同机多任务只计一次 CPU。缺少同机混部、部分卡或负担参数时，完整合计留空。每台持续同向高估 10 W，1,000 台合计高估 10 kW，一天多算 240 kWh。</p>
    <aside><b>优先补测</b>　同机同任务固定卡组，单独改变 CPU 卸载，换机重复。同步记录每路 CPU、各 GPU、服务器输入、开工与资料入库时间。此为建议，未开展新实验。</aside>
    """,'依据　results/scores.csv　·　plans/balance.csv　·　reports/interfaces.md')
    source=(S/'audit/NLR_NOTICE.md').read_text(encoding='utf-8-sig')
    cite=source.splitlines()[2]
    license=''.join('<p>'+escape(t.strip())+'</p>' for t in source.split('## Original notice')[1].strip().split('\n\n'))
    page('核查与数据归属','复核结果和资料使用边界',f"""
    <p>本批为回顾性开发验证。151 类独立复核通过，最终空目录复跑的 26 张核心表按键数值差为零。程序合成题与 19 项计划仅验证接口、单位和守恒。跨平台、完整封装、实际历史可读性仍需外部证据。</p>
    <p class="small">完整报告与可追溯结果在 Training/step5/。优先查阅 reports/main.md、reports/review.html 和 audit/acceptance.csv。数据由 DOE/NLR/ALLIANCE 提供。统计与建议由本研究独立形成。</p>
    <div class="credit"><p>{escape(cite)}</p><p><a href="https://data.nlr.gov/submissions/312">NLR 312 · 数据目录</a>　　 <a href="https://data.nlr.gov/node/312/license">原许可</a>　　 <a href="https://doi.org/10.1016/j.adapen.2026.100320">来源论文</a></p></div>
    <div class="license">{license}</div>
    """,'Training_step5　/　科研审查摘要　·　完整声明另见 audit/NLR_NOTICE.md','notice')
    head='<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>训练业务 CPU 功率研究 · 第五阶段科研审查摘要</title><style>'+(S/'src/brief.css').read_text(encoding='utf-8')+'</style></head><body>'
    text('.runtime/view/brief.html',head+''.join(html)+'</body></html>')
if __name__=='__main__':main()
