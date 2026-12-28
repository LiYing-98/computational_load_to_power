"""Optional, non-computational report export. Needs ReportLab and CJK TrueType fonts."""
import argparse
import csv
import os
import re
from functools import lru_cache
from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics as fm
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from failure_plot import draw

W,H=A4
M=40
D=W-M*2
NAVY="#133849"
TEAL="#046F67"
TEXT="#243F4E"
LIGHT="#EDF6F4"
MUTED="#526D79"
ORANGE="#A0471D"
SLATE="#F2F5F7"
REG,BOLD="cn","bold"
records=set()
bad_start="，。？、！］）】》,.)%℃；："
bad_end="（［【《("


@lru_cache(maxsize=80000)
def width(s,size,font=REG):
    return fm.stringWidth(s,font,size)


def clean(s):
    s=re.sub(r"\[([^\]]+)\]\([^)]+\)",r"\1",s)
    return s.replace("**","").replace(chr(96),"").replace("→"," → ").replace("−","-").replace("  →  "," → ")


def wrap(s,w,size,font):
    rows=[]
    line=""
    for tok in re.findall(r"[a-zA-Z0-9_.%/-]+|.",s):
        if width(line+tok,size,font)>w-6 and line.strip():
            last=""
            if tok[0] in bad_start:
                if width(line+tok,size,font)<=w:
                    line+=tok
                    continue
                last,line=line[-1:],line[:-1]
            if line and line[-1] in bad_end:
                last,line=line[-1]+last,line[:-1]
            rows.append(line.rstrip())
            line=last+tok.lstrip()
        else:
            line+=tok
    if line: rows.append(line.rstrip())
    return rows


def txt(c,x,y,s,size=10,color=TEXT,font=REG,right=False):
    records.update((font,t)for t in s if not t.isspace())
    if right:x-=width(s,size,font)
    if x<18 or x+width(s,size,font)>W-19:
        raise ValueError(("outside page",s))
    c.setFillColor(HexColor(color))
    c.setFont(font,size)
    c.drawString(x,H-y,s)


def fill(c,x,top,w,h,color):
    c.setFillColor(HexColor(color))
    c.rect(x,H-top-h,w,h,stroke=0,fill=1)


def graph(c,y,rows):
    def stroke(points,color,weight):
        c.setStrokeColor(HexColor(color))
        c.setLineWidth(weight)
        p=c.beginPath()
        for i,(x,z) in enumerate(points):
            (p.moveTo if i==0 else p.lineTo)(M+x,H-y-z)
        c.drawPath(p,stroke=1,fill=0)
    draw(rows,stroke,lambda x,z,s,sz,col:txt(c,M+x,y+z,s,sz,col),
         lambda x,z,w,h,col:fill(c,M+x,y+z,w,h,col))


def blocks(lines):
    i=0
    while i<len(lines):
        z=lines[i]
        if z.startswith("|"):
            a=[]
            while i<len(lines) and lines[i].startswith("|"):
                data=[clean(t.strip()) for t in lines[i].strip("|").split("|")]
                if not set(data[0])<=set(":-"):a.append(data)
                i+=1
            yield "table",a
        elif z.startswith(chr(96)*3):
            a=[]
            i+=1
            while not lines[i].startswith(chr(96)*3):
                a.append(lines[i])
                i+=1
            yield "code",a
            i+=1
        else:
            i+=1
            if z.startswith("### "):yield "heading",clean(z[4:])
            elif z.startswith("> "):yield "lead",clean(z[2:])
            elif z.startswith("!["):yield "graph",None
            elif z.startswith("证据见"):yield "source",clean(z)
            elif z.strip():yield "paragraph",clean(z)


def body(c,items,rows,scale):
    y=108
    for typ,z in items:
        if typ=="heading":
            y+=15*scale
            if c:txt(c,M,y,z,12*scale,TEAL,BOLD)
            y+=7*scale
        elif typ=="graph":
            if c:graph(c,y,rows)
            y+=175
        elif typ=="table":
            # Allocate by measured text width and retain every label and unit.
            col=[max(width(a[i],1,BOLD if j==0 else REG)for j,a in enumerate(z)) for i in range(len(z[0]))]
            fs=min(9.8*scale,(D-len(col)*13)/sum(col))
            extra=(D-sum(col)*fs)/len(col)
            high=22.5*scale
            left=[M]
            for w in col:left.append(left[-1]+fs*w+extra)
            for j,data in enumerate(z):
                if c:
                    fill(c,M,y,D,high,NAVY if not j else (SLATE if j%2 else "#FAFCFC"))
                    for i,tag in enumerate(data):
                        font=BOLD if not j else REG
                        num=i>0 and all(re.fullmatch(r"[-+0-9., /]+",q[i])for q in z[1:])
                        x=left[i+1]-extra/2 if num else left[i]+extra/2
                        txt(c,x,y+high*.5+fs*.34,tag,fs,"#FFFFFF" if not j else TEXT,font,num)
                y+=high
            if c:
                fill(c,M,y,D,.65,"#B5C5CA")
                print("Table font",round(fs,2))
            y+=9*scale
        elif typ=="code":
            fs=min(9.2*scale,(D-22)/max(width(l,1) for l in z))
            if c:fill(c,M,y,D,(len(z)*15+14)*scale,SLATE)
            y+=7*scale
            for line in z:
                if c:txt(c,M+10,y+11*scale,line,fs,NAVY)
                y+=15*scale
            y+=15*scale
        else:
            lead=typ=="lead"
            source=typ=="source"
            fs=(11.25 if lead else (8.65 if source else 10.25))*scale
            font=BOLD if lead else REG
            lines=wrap(z,D-(26 if lead else 0),fs,font)
            pitch=fs*(1.6 if lead else 1.57)
            if lead:
                h=len(lines)*pitch+16*scale
                if c:
                    fill(c,M,y,D,h,LIGHT)
                    fill(c,M,y,3.2,h,TEAL)
                y+=8*scale
            for line in lines:
                if c:txt(c,M+(13 if lead else 0),y+fs*1.08,line,fs,
                         TEAL if lead else (MUTED if source else TEXT),font)
                y+=pitch
            y+=(17 if lead else 8)*scale
    return y


def render(dest,root,fonts):
    for tag,path in zip((REG,BOLD),fonts):
        fm.registerFont(TTFont(tag,str(path),subfontIndex=0))
    report=(root/"report.md").read_text(encoding="utf8").strip()
    pages=re.split(r"^## ",report,flags=re.M)
    title=pages.pop(0).strip().strip("# ")
    if dest.exists():raise FileExistsError(dest.name)
    with (root/"failure.csv").open(encoding="utf8",newline="")as stream:
        rows=list(csv.DictReader(stream))
    c=canvas.Canvas(str(dest),pagesize=A4,invariant=1,pageCompression=1)
    c.setTitle(title+" · v1.0.2")
    c.setAuthor("算电协同 · 课题一")
    for pos,page in enumerate(pages,1):
        main,*lines=page.splitlines()
        label=main.split("　",1)[1]
        items=list(blocks(lines))
        c.bookmarkPage(str(pos))
        c.addOutlineEntry(label,str(pos))
        fill(c,M,29,D,1.25,TEAL)
        txt(c,M,46,"算电协同   /   课题一     ·     "+title,9.3,NAVY,BOLD)
        txt(c,W-M,46,"COOLING    /    STEP 1    +    1.0.2",8.5,TEAL,BOLD,True)
        txt(c,M,85,"%02d"%pos,21,TEAL,BOLD)
        txt(c,M+40,85,label,20.5,NAVY,BOLD)
        scale=1.095
        while body(None,items,rows,scale)>787:
            scale=round(scale-.005,3)
            if scale<.77:raise ValueError((pos,scale))
        y=body(c,items,rows,scale)
        print("Page",pos,"last y",round(y,1),"scale",scale)
        fill(c,M,798,D,.65,"#C3D2D7")
        txt(c,M,816,"2026.12.28     /     合成规划情景    ·    待独立科研复审    ·    现场精度未验证",8.4,MUTED)
        txt(c,W-M,816,f"{pos:02d}    /    {len(pages):02d}",8.8,TEAL,BOLD,True)
        c.showPage()
    missing=[(font,ch)for font,ch in records if ord(ch)not in fm.getFont(font).face.charToGlyph]
    if missing:raise ValueError(missing)
    c.save()


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--fonts",nargs=2,type=Path,default=[Path(os.getenv("WINDIR","C:/Windows"))/"Fonts"/name
                   for name in ("msyh.ttc","msyhbd.ttc")])
    a=p.parse_args()
    render(a.out,Path(__file__).resolve().parent,a.fonts)
