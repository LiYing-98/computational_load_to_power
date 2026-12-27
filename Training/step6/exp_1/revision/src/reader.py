"""Build a fully local responsive reading version. The same source text is used in print."""
from pathlib import Path
import re,html,base64,mistune,sys,hashlib
B=Path(__file__).resolve().parents[1]
def build():
    f=B/'reports/main.md'
    text=f.read_text(encoding='utf-8').strip()
    title, *parts=text.split('\n## ')
    title=title.split('# ',1)[1].strip()
    assert title and len(parts)==20
    parse=mistune.create_markdown(escape=True,plugins=['table'])
    groups=['审查摘要','数据与版本','R01   计量边界','R01   分项核对','R02   设备资料','R02   容量比较','R02   支路临界','R02   适用范围',
            'R03   观察记录','R03   时序复算','R03   分项替换','R03   曲线覆盖','R03   非线性','R03   分项误差','R04   精度修复',
            'R04   规划影响','R05   终态审查','R06   程序修订','R06   验收结果','科研建议']
    nav=[];sections=[]
    for i,part in enumerate(parts,1):
        head,body=part.split('\n',1)
        name=f'{i:02d}'
        nav.append(f'<a href="#s{name}"><b>{name}</b><span>{head}</span></a>')
        paras,links=body.strip().rsplit('\n\n',1)
        assert links.startswith('['),links[:40]
        content=parse(paras)
        content=content.replace('<table>', '<div class="scroll"><table>').replace('</table>','</table></div>')
        def image(m):
            filename=m[1];assert filename.startswith('../figures/')
            p=f.parent/filename
            url='data:image/png;base64,'+base64.b64encode(p.read_bytes()).decode()
            return f'<figure><a href="{filename}" aria-label="打开图件原图"><img src="{url}" alt="{m[2]}"></a></figure>'
        content=re.sub(r'<p><img src="([^"]+)" alt="([^"]+)"\s*/?></p>',image,content)
        assert '<p><img' not in content
        lead=('<h1>'+title+'</h1>')if i==1 else ''
        sections.append(f'''<article class="sheet" id="s{name}" aria-label="{head}">
<header><span><i></i> 算电协同　/　训练业务功率建模</span><span>{groups[i-1]}</span></header>
<div class="body">{lead}<h2><span>{name}</span>{head}</h2>
{content}
</div>
<div class="refs">{parse(links)}</div>
<footer><span>TRAINING　/　STEP 6　/　EXP 1　　专项修订　·　科研审查稿</span><span>2026.12.27　　<b>{name}</b> / {len(parts)}</span></footer>
</article>''')
    template='''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none';">
<title>标题替换</title><style>样式替换</style></head><body>
<div class="bar"><a href="#s01" class="logo"><i></i> 训练业务 <span> /　专项修订</span></a>
<div><a href="#contents">目录</a><a href="main.pdf">打印版</a><a href="interface.md">接口</a><a class="button" href="decision.html">离线试算 ↗</a></div></div>
<div class="layout"><nav id="contents" aria-label="报告目录"><p>研究报告　/　20 节</p>导航替换</nav>
<main>内容替换</main></div>
</body></html>'''
    ret=template.replace('标题替换',title).replace('样式替换',(B/'src/reader.css').read_text('utf8')).replace('导航替换',''.join(nav)).replace('内容替换','\n'.join(sections))
    assert ret.count('data:image/png;base64,')==7
    outfile=f.with_suffix('.html')
    outfile.write_bytes(ret.encode('utf8'))
    print('report',len(parts),len(ret),hashlib.sha256(outfile.read_bytes()).hexdigest())
if __name__=='__main__':build()
