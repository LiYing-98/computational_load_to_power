"""Vector PDF of the Step 1 revision. ReportLab and CJK fonts only."""
import argparse
from functools import lru_cache
import math
import os
from pathlib import Path
import re
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from figures import all_scenes, W as VW, INK, MUTED, GRID, TEAL, BLUE, PALE, AMBER, read

ROOT=Path(__file__).resolve().parent
W,H=A4
M=40
WIDTH=W-M*2
REG="Chinese"
BOLD="ChineseBold"
TEXT="#233C4B"
DARK="#0F3143"
TINT="#F2F6F8"
WHITE="#FFFFFF"
LINK="#006F75"
END="，。！、；：？℃%）】》”’.,)]"
BEGIN="（【《“‘(["
GLYPHS=set()


@lru_cache(maxsize=4096)
def length(text,font,size):
    return pdfmetrics.stringWidth(text,font,size)


def string(c,x,y,text,size=10,colour=TEXT,font=REG,align="start"):
    GLYPHS.update((font,ch) for ch in text if ch.strip())
    c.setFillColor(HexColor(colour))
    c.setFont(font,size)
    {"start":c.drawString,"end":c.drawRightString,"middle":c.drawCentredString}[align](x,H-y,text)


def box(c,x,top,w,h,color):
    c.setFillColor(HexColor(color))
    c.rect(x,H-top-h,w,h,stroke=0,fill=1)


def render_scene(c,g,x,top,width):
    scale=width/VW
    for code,*u in g.ops:
        if code=="text":
            a,b,txt,size,clr,align,bold=u
            string(c,x+a*scale,top+b*scale,txt,size*scale,clr,BOLD if bold else REG,align)
        elif code=="rect":
            a,b,w,h,clr=u
            box(c,x+a*scale,top+b*scale,w*scale,h*scale,clr)
        elif code=="dot":
            a,b,clr,r=u
            c.setFillColor(HexColor(clr))
            c.circle(x+a*scale,H-top-b*scale,r*scale,stroke=0,fill=1)
        elif code=="line":
            pts,clr,w,dash=u
            c.setStrokeColor(HexColor(clr))
            c.setLineWidth(w*scale)
            c.setLineJoin(1)
            c.setDash([n*scale for n in dash])
            p=c.beginPath()
            for i,(a,b) in enumerate(pts):
                (p.moveTo if not i else p.lineTo)(x+a*scale,H-top-b*scale)
            c.drawPath(p,fill=0,stroke=1)
            c.setDash()


def labeled(raw):
    links=[]
    def drop(m):
        label=m.group(1)
        if m.group(2).startswith("https://"):
            links.append((label,m.group(2)))
        return label
    return re.sub(r"\[([^\]]+)\]\(([^)]+)\)",drop,raw).replace("**","").replace(chr(96),""),links


def split(content,font,size,width):
    # Preserve decimals, powers and Latin words. Avoid orphan punctuation.
    tokens=re.findall(r"10\^−[0-9]+|[＋−+-]?[0-9]+(?:[,.][0-9]+)*(?:%|℃)?|[a-zA-Z][a-zA-Z0-9_./-]*|.",content)
    lines=[]
    line=""
    for v in tokens:
        if not line and v==" ":
            continue
        if length(line+v,font,size)<=width:
            line+=v
            continue
        if not line:
            raise ValueError("long word "+v)
        tmp=line.rstrip()
        line=""
        if v and (v[0] in END or tmp[-1:] in BEGIN):
            m=re.search(r"(?:[0-9.,]+%?|[A-Za-z]+|.)$",tmp)
            if m and m.start()>0:
                line=tmp[m.start():]
                tmp=tmp[:m.start()].rstrip()
        lines.append(tmp)
        line+=v.lstrip()
    if line: lines.append(line.rstrip())
    if any(length(l,font,size)>width+.1 for l in lines):
        raise ValueError("line wider than measure: "+str(lines))
    return lines


def line_rich(c,x,y,txt,font,size,color,links):
    chunks=re.split(r"(10\^−[0-9]+)",txt)
    for a in chunks:
        if a.startswith("10^"):
            string(c,x,y,"10",size,color,font)
            x+=length("10",font,size)
            ex=a[3:]
            string(c,x,y-.4*size,ex,size*.70,color,font)
            x+=length(ex,font,size*.70)
        elif a:
            for key,url in links:
                start=a.find(key)
                if start>=0:
                    x0=x+length(a[:start],font,size)
                    x1=x0+length(key,font,size)
                    c.linkURL(url,(x0,H-y-2,x1,H-y+size),relative=0,thickness=0)
                    box(c,x0,y+1.9,x1-x0,.52,TEAL)
            string(c,x,y,a,size,color,font)
            x+=length(a,font,size)


def table_draw(c,t,block,s):
    rows=[[l.strip() for l in row.strip("|").split("|")] for row in block.splitlines()]
    right=[z.endswith(":") for z in rows.pop(1)]
    if any(len(r)!=len(right) for r in rows): raise ValueError("table shape")
    size=9.25*s
    pad=6*s
    line=13.65*s
    pref=[max(length(z[j],BOLD if i==0 else REG,size) for i,z in enumerate(rows))+pad*2
          for j in range(len(right))]
    if sum(pref)<=WIDTH:
        widths=[p+(WIDTH-sum(pref))/len(pref) for p in pref]
    else:
        low,high=0,max(pref)
        for _ in range(36):
            mid=(low+high)/2
            if sum(min(mid,p) for p in pref)<=WIDTH: low=mid
            else: high=mid
        widths=[min(low,p) for p in pref]
    for i,row in enumerate(rows):
        font=REG if i else BOLD
        wraps=[split(z,font,size,w-2*pad+.03) for z,w in zip(row,widths)]
        height=max(map(len,wraps))*line+7*s
        if c:
            box(c,M,t,WIDTH,height,DARK if not i else TINT if i%2 else WHITE)
            left=M
            for j,(lines,w) in enumerate(zip(wraps,widths)):
                y=t+(height-len(lines)*line)/2+size+1*s
                for u in lines:
                    origin=left+w-pad-length(u,font,size) if right[j] else left+pad
                    line_rich(c,origin,y,u,font,size,WHITE if not i else TEXT,[])
                    y+=line
                left+=w
        t+=height
    if c: box(c,M,t-.4,WIDTH,.55,GRID)
    return t+9*s


def layout(c,section,scenes,s,spread=0):
    t=90
    for b in section.split("\n\n"):
        b=b.strip()
        if not b:
            continue
        if b.startswith("!["):
            name=Path(b.split("](",1)[1][:-1]).stem
            g=scenes[name]
            w=WIDTH*min(1.,s+.035)
            if c: render_scene(c,g,(W-w)/2,t,w)
            t+=w*g.height/VW+8*s+spread
        elif b.startswith("### "):
            if c:
                string(c,M,t+14*s,b[4:],12.05*s,TEAL,BOLD)
            t+=23*s
        elif b.startswith("|"):
            t=table_draw(c,t,b,s)+spread
        else:
            quote=b.startswith("> ")
            foot=b.startswith("底表见")
            if quote: b=b[2:]
            txt,links=labeled(b)
            font=BOLD if quote else REG
            size=(11.35 if quote else 8.9 if foot else 10.55)*s
            line=(18.4 if quote else 14.5 if foot else 17.25)*s
            pad=11 if quote else 0
            lines=split(txt,font,size,WIDTH-2*pad)
            if quote:
                if c:
                    box(c,M,t,WIDTH,len(lines)*line+13*s,PALE)
                    box(c,M,t,2.7,len(lines)*line+13*s,TEAL)
                t+=6.5*s
            for v in lines:
                if c: line_rich(c,M+pad,t+size+1.8*s,v,font,size,INK if quote else MUTED if foot else TEXT,links)
                t+=line
            t+=(6.5*s if quote else 0)+8*s+spread
    return t


def page(c,num,title,section,scenes):
    anchor=f"s{num:02d}"
    c.bookmarkPage(anchor)
    c.addOutlineEntry(f"{num:02d}  {title}",anchor,level=0)
    string(c,M,32,"算电协同研究    /    智算中心传统风冷",9,TEAL,BOLD)
    string(c,W-M,32,"COOLING    /    STEP 1     +     REVISION 1.0.1",8.2,MUTED,REG,"end")
    box(c,M,43,WIDTH,.65,GRID)
    string(c,M,74,f"{num:02d}",20,TEAL,BOLD)
    string(c,M+40,74,title,18.7,INK,BOLD)
    for n in range(106,79,-1):
        s=n/100
        bottom=layout(None,section,scenes,s)
        if bottom<=H-55: break
    else:
        raise ValueError("page overflow "+title+" "+str(bottom))
    gap=min(5,max(0,(H-56-bottom)/(len(section.split("\n\n"))+1)))
    final=layout(c,section,scenes,s,gap)
    if final>H-54: raise ValueError("page overflow")
    print(f"{num:02d}   text {s*10.55:.2f} pt   bottom {final:.1f} pt   {title}")
    box(c,M,H-44,WIDTH,.6,GRID)
    string(c,M,H-26,"合成规划情景    /    非实测    /    待独立科研复审",8.45,MUTED)
    string(c,W-M,H-26,f"{num:02d}   /   16",9.25,TEAL,BOLD,"end")
    c.showPage()


def cover(c,contents,folder):
    rows=read(folder/"scenarios.csv")
    data={int(r["pre_min"]):r for r in rows if r["mode"]=="C" and int(r["event_start_s"])==50400}
    extra=float(data[60]["day_delta_kWh"])-float(data[15]["day_delta_kWh"])
    scores=[("预冷 15 分钟  /  kW",float(data[15]["avg_shed_kW"])),
            ("预冷 60 分钟  /  kW",float(data[60]["avg_shed_kW"])),("延长后多用电  /  kWh",extra)]
    c.bookmarkPage("cover")
    c.addOutlineEntry("研究报告与目录","cover",level=0)
    box(c,0,0,W,288,DARK)
    box(c,M,41,22,3,"#67CCC0")
    string(c,M+31,47,"算电协同项目     /     课题一",10,"#CAECE8",BOLD)
    string(c,W-M,47,"任务书 2026.12.27    /    v1.0.1",10,"#CAECE8",REG,"end")
    string(c,M,106,"智算中心风冷功率预测",28,WHITE,BOLD)
    string(c,M,148,"与柔性调节专项修订",28,WHITE,BOLD)
    string(c,M,183,"External Cooling   /   Step 1     ·     专项研究与独立复算报告",12,"#C3DCE6")
    string(c,M,231,"时间轴与输入校验     /     限电响应     /     预冷代价     /     恢复反弹与全日峰值",10.7,"#E0F2F0")
    box(c,M,259,WIDTH,107,PALE)
    for i,(label,value) in enumerate(scores):
        x=M+WIDTH*i/3
        if i: box(c,x,277,.65,68,"#B1D8D4")
        string(c,x+15,293,label,9.7,TEAL,BOLD)
        string(c,x+15,332,f"{value:,.2f}",20,INK,BOLD)
    string(c,M,390,"左两项为 14:00 限电期平均削减，右项为两种预冷方案的全日电量之差。采用原 5 秒离散模型。",9.4,MUTED)
    string(c,M,443,"阅读索引",17,INK,BOLD)
    string(c,W-M,441,"点击章节进入正文",9,MUTED,REG,"end")
    box(c,M,455,WIDTH,.8,GRID)
    for n,(_,title,_) in enumerate(contents):
        y=484+30*(n%8)
        x=M+(WIDTH/2+7)*(n//8)
        string(c,x,y,f"{n+1:02d}",10,TEAL,BOLD)
        string(c,x+26,y,title,10.4,TEXT)
        c.linkRect("",f"s{n+1:02d}",(x,H-y-4,x+WIDTH/2-10,H-y+12),relative=0,thickness=0)
    box(c,M,733,WIDTH,.9,GRID)
    string(c,M,761,"本地研究交付    /    待独立科研复审",11,TEAL,BOLD)
    string(c,M,785,"现场预测精度与可承诺容量待验证。电侧边界仅含 IT 和制冷。",10.1,MUTED)
    c.showPage()


def build(out,font_dir):
    for name,filename in ((REG,"msyh.ttc"),(BOLD,"msyhbd.ttc")):
        pdfmetrics.registerFont(TTFont(name,str(font_dir/filename),subfontIndex=0))
    folder=ROOT/"results/run_01"
    scenes={s.name:s for s in all_scenes(folder)}
    for k,g in scenes.items():
        if g.svg()!=(ROOT/"figures"/(k+".svg")).read_text(encoding="utf8"):
            raise ValueError("data/figure mismatch "+k)
    raw=(ROOT/"report.md").read_text(encoding="utf8").strip()
    chapters=re.split(r"^## (\d\d) (.+)$",raw,flags=re.MULTILINE)
    contents=list(zip(chapters[1::3],chapters[2::3],chapters[3::3]))
    assert [int(k) for k,_,_ in contents]==list(range(1,17))
    import io
    buf=io.BytesIO()
    c=canvas.Canvas(buf,pagesize=A4,invariant=1,pageCompression=1)
    c.setTitle(raw.splitlines()[0][2:])
    c.setAuthor("算电协同项目 / External Cooling Step 1")
    c.setSubject("传统风冷功率预测、时间轴修订及限电与预冷的配对计算")
    cover(c,contents,folder)
    for n,title,section in contents:
        page(c,int(n),title,section.strip(),scenes)
    missing=[(f,k) for f,k in GLYPHS if ord(k) not in pdfmetrics.getFont(f).face.charWidths]
    if missing: raise ValueError("font support: "+repr(missing))
    c.save()
    out.parent.mkdir(parents=True,exist_ok=True)
    with out.open("xb") as f: f.write(buf.getvalue())


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--font-dir",type=Path,default=Path(os.environ.get("WINDIR","C:/Windows"))/"Fonts")
    a=p.parse_args()
    build(a.out,a.font_dir)
