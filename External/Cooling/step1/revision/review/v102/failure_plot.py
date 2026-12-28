"""Extract failure traces from the independent segment audit and draw the two paths."""
import argparse
import csv
import gzip
import html
from pathlib import Path


def extract(data,out):
    with gzip.open(data,"rt",encoding="utf-8-sig",newline="") as f:
        rows=[x for x in csv.DictReader(f) if x["case"]=="first_failure"]
    with (out/"failure.csv").open("x",encoding="utf8",newline="") as f:
        writer=csv.DictWriter(f,rows[0].keys(),lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return rows


def draw(rows,line,text,rect):
    tx=lambda x: 36+(x-450)*448/500
    ty=lambda t: 132-(t-24)*15.2
    mint="#00766F"
    orange="#AF4C23"
    gray="#4A6477"
    rect(0,0,510,166,"#F4F8F9")
    rect(tx(500),29,tx(620)-tx(500),103,"#DBEEEB")
    for temp in [24,26,28,30]:
        y=ty(temp)
        line([(36,y),(484,y)],"#C3D1D9",.65)
        text(15,y+3,str(temp),8,gray)
    text(12,17,"℃",9,gray)
    for x,t in [(450,"450"),(500,"500"),(620,"620"),(750,"750"),(855,"855"),(950,"950")]:
        text(tx(x)-7,146,t,8,gray)
    text(426,159,"相对时间 / 秒",8,gray)
    text(tx(500)+5,22,"共同施令",8,mint)
    text(tx(620)+6,60,"620 秒撤令",8,mint)
    text(tx(855)-34,22,"855 秒停算",8,orange)
    text(374,85,"主策略继续",8,orange)
    text(356,112,"严格回放",8,mint)
    for t in (500,620,855):
        line([(tx(t),29),(tx(t),132)],"#9AB5BD",.6)
    for branch,color in (("main",orange),("strict",mint)):
        pts=[(tx(int(x["end_us"])/1e6),ty(float(x["T1_C"]))) for x in rows
             if x["path"]==branch and 450e6<=int(x["end_us"])<=950e6]
        line(pts,color,1.8)
        x,y=pts[-1]
        rect(x-2,y-2,4,4,color)
    text(36,159,"温带上界 26℃     /     COP 适用域上界 30℃",8,gray)


def svg(rows,folder):
    el=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 510 166" width="1020" height="332">',
        '<title>首个失效后主策略与严格回放的温度分离</title>']
    def line(pts,color,width):
        arr=" ".join(f"{x:.4f},{y:.4f}" for x,y in pts)
        el.append(f'<polyline points="{arr}" fill="none" stroke="{color}" stroke-width="{width}"/>')
    def label(x,y,s,size,c):
        el.append(f'<text x="{x}" y="{y}" font-family="Microsoft YaHei, sans-serif" font-size="{size}" fill="{c}">{html.escape(s)}</text>')
    def box(x,y,w,h,c):
        el.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{c}"/>')
    draw(rows,line,label,box)
    el.append("</svg>")
    with (folder/"failure.svg").open("x",encoding="utf8",newline="\n") as f:
        f.write("\n".join(el)+"\n")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    svg(extract(Path(__file__).resolve().parent/"edge_01/segments.csv.gz",a.out),a.out)
