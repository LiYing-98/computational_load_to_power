"""Make a paginated print source from the same 15 embedded figures and complete Chinese reader."""
from common import *
from bs4 import BeautifulSoup
import html
def build():
    doc=BeautifulSoup((B/'reports/main.html').read_text('utf8'),'html.parser')
    a=doc.article.find_all(recursive=False)
    assert len(a)==108
    for im in doc.find_all('img'):
        if im.get('src'):del im['loading']
    for link in doc.find_all('a'):
        if not link['href'].startswith('https://'):
            link.name='span';del link['href']
            link['class']='source'
    a[12].find('strong').insert_before(doc.new_tag('br'))
    a[7].clear()
    a[7].append('离线入口见 reports/main.html 和 reports/decision.html。蓝色资料名可在网页版定位。')
    a[38].find_all('th')[0].string='12 V + 54 V'
    a[38].find_all('th')[1].string='12 V 输出'
    a[38].find_all('th')[5].string='R_proxy'
    a[38].find_all('td')[-1].string='每只 150.945 W，低于下限'
    ranges=[(1,8),(8,14),(14,20),(20,24),(24,30),(30,35),(35,41),(41,45),(45,51),(51,56),(56,61),
            (61,69),(69,75),(75,80),(80,85),(85,92),(92,96),(96,103),(103,106),(106,108)]
    topics=['研究结论','T01　容限分配','T01　容量临界点','T01　偏差与峰值','T02　供电边界','T03　实装证据','T03　分路情景',
        'T03　配置对照','T04　组件时序','T04　作业身份','T04　进线缺证','T05　方案比较','T05　输入增益','T05　双时钟压缩','T05　长记录',
        'T05 / T06　证据与接口','T06　日程与交集','科研审查　验收与停止条件','附图　Kestrel','附图　Eagle']
    leads={7:'不同分路假设下的可部署台数',9:'组件共同支持与调度记录',10:'进线记录仍是整机计量的缺口',14:'长任务的漏峰风险不能按短任务估计',19:'附　双时钟初始案例与负差反例'}
    annotations={1:'3,000 W × 3% − 30 W − 10 W = 50 W。这个值约束剩余项误差。下一页的 288.81 W 则约束剩余项功率水平。',
     3:'对照判据　双边峰高相同，仍须检查实际峰值发生的时刻。只有整段均值时，不能给出刻钟峰值结论。',
     6:'补证优先级　若只能新增一个量，先测目标机全部输入端的同步有功电量，再核实同一负载下各轨实际分担。',
     8:'凡计入小时的刻钟都要先满足完整名义时长。满足有效秒数的短尾依旧保留在共同观测段内，不升级为合格刻钟。',
     13:'两种解释只在共同完整窗内比较。不能按曲线平滑性或是否出现负差决定时钟。',
     16:'未知节点小时是无法构成整机功率的占用支持。已知分项即使能积分，整机覆盖也可能为零。',
     18:'两幅曲线分别检查最长共同跨度和未满 900 秒的双机尾段。可见 GPU 和 CPU 代理，不具备整机进线。',
     19:'两条记录都由作者终表保留。L 和 Z 产生的差额可能方向不同。完整性判据及原始定位见 figures/index.csv。'}
    pieces=[]
    for j,((start,stop),topic) in enumerate(zip(ranges,topics,strict=True)):
        lead=''
        if j==0:
            lead='<div class="head"><small>面向电力规划的训练服务器功率研究</small><h1>'+doc.h1.get_text()+'</h1><div class="stats">'+''.join('<div>'+v.decode_contents()+'</div>' for v in doc.select('.meta > div'))+'</div></div>'
        if j in leads:lead='<h2>'+leads[j]+'</h2>'
        content=''.join(str(x)for x in a[start:stop])
        if j==3:
            bias=rows(B/'results/effects.csv')
            cells=[]
            for n in (1,10,1000):
                bucket=[x for x in bias if int(x['hosts'])==n and float(x['per_host_bias_W'])==50]
                assert len(bucket)==3
                line=[n]+[float(bucket[0]['system_bias_kW'])]+[float(x['delta_kWh']) for x in sorted(bucket,key=lambda r:float(r['duration_s']))]
                cells.append('<tr>'+''.join('<td>'+format(x,',.6g')+'</td>'for x in line)+'</tr>')
            content+='<table><thead><tr><th>台数</th><th>偏高 kW</th><th>刻钟 kWh</th><th>小时 kWh</th><th>全年 kWh</th></tr></thead><tbody>'+''.join(cells)+'</tbody></table><small>每台持续偏高 50 W，年度按满占用折算。数据见 results/effects.csv。</small>'
        if j in annotations:content+='<div class="note">'+annotations[j]+'</div>'
        top='<header><span>算电协同　/　TRAINING STEP 6　/　EXP 1</span><b>'+topic+'</b></header>'
        foot=f'<footer><span>2026.12.27　·　提交科研审查　·　未签发参数</span><b>{j+1:02}　/　20</b></footer>'
        pieces.append('<section>'+top+'<main><article>'+lead+content+'</article></main>'+foot+'</section>')
    body=(B/'src/print_layout.html').read_text('utf8').replace('{{PAGES}}','\n'.join(pieces))
    out=B/'.runtime/print.html'
    out.parent.mkdir(exist_ok=True)
    out.write_bytes(body.encode())
    print('print input',len(pieces),body.count('<figure'))
if __name__=='__main__':build()
