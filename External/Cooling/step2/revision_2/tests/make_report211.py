"""Typeset the Markdown report as a paginated Chinese review copy. One page per section."""
import os
from pathlib import Path
import re
import sys
from PIL import Image
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from io import BytesIO

fontdir = Path(os.getenv("C2_FONTS","C:/Windows/Fonts"))
for font in ("Deng","Dengb"):
    pdfmetrics.registerFont(TTFont(font, str(fontdir/(font+".ttf"))))
W,H = A4
X = 43
B = W-2*X
NAVY, TEAL, GREY, BLACK = "#133451","#00776F","#4F6578","#1F3548"


def clean(s):
    return re.sub(r"\[([^\]]+)\]\([^)]+\)",r"\1",s).replace("**","").replace(chr(96),"")


def line(x,y,s,size=10.4,ink=BLACK,font="Deng"):
    ctx.setFillColor(HexColor(ink))
    ctx.setFont(font,size)
    ctx.drawString(x,y,s)


def fill(x,y,w,h,color):
    ctx.setFillColor(HexColor(color))
    ctx.rect(x,y,w,h,fill=1,stroke=0)


def wrap(s,limit,sz,font):
    row = ""
    for token in re.findall(r"[A-Za-z0-9_./+%−-]+|.",s):
        if row and pdfmetrics.stringWidth(row+token,font,sz)>limit and token not in "。 ，、，）”":
            yield row
            row = ""
        row += token
    if row:
        yield row


def paragraph(y,s,scale,highlight=False):
    text = clean(s).lstrip("> ")
    size = (12.5 if highlight else 11.9)*scale
    font = "Dengb" if highlight else "Deng"
    pad = 12 if highlight else 0
    lines = list(wrap(text,B-pad*2-8,size,font))
    if highlight:
        height = len(lines)*size*1.6+16
        fill(X,y-height,B,height,"#E7F5F1")
        fill(X,y-height,3,height,TEAL)
        y-=8
    for part in lines:
        line(X+pad,y-size-1,part,size,TEAL if highlight else BLACK,font)
        y-=size*1.6
    return y-8-(8 if highlight else 0)


def table(y,parts,scale):
    data=[[clean(cell.strip()) for cell in r[1:-1].split("|")] for r in parts if not re.match(r"^\|[\s:|-]+$",r)]
    sz=10.5*scale
    ideal=[max(pdfmetrics.stringWidth(cell,"Dengb",sz) for cell in col)+15 for col in zip(*data)]
    if sum(ideal)>B:
        widest=ideal.index(max(ideal))
        ideal[widest]=max(B*.28,ideal[widest]-(sum(ideal)-B))
    widths=[u*B/sum(ideal) for u in ideal]
    for k,row in enumerate(data):
        font="Deng" if k else "Dengb"
        lines=[list(wrap(cell,w-11,sz,font)) for w,cell in zip(widths,row)]
        h=max(len(v) for v in lines)*sz*1.35+8
        fill(X,y-h,B,h,NAVY if not k else "#EFF5F8" if k%2 else "#F8FAFB")
        x=X
        for j,cell in enumerate(lines):
            for i,l in enumerate(cell):
                line(x+5,y-4-sz*(1+i*1.35),l,sz,"#FFFFFF" if not k else BLACK,font)
            x+=widths[j]
        y-=h
    return y-12


def page(section,idx,count,scale):
    title,*rest = section.strip().splitlines()
    fill(X,H-41,54,3,TEAL)
    line(X,H-32,"算电协同   /   课题一     ·     制冷系统    STEP 2 二次专项修正",9,NAVY,"Dengb")
    line(W-X-122,H-32,"v2.1.1    /    科研审查稿",9,GREY)
    line(X,H-80,clean(title),20,NAVY,"Dengb")
    y=H-99
    source=[v.strip() for v in rest if v.strip()]
    while source:
        s=source.pop(0)
        if s.startswith("### "):
            y-=17
            line(X,y,clean(s[4:]),13.2*scale,TEAL,"Dengb")
            y-=9
        elif s.startswith("|"):
            items=[s]
            while source and source[0].startswith("|"):
                items.append(source.pop(0))
            y=table(y,items,scale)
        elif s.startswith("!["):
            path=s.split("](")[1].rstrip(")")
            with Image.open(path) as im:
                width=B*min(1,scale*1.04)
                height=width*im.height/im.width
            ctx.drawImage(path,(W-width)/2,y-height,width,height)
            y-=height+12
        else:
            y=paragraph(y,s,scale,s.startswith(">"))
    fill(X,43,B,.65,"#B2C6CF")
    line(X,26,"二次专项修正   /   Cooling v2.1.1   ·   合成情景",8.8,GREY)
    line(W-X-45,26,f"{idx:02}   /   {count:02}",9,TEAL,"Dengb")
    return y


if __name__=="__main__":
    parts=Path("report.md").read_text(encoding="utf8").split("\n## ")[1:]
    stream=BytesIO()
    ctx=Canvas(stream,pagesize=A4)
    ctx.setTitle("自然冷却容量滞回和低温限能力供冷二次专项修正")
    ctx.setAuthor("算电协同 课题一")
    for n,s in enumerate(parts,1):
        for size in (1,.97,.94,.91,.88,.85,.82,.79,.76):
            proof=Canvas(BytesIO(),pagesize=A4)
            orig,ctx=ctx,proof
            bottom=page(s,n,len(parts),size)
            ctx=orig
            if bottom>=51:
                break
        assert bottom>=51,(n,bottom)
        print(n,size,round(bottom,1))
        ctx.bookmarkPage("p"+str(n))
        ctx.addOutlineEntry(s.splitlines()[0],"p"+str(n))
        page(s,n,len(parts),size)
        ctx.showPage()
    ctx.save()
    with Path(sys.argv[1]).open("xb") as f:
        f.write(stream.getvalue())
