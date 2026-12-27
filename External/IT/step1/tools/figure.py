"""Render the actual 96-window demonstration as a standalone vector figure."""
import csv
import math
import sys
from pathlib import Path

def plot(folder):
    with (folder/"demo.csv").open(encoding="utf-8-sig",newline="") as f:
        data = list(csv.DictReader(f))
    if len(data)!=96 or any(int(r["slot"])!=i or float(r["duration_s"])!=900 for i,r in enumerate(data)):
        raise ValueError("需要完整 96 窗示例")
    color, base, ink, muted = "#00796f", "#446995", "#152e46", "#50677c"
    it, server = [[float(r[k+"_kW"]) for r in data] for k in ("it","server")]
    shared = float(data[0]["shared_kW"])
    groups = [float(data[0][g+"_kW"]) for g in ("network","storage","rack_it")]
    if not all(abs(i-s-shared)<1e-8 for i,s in zip(it,server)) or min(server)<500 or max(it)>580:
        raise ValueError("图适用于原始 demo32 情景")
    out = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1100 612" width="1100" height="612">',
           '<title>百台服务器演示日各时段交流输入与完整 IT 平均功率</title>',
           '<rect width="1100" height="612" fill="white"/>',
           '<g font-family="Microsoft YaHei, Noto Sans CJK SC, sans-serif">']
    def label(x,y,txt,size=16,fill=ink,weight=400,anchor="start"):
        out.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" font-weight="{weight}" text-anchor="{anchor}">{txt}</text>')
    def line(x1,y1,x2,y2,c,width=1):
        out.append(f'<path d="M{x1} {y1}L{x2} {y2}" stroke="{c}" stroke-width="{width}"/>')
    label(38,44,"百台服务器典型日  /  机外设备配置不变时的 IT 功率",26,ink,700)
    label(38,78,f"每窗增加 {shared:.5f} kW，全日增加 {math.fsum(it)/4-math.fsum(server)/4:.2f} kWh。",18,muted)
    for x,txt,c in [(710,"服务器交流输入",base),(923,"完整 IT",color)]:
        line(x,71,x+34,71,c,4)
        label(x+45,77,txt,17,c,700)
    label(38,120,"15 分钟平均功率（kW）",16,muted)
    def y(q):
        return round(390-(q-500)*3.05,3)
    for q in range(500,581,20):
        line(85,y(q),1045,y(q),"#d9e3eb")
        label(70,y(q)+5,str(q),15,muted,400,"end")
    for hour in range(0,25,3):
        x=85+40*hour
        label(x,416,f"{hour:02d}:00",15,muted,400,"middle")
    def points(values):
        return [(85+10*(i+j),y(q)) for i,q in enumerate(values) for j in (0,1)]
    def poly(coords):
        return " ".join(f"{x},{z}" for x,z in coords)
    out.append(f'<polygon points="{poly(points(it)+points(server)[::-1])}" fill="#d8f2eb"/>')
    for values,c in ((server,base),(it,color)):
        out.append(f'<polyline points="{poly(points(values))}" fill="none" stroke="{c}" stroke-width="3" stroke-linejoin="round"/>')
    x=85+10*it.index(max(it))+5
    line(x,129,x,y(max(it)),color,1.5)
    label(x,120,f"完整 IT 最高窗均值 {max(it):.2f} kW",16,color,700,"middle")
    label(38,465,"机外功率构成",18,ink,700)
    label(1045,465,"按站点装机数取整，4 组等效设备",15,muted,400,"end")
    x=39
    for q,c in zip(groups,("#17617a","#35a392","#d99c3d")):
        width=1006*q/shared
        line(x,493,x+width,493,c,20)
        x+=width
    for x,q,name,c in zip((39,388,731),groups,("网络","独立存储","机柜共享 IT"),("#17617a","#147464","#905d11")):
        label(x,538,f"{name}   {q:.5f} kW  ·  {100*q/shared:.1f}%",17,c,700)
    line(39,558,1045,558,"#d9e3eb")
    label(39,588,"情景 demo32   /   北京时间   /   数量为演示假设，未计制冷、供配电及其他设施，未作现场精度验证。",15,muted)
    out.append("</g></svg>")
    (folder/"day.svg").write_text("\n".join(out),encoding="utf8")

if __name__ == "__main__":
    plot(Path(sys.argv[1]))
