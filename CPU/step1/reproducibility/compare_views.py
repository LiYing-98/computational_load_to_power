"""Check a finished replay --with-views directory against the sealed viewing copies."""
from pathlib import Path
import re
import json
import base64
import hashlib
import sys

ROOT=Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(path.read_bytes())


def charts(path):
    html=path.read_text(encoding='utf-8')
    return [hashlib.sha256(base64.b64decode(x)).hexdigest() for x in
            re.findall(r'src="data:image/png;base64,([^"]+)"',html)]


def compare(base):
    if not __debug__ or base==ROOT:
        raise ValueError('Compare a distinct replay directory with assertions enabled.')
    counts={}
    for suffix in ['.csv','.png','.svg']:
        files=sorted((ROOT/'figures').rglob('*'+suffix))
        counts[suffix]=sum(p.read_bytes()==(base/p.relative_to(ROOT)).read_bytes() for p in files)
        assert counts[suffix]==len(files)
    books={}
    for p in sorted((ROOT/'reproducibility').glob('*_verification.json')):
        a,b=read(p),read(base/p.relative_to(ROOT))
        for info,side in ((a,ROOT),(b,base)):
            assert hashlib.sha256((side/info['file']).read_bytes()).hexdigest()==info.pop('sha256')
        assert a==b
        books[a['file']]=dict(checked_cells=a['checked_values'],sheets=len(a['sheets']))
    notes={}
    for p in sorted((ROOT/'notebooks').glob('*.html')):
        other=base/p.relative_to(ROOT)
        embedded=charts(p)
        assert embedded and embedded==charts(other)
        def code(path):
            return [(c['source'],c['execution_count'],c['outputs']) for c in read(path.with_suffix('.ipynb'))['cells']
                    if c['cell_type']=='code']
        assert code(p)==code(other)
        notes[p.name]=dict(identical_embedded_images=len(embedded),identical_code_and_outputs=len(code(p)))
    assert len(notes)==2 and len(books)==4
    return dict(status='completed',figure_tree_byte_matches=counts,
                workbook_value_verification=books,notebook_checks=notes)


if __name__=='__main__':
    print(json.dumps(compare(Path(sys.argv[1]).resolve()),ensure_ascii=False,indent=2))
