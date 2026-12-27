"""Post-print textual and link checks. Rendering review is a separate manual step."""
from common import *
from pypdf import PdfReader
from PIL import Image
import importlib.metadata
def main():
    base=B/'reports/Training_step6_exp_1.pdf'
    pdf=PdfReader(base);assert len(pdf.pages)==20
    details=[];urls=set();text=[]
    assert not re.search(r'(file://|[A-Z]:[/\\]|/Users/)',str(pdf.metadata))
    for j,p in enumerate(pdf.pages,1):
        s=p.extract_text()
        assert 'CHECK'not in s and '未签发参数' in s and '算电协同' in s and f'{j:02d}' in s and '20'in s[-3:]
        assert not ('\uFFFD'in s or '\x00'in s)
        assert 590<p.mediabox.width<600 and 840<p.mediabox.height<845
        for v in p.get('/Annots',[]):
            u=v.get_object().get('/A',{}).get('/URI','')
            assert u.startswith('https://')
            urls.add(u)
        text.append(s)
        details.append(dict(page=j,characters=len(s),footer_ok=True,has_content=True))
    assert all(v in ''.join(text)for v in ('288.81','248.81','10,302,889','1,013','已知分项','工况','简化','3,000','30.212','34,599','作业刻钟','47 条','15/15','外部'))
    for i in range(1,16):
        assert ('F%02d'%i)in ''.join(text)
    receipt=dict(result='PASS',path=base.relative_to(B).as_posix(),sha256=sha(base),bytes=base.stat().st_size,
        pypdf=importlib.metadata.version('pypdf'),pages=details,figures=15,distinct_https_links=len(urls),
        agreement='page count, figure IDs, key numbers, Chinese text, link scope and footers; manual layout inspection via Poppler separately')
    save('tests/print.json',receipt)
    print('PDF PASS',len(details),'pages',len(urls),'unique public links')
if __name__=='__main__':main()
