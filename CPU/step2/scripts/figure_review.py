"""Check renderings, trace files and all source hashes. Produce contact sheets for manual inspection."""
from common import *
from PIL import Image,ImageDraw
from functools import lru_cache
import xml.etree.ElementTree as ET
digest=lru_cache(None)(sha)
def run():
    base=R/'figures'
    names=['measurement','states','association','temporal','simplification']
    frame=pd.concat([pd.read_csv(base/n/'figure_index.csv') for n in names],ignore_index=True)
    assert frame.figure_id.is_unique and frame.png.is_unique
    assert set(frame.png)=={p.relative_to(R).as_posix() for n in names for p in (base/n).glob('*.png')}
    records=[]
    for j,r in enumerate(frame.itertuples()):
        assert r.script_sha256==digest(R/r.script),(r.figure_id,r.script)
        for k,h in zip(r.source.split(';'),r.source_sha256.split(';'),strict=True):
            assert digest(R/k)==h,(r.figure_id,k)
        if not j%20:canvas=Image.new('RGB',(1600,1360),'white')
        x=(j%4)*400;y=((j%20)//4)*272
        with Image.open(R/r.png) as im:
            im.load()
            width,height=im.size
            assert width>1300 and height>650 and np.std(np.asarray(im.convert('L').resize((200,140))))>6
            im.thumbnail((397,248));canvas.paste(im,(x,y))
        ImageDraw.Draw(canvas).text((x+2,y+249),r.figure_id,'black')
        if j%20==19 or j==len(frame)-1:canvas.save(R/f'.runtime/sheet{j//20}.png')
        assert ET.parse(R/r.svg).getroot().tag.endswith('svg')
        records.append(dict(figure_id=r.figure_id,png_sha256=digest(R/r.png),svg_sha256=digest(R/r.svg),width=width,height=height))
    csv(frame,base/'figure_index.csv')
    (base/'source').mkdir(exist_ok=True)
    csv(pd.DataFrame(records),base/'source/render_checks.csv')
    print(len(frame))
if __name__=='__main__':run()
