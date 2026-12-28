"""Build a non-recursive local review package or verify a package against this tree."""
import argparse
import csv
import gzip
import hashlib
import json
import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = 'Training_step7_revision_review.zip'
def digest(b):
    return hashlib.sha256(b).hexdigest()

def tab(f):
    with f.open(encoding='utf-8-sig', newline='') as s:
        return list(csv.DictReader(s))

def files():
    items = {}
    for f in sorted(ROOT.rglob('*')):
        rel = f.relative_to(ROOT).as_posix()
        if rel.startswith('review/') or '__pycache__' in f.parts or f.suffix == '.pyc':
            continue
        assert not f.is_symlink()
        if not f.is_file():
            continue
        assert f.suffix in {'.md','.json','.jsonl','.png','.csv','.py','.sha256','.gz'}, rel
        b = f.read_bytes()
        if f.suffix != '.png':
            data = gzip.decompress(b) if f.suffix == '.gz' else b
            txt = data.decode('utf-8-sig')
            assert not re.search(r'(?i)(?<![a-z])[a-z]:[\\/]|/(?:Users|home)/|AppData[\\/]',txt),rel
            if f.suffix == '.md':
                for path in re.findall(r'\]\(([^()]+)\)',txt):
                    if '://' not in path:
                        target = (f.parent/path.split('#')[0]).resolve()
                        assert target.is_relative_to(ROOT) and target.exists(), (rel,path)
        items[rel] = {'path':rel, 'bytes':str(len(b)), 'sha256':digest(b)}
    return items

def audit(items):
    def obj(path):
        return json.loads((ROOT/path).read_bytes())
    for k,v in obj('audit/protocol_lock.json')['files'].items():
        assert items['audit/'+k]['sha256'] == v
    for k,v in obj('tests/official/cal_run.json')['files_sha256'].items():
        assert items[k]['sha256'] == v, k
    for row in tab(ROOT/'audit/runtime_files.csv'):
        assert items[row['path']]['sha256']==row['sha256']
    assert obj('audit/finish.json')['unchanged']
    assert obj('tests/official/commands.json')['entry_sha256']==items['prototype/run.py']['sha256']
    assert obj('tests/official/history_comparison.json')['file_sha256']==items['audit/landmarks.csv']['sha256']
    for n, count in [('rebuild',93),('receipt_repeat',22)]:
        data = tab(ROOT/('audit/'+n+'.csv'))
        assert len(data)==count
        for row in data:
            assert row['same_bytes']=='True' and items[row['path']]['sha256']==row.get('replay_sha',row.get('replay_sha256')), row['path']
    decisions = tab(ROOT/'audit/acceptance.csv')
    assert [r['task'] for r in decisions]==['R0'+str(i) for i in range(1,7)]
    for row in decisions:
        assert all(row.values()) and all(x in items for x in row['evidence_path'].split('|'))
    assert len(tab(ROOT/'audit/landmarks.csv'))==30
    assert len([p for p in items if p.endswith('.png')])==16
    assert len(tab(ROOT/'tests/boundary.csv'))==35
    return True

def archive(out, items):
    out.mkdir(parents=True, exist_ok=False)
    with zipfile.ZipFile(out/NAME, 'x', compression=zipfile.ZIP_DEFLATED) as z:
        for rel in items:
            info = zipfile.ZipInfo(rel, (2026,12,28,0,0,0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, (ROOT/rel).read_bytes())
    with (out/'files.csv').open('x',encoding='utf-8-sig',newline='') as stream:
        w=csv.DictWriter(stream, ['path','bytes','sha256'],lineterminator='\n')
        w.writeheader()
        w.writerows(items.values())
    (out/'SHA256SUMS').write_text(''.join(digest((out/k).read_bytes())+'  '+k+'\n'
                                          for k in (NAME,'files.csv')),encoding='ascii',newline='\n')

def verify(out, items):
    assert tab(out/'files.csv')==list(items.values())
    checks=(out/'SHA256SUMS').read_text('ascii').splitlines()
    assert checks==[digest((out/k).read_bytes())+'  '+k for k in (NAME,'files.csv')]
    with zipfile.ZipFile(out/NAME) as z:
        assert z.namelist()==list(items) and z.testzip() is None
        for name in z.namelist():
            assert digest(z.read(name))==items[name]['sha256'],name
    print('Verified',len(items),'files,',sum(int(v['bytes']) for v in items.values()),'bytes.')
    print(checks[0])

if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Run without -O')
    parser=argparse.ArgumentParser()
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--check',type=Path)
    group.add_argument('--build',action='store_true')
    args=parser.parse_args()
    items=files()
    audit(items)
    folder=ROOT/'review' if args.build else args.check.resolve()
    if args.build:
        archive(folder,items)
    verify(folder,items)
