"""Read the finished PDF independently from the browser renderer and verify data credit and text."""
from pathlib import Path
import re,hashlib,json,sys,importlib.metadata
import pypdfium2 as pdfium
from pypdf import PdfReader
from datetime import datetime
S=Path(__file__).resolve().parents[1]
target=S/'reports/brief.pdf';build='--copy' in sys.argv
tmp=S/'.runtime/view'
p=tmp/'brief.pdf' if build else target
pdf=pdfium.PdfDocument(p)
doc=PdfReader(p)
assert len(pdf)==len(doc.pages)==6
def simple(t):
    return ''.join(x for x in t if not x.isspace()).replace('−','-')
need=[['估算训练','本批两类训练','250.11','260.30','241.56','309','6.01','11.41'],['不同业务','62','23.17','11.21'],['排除重合主机代号后','41','6.91','6.27','2.55%'],['单台机器','每折独立估参','N10742981','H24','84.27'],['若关心','240','2.129'],['复核结果','Dataset License','10.7799/3025227','OF THE DATA.']]
notes=(S/'audit/NLR_NOTICE.md').read_text(encoding='utf-8-sig').split('## Original notice')[1]
stats=[]
for n,page in enumerate(pdf):
    textpage=page.get_textpage()
    t=textpage.get_text_bounded()
    missing=[x for x in need[n] if simple(x) not in simple(t)]
    assert not missing,(n+1,missing,t[:240])
    assert simple('%02d / 06'%(n+1)) in simple(t),n
    if n==5:
        assert simple(notes) in simple(t),'license text mismatch'
    assert 594<page.get_width()<597 and 840<page.get_height()<844
    assert not any(x in t for x in ('\ufffd','file:///','about:blank'))
    assert not re.search(r'(?i)\b[a-z]:[\\/]',t),n
    if build:page.render(scale=1.05).to_pil().save(tmp/('p%d.png'%(n+1)))
    stats.append(dict(page=n+1,width=page.get_width(),height=page.get_height(),chars=len(t),text_checks=need[n],status='PASS'))
    textpage.close()
pdf.close()
h=hashlib.sha256(p.read_bytes()).hexdigest()
result=dict(status='PASS',sha256=h,pages=stats,license='all terms verified against audit/NLR_NOTICE.md after whitespace normalization',
            pypdf=importlib.metadata.version('pypdf'),pdfium=importlib.metadata.version('pypdfium2'))
if build:
    target.write_bytes(p.read_bytes())
    assert target.read_bytes()==p.read_bytes()
    (S/'reproducibility/brief.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
else:assert h==json.loads((S/'reproducibility/brief.json').read_bytes())['sha256']
print('PDF',len(stats),'pages',result['status'],p.stat().st_size,h)
