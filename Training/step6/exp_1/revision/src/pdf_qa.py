"""Post-print validation. Optional Python environment with pypdf, pypdfium2 and Pillow."""
import sys,os,re,json,hashlib,importlib.metadata as meta
from pathlib import Path
import pypdf,pypdfium2
from PIL import Image
B=Path(__file__).resolve().parents[1]
preview='--inspect'in sys.argv
p=B/('.runtime/layout/main.pdf'if preview else 'reports/main.pdf')
path=B/('.runtime/layout/check.json' if preview else 'tests/print.json')
out=B/('.runtime/layout/text_check.json'if preview else 'tests/print_text.json')
def norm(txt):return re.sub(r'\s','',txt)
idx=pypdf.PdfReader(p)
f=pypdfium2.PdfDocument(p)
log=json.loads(path.read_bytes())
data=[]
proof=B/('.runtime/proof_draft' if preview else '.runtime/proof');proof.mkdir(exist_ok=True,parents=True)
uris=set()
for i,page in enumerate(idx.pages):
    v=page.extract_text()
    for item in page.get('/Annots',[]):
        spec=item.get_object().get('/A',{})
        if spec.get('/URI'):uris.add(spec['/URI'])
    q=f[i]
    img=q.render(scale=1.44).to_pil().convert('RGB')
    img.save(proof/f'{i+1:02d}.png')
    k=log['checks'][i] if i<len(log['checks'])else dict(title='?')
    s=norm(k['title'])
    data.append(dict(page=i+1,title=s,has_title=s in norm(v),chars=len(norm(v)),footer='STEP6'in norm(v),
       print_width=round(float(page.mediabox.width),2),print_height=round(float(page.mediabox.height),2),replacement=v.count('\ufffd')))
    q.close()
f.close()
r=dict(pages=len(data),versions={x:meta.version(x)for x in ['pypdf','pypdfium2','Pillow']},sources=sorted(uris),
       sha256=hashlib.sha256(p.read_bytes()).hexdigest(),checks=data)
print('PDF',len(data),'URLs',len(uris),'head/foot',[(x['page'],x['chars'],x['has_title'],x['footer'],x['replacement'])for x in data if not x['has_title']or not x['footer']or x['replacement']])
if not preview:
    assert log['pdf']==r['sha256'] and len(data)==20 and not log['overflow']
    assert all(x['has_title'] and x['footer'] and x['chars']>320 and not x['replacement'] and abs(x['print_width']-595)<1 and abs(x['print_height']-842)<1 for x in data)
    assert len(uris)==5 and all(x.startswith('https://')for x in uris)
    assert not out.exists()
out.write_bytes((json.dumps(r,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
