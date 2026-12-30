"""Chinese A4 review copy of report.md. No writes to source documents or prior PDFs."""
import argparse
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re
import unicodedata
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

ROOT = Path(__file__).resolve().parents[1]
W, H = A4
X = 43.
RIGHT = W-X
WIDTH = RIGHT-X
TOP, BOTTOM = H-102, 61.
INK, NAVY, TEAL, GRAY = "#253B4D", "#113551", "#00756F", "#516679"
RULE, PALE = "#CDDDE3", "#EFF6F8"
NORMAL, BOLD = "Deng", "Dengb"
SUP = "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾"
SUB = "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎"
CODE = chr(96)
GLYPHS = {}
CLOSE = set("：；。？！、)，.,:%％℃°”’）》〉】」』〕…」")
OPEN = set("《〈（【「『〔“‘(")
LEX = re.compile(r"[+−-]?(?:[0-9][0-9,]*(?:\.\d+)?(?:[eE][+−-]?\d+)?(?:×10[⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻]+)?"
                 r"(?:\s?(?:kWh|kWth|kJ|kW|MW|℃|%|[hKs]))?|"
                 r"[a-zA-Z_][a-zA-Z_0-9./-]*)|[⁰-⁹¹²³⁺⁻]+|.",re.S)

def register():
    folder=Path(os.getenv("C2_FONTS","C:/Windows/Fonts"))
    for name in (NORMAL,BOLD,"arial","seguisym","msyh"):
        path=folder/(name+(".ttc" if name=="msyh" else ".ttf"))
        if name in (NORMAL,BOLD) or path.is_file():
            face=TTFont(name,str(path))
            pdfmetrics.registerFont(face)
            GLYPHS[name]=face.face.charToGlyph

def plain(s):
    s=re.sub(r"\[([^\]]+)\]\((?:[^()]|\([^()]*\))*\)",r"\1",s)
    return s.replace("**","").replace(CODE,"").replace("\u3000","  ").strip()

def parse(markdown):
    title=None
    pages=[]
    lines=[s.strip() for s in markdown.splitlines()]
    i=0
    while i<len(lines):
        s=lines[i]
        i+=1
        if not s:
            continue
        if s.startswith("# "):
            title=plain(s[2:])
        elif s.startswith("## "):
            match=re.fullmatch(r"(\d+)[.、\s]+(.+)",s[3:].strip())
            num,name=match.groups() if match else (f"{len(pages)+1:02d}",s[3:].strip())
            pages.append((num,plain(name),[]))
        elif not pages:
            raise ValueError("Put the preface in section 01")
        elif s.startswith("### "):
            pages[-1][2].append(("head",plain(s[4:])))
        elif s.startswith("|"):
            table=[s]
            while i<len(lines) and lines[i].startswith("|"):
                table.append(lines[i])
                i+=1
            rows=[[plain(v.replace(r"\|","|")) for v in re.split(r"(?<!\\)\|",t.strip("|"))] for t in table]
            if not all(len(row)==len(rows[0]) for row in rows):
                raise ValueError("Inconsistent table: "+s)
            rules=rows.pop(1)
            if not all(re.fullmatch(r":?-+:?",u) for u in rules):
                raise ValueError("Missing table separator: "+s)
            pages[-1][2].append(("table",(rows,rules)))
        else:
            pages[-1][2].append(("note" if s.startswith("> ") else "text",plain(s.removeprefix("> "))))
    if not title or not pages:
        raise ValueError("Missing report title or numbered sections")
    return title,pages

@lru_cache(maxsize=8192)
def glyph(ch,font):
    # Explicit offsets and smaller ordinary figures avoid missing exponent glyphs.
    factor,rise=1.,0.
    if ch in SUP+SUB:
        factor,rise=.71,(.37 if ch in SUP else -.19)
        ch=unicodedata.normalize("NFKC",ch)
    for face in (font,"arial","seguisym","msyh"):
        if GLYPHS.get(face,{}).get(ord(ch)):
            return ch,face,factor,rise,pdfmetrics.stringWidth(ch,face,1)*factor
    raise ValueError(f"Glyph unavailable: {ch!r} U+{ord(ch):04X}")

@lru_cache(maxsize=20000)
def units(text,font):
    return sum(glyph(c,font)[-1] for c in text)

def wrap(s,width,size,font):
    tokens=[]
    for t in LEX.findall(s):
        if tokens and (t[0] in CLOSE or tokens[-1][-1] in OPEN or
                       t[0] in SUP+SUB or (tokens[-1].endswith("×") and t[0].isdigit())):
            tokens[-1]+=t
        else:
            tokens.append(t)
    lines=[]
    row=""
    for token in tokens:
        if units(row+token,font)*size<=width+.001:
            row+=token
            continue
        if row.strip():
            lines.append(row.rstrip())
        row=token.lstrip()
        while units(row,font)*size>width+.001:
            j=1
            while j<len(row) and units(row[:j+1],font)*size<=width:
                j+=1
            k=max(row.rfind(mark,0,j)+1 for mark in "_/.")
            if k>=j*.55:
                j=k
            lines.append(row[:j])
            row=row[j:]
    if row.strip():
        lines.append(row.rstrip())
    # Avoid a one-character orphan in the last line of a sentence or table cell.
    if len(lines)>1 and units(lines[-1],font)*size<min(width*.3,size*7):
        prev,tail=lines[-2:]
        best=None
        for m in LEX.finditer(prev):
            offset=m.start()
            before=prev[:offset].rstrip()
            after=prev[offset:].lstrip()
            if not before or not after or after[0] in CLOSE or before[-1] in OPEN:
                continue
            after+=(" " if after[-1].isascii() and tail[0].isascii() else "")+tail
            a,b=units(before,font)*size,units(after,font)*size
            if b>width or a<width*.45:
                continue
            rate=abs(a-(.58 if width<WIDTH*.75 else .7)*(a+b))
            if before[-1] in "，。、；":
                rate-=size*3
            if best is None or rate<best[0]:
                best=(rate,before,after)
        if best is not None:
            lines[-2:]=best[1:]
    return lines or [""]

@dataclass
class Page:
    page: int
    blocks: list
    y: float=TOP

    def rect(self,x,y,w,h,ink):
        self.blocks.append(("rect",(x,y,w,h,ink)))

    def line(self,x,y,s,size,ink,font=NORMAL,right=False):
        width=units(s,font)*size
        x-=width if right else 0
        if x<X-.02 or x+width>RIGHT+.02 or y<15 or y+size>H:
            raise ValueError(f"Page {self.page} overflow {x:.3f} {width:.3f} {s!r}")
        self.blocks.append(("line",(x,y,s,size,ink,font)))

    def draw(self,c):
        for kind,args in self.blocks:
            if kind=="rect":
                x,y,w,h,ink=args
                c.setFillColor(HexColor(ink))
                c.rect(x,y,w,h,stroke=0,fill=1)
                continue
            x,y,s,size,ink,font=args
            c.setFillColor(HexColor(ink))
            key=None
            run=""
            for ch in s:
                g,face,factor,rise,_=glyph(ch,font)
                if key!=(face,factor,rise):
                    if run:
                        ff,scale,shift=key
                        c.setFont(ff,scale*size)
                        c.drawString(x,y+shift*size,run)
                        x+=pdfmetrics.stringWidth(run,ff,scale*size)
                    key=(face,factor,rise)
                    run=""
                run+=g
            if run:
                ff,scale,shift=key
                c.setFont(ff,scale*size)
                c.drawString(x,y+shift*size,run)

def heading(p,title,num,section,count):
    p.line(X,H-33,"算电协同    /    课题一",10.,TEAL,BOLD)
    p.line(RIGHT,H-33,title,min(9.7,(WIDTH-107)/units(title,BOLD)),GRAY,BOLD,True)
    p.rect(X,H-43,WIDTH,.7,RULE)
    p.rect(X,H-43,55,2.5,TEAL)
    p.line(X,H-80,num,23,TEAL,BOLD)
    p.rect(X+41,H-82,1,22,RULE)
    p.line(X+55,H-79,section,min(21.,(WIDTH-56)/units(section,BOLD)),NAVY,BOLD)
    p.rect(X,45,WIDTH,.65,RULE)
    p.rect(X,45,WIDTH*p.page/count,1.4,TEAL)
    p.line(X,25,"制冷子模型   /   v2.1.2    ·    科研审查稿",9.2,GRAY)
    p.line(RIGHT,25,f"{p.page:02d}   /   {count:02d}",10.4,NAVY,BOLD,True)

def paragraph(p,text,scale,space,note=False):
    sz=(12.1 if note else 11.8)*scale
    font=BOLD if note else NORMAL
    pad=11 if note else 0
    lines=wrap(text,WIDTH-2*pad-.2,sz,font)
    leading=sz*(1.47+.18*space)
    if note:
        h=len(lines)*leading+14
        p.rect(X,p.y-h,WIDTH,h,"#EAF5F2")
        p.rect(X,p.y-h,2.6,h,TEAL)
        p.y-=7
    for t in lines:
        p.line(X+pad,p.y-sz-.9,t,sz,TEAL if note else INK,font)
        p.y-=leading
    p.y-=(7 if note else 0)+5+4*space

def colwidths(rows,sz,pad):
    ideal=[]
    minimum=[]
    for col in zip(*rows):
        widths=[units(s,BOLD if i==0 else NORMAL)*sz for i,s in enumerate(col)]
        # Numerical entries and short column labels stay intact before long text is wrapped.
        fixed=max((v for i,v in enumerate(widths) if v<=95 or i==0 and v<=115),default=38)
        widest=max(widths)
        minimum.append(min(fixed,widest)+2*pad+.6)
        ideal.append(widest+2*pad+.6)
    if sum(ideal)<=WIDTH:
        slack=(WIDTH-sum(ideal))/len(ideal)
        return [w+slack for w in ideal]
    if sum(minimum)>=WIDTH:
        return [w*WIDTH/sum(minimum) for w in minimum]
    extra=WIDTH-sum(minimum)
    gaps=[a-b for a,b in zip(ideal,minimum)]
    return [a+extra*b/sum(gaps) for a,b in zip(minimum,gaps)]

def grid(p,table,scale,space):
    rows,rules=table
    sz=10.4*scale
    pad=6.3*scale
    nominal=sum(max(units(t,NORMAL if i else BOLD) for i,t in enumerate(col)) for col in zip(*rows))
    compact=(WIDTH-len(rows[0])*(2*pad+.65))/nominal
    if 10.1<=compact<sz:
        sz=compact
    widths=colwidths(rows,sz,pad)
    right=[(i>0 and (rule.endswith(":") and not rule.startswith(":") or
           all(re.match(r"[−~≈<>≤≥±+0-9—-]",s) for s in col[1:] if s))) for i,(rule,col) in enumerate(zip(rules,zip(*rows)))]
    p.y-=2
    for i,row in enumerate(rows):
        font=BOLD if not i else NORMAL
        text=[wrap(cell,w-2*pad,sz,font) for cell,w in zip(row,widths)]
        leading=sz*1.37
        h=max(map(len,text))*leading+(7.3+6.2*space)*scale
        p.rect(X,p.y-h,WIDTH,h,NAVY if not i else PALE if i%2 else "#FFFFFF")
        x=X
        for j,(lines,w) in enumerate(zip(text,widths)):
            y=p.y-(h-(len(lines)-1)*leading)/2-.34*sz
            for line in lines:
                where=x+w-pad if right[j] else x+pad
                if not right[j] and j and right[j-1]:
                    where=x+(w-units(line,font)*sz)/2
                p.line(where,y,line,sz,
                       "#FFFFFF" if not i else INK,font,right[j])
                y-=leading
            x+=w
        p.y-=h
        if i:
            p.rect(X,p.y,WIDTH,.4,RULE)
    p.y-=7+5*space

def compose(title,spec,page,count):
    num,name,content=spec
    for scale,space in [(1.18,1.35),(1.17,1.25),(1.16,1.18),(1.15,1.1),(1.14,1.06),(1.13,1),(1.12,1),(1.11,1),(1.1,1),(1.09,1),(1.08,1),(1.07,1),(1.06,1),(1.05,1),(1.04,1),(1.03,1),(1,1),(1,.7),(1,.3),(.98,.2),(.96,.1),(.94,0),(.92,0),(.9,0),(.88,0),(.86,0),(.84,0)]:
        p=Page(page,[])
        heading(p,title,num,name,count)
        for j,(kind,data) in enumerate(content):
            if kind=="head":
                size=13.6*scale
                p.y-=(2+6*space if j else 0)
                p.line(X,p.y-size,data,size,TEAL,BOLD)
                p.y-=size+6+3*space
            elif kind=="table":
                grid(p,data,scale,space)
            else:
                paragraph(p,data,scale,space,kind=="note" or (page==1 and j==0 and len(data)<195))
        if p.y>=BOTTOM+17:
            return p,dict(section=name,scale=scale,bottom_pt=round(p.y,1))
    raise ValueError("Page does not fit, check spacing: "+name)

def canonical(s):
    return re.sub(r"\s+","",unicodedata.normalize("NFKC",s)).replace("−","-")

def layoutcheck(pdf,title,pages,stats):
    from pypdf import PdfReader
    reader=PdfReader(BytesIO(pdf))
    if len(reader.pages)!=len(pages):
        raise ValueError("Page count mismatch")
    for i,(num,name,items) in enumerate(pages):
        text=canonical(reader.pages[i].extract_text())
        parts=[title,num,name]
        for kind,value in items:
            if kind=="table":
                for row in value[0]:
                    parts.extend(row)
            else:
                parts.append(value)
        # Ordered search also checks that repeated rows and all wrapped fragments survived.
        pos=0
        for part in parts:
            at=text.find(canonical(part),pos)
            if at<0:
                raise ValueError(f"Page {i+1}, searchable PDF text mismatch: {part[:68]!r}, {text[pos:pos+90]!r}")
            pos=at+len(canonical(part))
        stats[i].update(verified_text_parts=len(parts),verified_characters=sum(len(canonical(x)) for x in parts))

def proof(pdf,out,stats):
    from PIL import Image, ImageOps
    import pypdfium2
    out.mkdir(exist_ok=False,parents=True)
    doc=pypdfium2.PdfDocument(pdf)
    contact=Image.new("RGB",(4*336,((len(doc)+3)//4)*470),"#DDE5E8")
    for index in range(len(doc)):
        page=doc[index]
        img=page.render(scale=2.0).to_pil().convert("RGB")
        bbox=ImageOps.invert(img).getbbox()
        if not bbox or min(bbox[0],bbox[1],img.width-bbox[2],img.height-bbox[3])<22:
            raise ValueError("Check rendered margins at page "+str(index+1))
        path=out/f"page{index+1:02d}.png"
        img.save(path)
        stats[index].update(rendered_bbox=bbox,rendered_sha256=sha256(path.read_bytes()).hexdigest())
        img.thumbnail((316,450),Image.Resampling.LANCZOS)
        contact.paste(img,((index%4)*336+10,(index//4)*470+10))
        page.close()
    doc.close()
    contact.save(out/"contact.png")
    record=dict(source_sha256=sha256((ROOT/"report.md").read_bytes()).hexdigest(),
                pdf_sha256=sha256(pdf).hexdigest(),pages=stats)
    (out/"proof.json").write_text(json.dumps(record,ensure_ascii=False,indent=2)+"\n",encoding="utf8")

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output",nargs="?",type=Path,default=ROOT/"report.pdf")
    ap.add_argument("--proof",type=Path,help="new proof folder for all rendered pages")
    args=ap.parse_args()
    if args.output.exists() or (args.proof and args.proof.exists()):
        ap.error("Choose fresh output names")
    register()
    title,pages=parse((ROOT/"report.md").read_text("utf-8-sig"))
    buffer=BytesIO()
    c=Canvas(buffer,pagesize=A4,pageCompression=1)
    c.setTitle(title)
    c.setAuthor("算电协同 课题一")
    c.setSubject("制冷子模型 v2.1.2 三次专项修正")
    c.setCreator("ReportLab | External Cooling Step2")
    stats=[]
    for index,spec in enumerate(pages,1):
        p,info=compose(title,spec,index,len(pages))
        c.bookmarkPage("page"+str(index))
        c.addOutlineEntry(spec[0]+"  "+spec[1],"page"+str(index))
        p.draw(c)
        c.showPage()
        stats.append(info)
    c.save()
    pdf=buffer.getvalue()
    layoutcheck(pdf,title,pages,stats)
    if args.proof:
        proof(pdf,args.proof,stats)
    args.output.parent.mkdir(exist_ok=True,parents=True)
    with args.output.open("xb") as out:
        out.write(pdf)
    print(json.dumps(dict(pages=len(pages),verified_characters=sum(v["verified_characters"] for v in stats),
                         sha256=sha256(pdf).hexdigest(),layout=[(v["scale"],v["bottom_pt"]) for v in stats])))

if __name__=="__main__":
    main()
