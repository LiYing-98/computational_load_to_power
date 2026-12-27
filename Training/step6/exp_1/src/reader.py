"""Reader with embedded figures, sticky contents and relative links to evidence. No network calls."""
from common import *
import base64, html, mistune
from bs4 import BeautifulSoup
def render():
    main=(B/'reports/main.md').read_text(encoding='utf8')
    parse=mistune.create_markdown(escape=True,plugins=['table'])
    doc=BeautifulSoup(parse(main),'html.parser')
    title=doc.h1.get_text()
    doc.h1.decompose()
    doc.p['class']='subtitle'
    nav=[]
    for i,node in enumerate(doc.find_all('h2')):
        node['id']='section-'+str(i)
        title0=re.sub(r'^\d\s+|　T\d{2}$','',node.get_text()).strip()
        nav.append(f'<a href="#section-{i}"><span>{i:02}</span> {html.escape(title0)}</a>')
    assert len(nav)==8
    for node in doc.find_all('table'):
        node.wrap(doc.new_tag('div',attrs={'class':'scroll'}))
    for link in doc.find_all('a'):
        if link.get('href','').startswith('https://'):link['rel']='noreferrer'
    def embed(src):
        return 'data:image/png;base64,'+base64.b64encode(src.read_bytes()).decode()
    figures=[]
    for p in doc.find_all('img'):
        src=(B/'reports'/p['src']).resolve()
        assert src.parent==B/'figures' and src.suffix=='.png'
        figures.append(src.stem)
        root=p.parent if p.parent.name=='p' else p
        wrapper=doc.new_tag('figure',id='fig-'+src.stem)
        root.replace_with(wrapper)
        p['src']=embed(src)
        p['loading']='lazy'
        p['tabindex']='0'
        wrapper.append(p)
        cap=doc.new_tag('figcaption')
        cap.string=f"{src.stem}　{p['alt']}"
        wrapper.append(cap)
    # The four supplementary figures referenced in the text remain available offline as well.
    for p in doc.find_all('a',href=True):
        if re.fullmatch(r'\.\./figures/F\d\d\.png',p['href']):p['href']='#fig-'+Path(p['href']).stem
    add=[]
    for r in rows(B/'figures/index.csv'):
        if r['id']not in figures:
            src=B/r['path'];ident=r['id'];desc=html.escape(r['title'])
            add.append(f'<figure id="fig-{ident}"><img tabindex="0" src="{embed(src)}" loading="lazy" alt="{desc}"><figcaption>{ident}　{desc}</figcaption></figure>')
            figures.append(ident)
    assert sorted(figures)==[f'F{i:02}' for i in range(1,16)]
    page=(B/'src/reader.html').read_text(encoding='utf-8')
    for key,repl in [('TITLE',html.escape(title)),('NAV',''.join(nav)),('MAIN',str(doc)),('EXTRA',''.join(add))]:
        page=page.replace('{{'+key+'}}',repl)
    out=at('reports/main.html')
    out.write_bytes(page.replace('\r\n','\n').encode('utf-8'))
    print(len(page),'characters,',len(figures),'figures,',len(doc.find_all('table')),'tables')
if __name__=='__main__':render()
