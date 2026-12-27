"""Preserve the complete comparison and all differing images. Never waive an arithmetic check."""
import hashlib,shutil,sys,json
from pathlib import Path
from PIL import Image,ImageChops
B=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_bytes())
def archive(u):
    assert __debug__
    dst=B/'reproducibility'/u.name
    assert not dst.exists() and u.name.startswith('replay') and u.name[6:].isdigit()
    log=read(u/'summary.json');test=read(u/'comparison.json')
    reference='tests/ui_01/' if u.name in ('replay01','replay02') else 'tests/ui_02/'
    assert len(test)==log['compared']
    assert all(v['exit']==v['expected']for v in read(u/'steps.json'))
    dst.mkdir(parents=True)
    for s in ('steps.json','comparison.json','summary.json'):shutil.copyfile(u/s,dst/s)
    diff=[]
    for r in test:
        n=r['path'];a=B/n.replace('tests/ui/',reference);b=u/'run'/n
        assert sha(a)==r['archive'] and sha(b)==r['replay'],n
        if r['result']=='EXACT':
            assert sha(a)==sha(b);continue
        if r['result']=='UTC_ONLY':
            t1,t2=read(a),read(b)
            t1.pop('utc');t2.pop('utc');assert t1==t2
            shutil.copyfile(b,dst/('repeat_'+a.name))
            continue
        assert r['result']=='INSPECT_IMAGE'and n.startswith('tests/ui/') and n.endswith('.png')
        x,y=(Image.open(k).convert('RGB')for k in (a,b))
        assert x.size==y.size
        d=ImageChops.difference(x,y)
        pix=sum(1 for rgb in d.get_flattened_data() if any(rgb))
        diff.append(dict(path=n,size=x.size,changed_pixels=pix,max_rgb_difference=tuple(y for x,y in d.getextrema()),bbox=d.getbbox()))
        shutil.copyfile(b,dst/('repeat_'+a.name))
    meta=dict(stage=log['status'],browser_steps=read(u/'run/tests/ui/interactions.json')['steps']if log['browser']else None,
           exact_browser_record=sha(u/'run/tests/ui/interactions.json')==sha(B/reference/'interactions.json')if log['browser']else None,
           replay_script=sha(u/'run/src/replay.py'),image_differences=diff,
           guidance='保留原始判定。若图像有差异请另做人眼复核。数据、程序、图形点值和交互内容未获任何容差豁免。')
    if sha(u/'run/src/replay.py')!=sha(B/'src/replay.py'):shutil.copyfile(u/'run/src/replay.py',dst/'replay_source.py.txt')
    (dst/'diagnosis.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2)+'\n','utf8')
    print(meta)
if __name__=='__main__':archive(Path(sys.argv[1]).resolve())
