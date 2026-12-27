"""Bind the six already written study notes, fold estimates and original figures in an offline reader."""
from common import *
from html import escape
import re,html
import mistune,bs4
from bs4 import BeautifulSoup
pages={'main':'结论与取舍','observations':'计量与曲线','validation':'验证与反例',
       'external':'公开证据与补采','interfaces':'规划与计量接口','metric_guide':'统计口径'}
titles=['LoRA · 2 节点','LoRA · 4 节点','LoRA · 8 节点','LoRA · 16 节点','扩散 · 1 节点','扩散 · 2 节点','扩散 · 4 节点','扩散 · 8 节点','扩散 · 16 节点',
        '启动和第二个刻钟','逐机读数与均值','稳定与持续台阶','两台高位主机','扩散长时波动','业务和规模','CPU 与 GPU 变化',
        '业务字段的收益与损失','按业务分段','同业务加规模','合并业务分段','历史限制','首段修正与业务','容限敏感性']
def wrap(t):return '<div class="table-wrap">'+t+'</div>'
def navlink(k,t):return '<a href="#'+k+'">'+t+'</a>'
def doc(k,md):
    m=(S/'reports'/(k+'.md')).read_text(encoding='utf-8')
    page=BeautifulSoup(md(m),'html.parser')
    for a in page.find_all('a'):
        u=a.get('href','')
        if u.endswith('.md') and u[:-3] in pages:a['href']='#'+u[:-3]
        elif u.startswith('https://'):a['target']='_blank';a['rel']='noopener'
    for t in page.find_all('table'):
        tag=page.new_tag('div');tag['class']='table-wrap';t.wrap(tag)
    for i in page.find_all('img'):
        tag=page.new_tag('a');tag['href']=i['src'];tag['target']='_blank';i['loading']='lazy';i.wrap(tag)
    for i,h in enumerate(page.find_all('h2')):h['id']=k+'-'+str(i)
    return '<section id="'+k+'"><div class="overline">训练业务 CPU 研究　/　'+pages[k]+'</div>'+str(page)+'</section>'
def bundle():
    methods=['C0','C1','C2N','C3B300','C3P300']
    L={(z['scheme'],z['run_id'],z['method']):z for z in read(S/'results/job_scores.csv') if z['method'] in methods and z['period']=='q15'}
    panels=keyed(S/'figures/panels.csv')
    times=keyed(S/'audit/groups.csv')
    tbl={}
    for f in sorted(read(S/'audit/folds.csv'),key=lambda r:times[r['run_id']]['start_local']):
        s=f['scheme'];j=f['run_id'];r=times[j]
        row=[j,r['business'],int(r['node_count']),r['start_local'][:19],int(f['n_history']),int(f['shared_hosts']),panels[j]['figure_id'],f['history']]
        for m in methods:
            x=L[s,j,m]
            row.append([x['executed_method'],x['branch'],int(x['param_jobs'] or 0),int(x['windows']),x['fallback_reason']]+[round(float(x[k]),6) if x[k] else None for k in ['MAE_W','MAPE_pct','bias_W','group_net_kWh','host_MAE_W']])
        tbl.setdefault(s,[]).append(row)
    assert len(tbl)==8 and all(len(v)==46 for v in tbl.values())
    return json.dumps(tbl,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')
def deck():
    css=(S/'src/review.css').read_text(encoding='utf8')
    js=(S/'src/review.js').read_text(encoding='utf8')
    md=mistune.create_markdown(escape=True,plugins=['table'])
    d={k:doc(k,md) for k in pages}
    figs=read(S/'figures/index.csv')
    assert len(titles)==len(figs)
    gallery=''.join('<a target="_blank" class="tile" href="../'+x['path']+'"><img loading="lazy" alt="'+title+'" src="../'+x['path']+'"><span>'+x['figure_id']+'　'+title+'</span></a>' for x,title in zip(figs,titles))
    acc=read(S/'audit/acceptance.csv')
    assert all(x['status'] in ('PASS','BLOCKED') for x in acc)
    verdict=''.join('<tr>'+''.join('<td>'+escape(x[t])+'</td>' for t in ['task','name'])+'<td class="'+x['status']+'">'+x['status']+'</td><td>'+escape(x['limitation'])+'</td><td><a href="../'+x['evidence']+'">查证据</a></td></tr>' for x in acc)
    nav={'main':pages['main'],'lookup':'逐折查验','observations':pages['observations'],'validation':pages['validation'],'external':pages['external'],'interfaces':pages['interfaces'],'gallery':'图件总览','metric_guide':pages['metric_guide'],'audit':'逐项验收'}
    src=(S/'src/review.html').read_text(encoding='utf8')
    z={'css':css,'nav':''.join(navlink(k,v) for k,v in nav.items()),'js':js,'data':bundle(),'gallery':gallery,'verdict':verdict,**d}
    result=re.sub(r'@@(\w+)@@',lambda m:z[m[1]],src)
    assert '@@' not in result
    return result
if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser();ap.add_argument('--write',action='store_true');arg=ap.parse_args()
    body=deck()
    if arg.write:text('reports/review.html',body)
    else:assert (S/'reports/review.html').read_text(encoding='utf8').strip()==body.strip()
    print('offline reader',len(body),'mistune',mistune.__version__,'beautifulsoup4',bs4.__version__)
