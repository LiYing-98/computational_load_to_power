"""Generate scalable, offline research figures from the saved tables. No plotting dependencies."""
import argparse
import csv
import math
import json
from html import escape
from pathlib import Path

INK = "#132F43"
MUTED = "#476174"
GRID = "#D9E4E7"
PALE = "#EDF6F5"
TEAL = "#007E77"
BLUE = "#3265B9"
AMBER = "#B66B08"
RED = "#CA4938"
VIOLET = "#7455AA"
W = 1100
MASS = [("C0",BLUE),("C1",TEAL),("C2",AMBER)]
MODES = [("A",INK),("B",BLUE),("C",RED),("D",TEAL)]


def read(path):
    with Path(path).open(encoding="utf-8-sig",newline="") as s:
        return list(csv.DictReader(s))


def f(row, k):
    return float(row[k])


class Scene:
    def __init__(self, name, title, note, source, height=535):
        self.name, self.height, self.title, self.source = name, height, title, source
        self.ops=[]
        self.rect(0,0,W,height,"#FFFFFF")
        self.rect(10,16,6,26,TEAL)
        self.text(30,37,title,25,INK,bold=True)
        self.text(W-18,35,note,17,MUTED,"end")
        self.line([(14,height-37),(W-14,height-37)],GRID,1)
        self.text(17,height-12,source,16,MUTED)
        self.text(W-17,height-12,"风冷  /  合成情景",16,MUTED,"end")

    def text(self,x,y,value,size=17,color=INK,anchor="start",bold=False):
        self.ops.append(("text",x,y,str(value),size,color,anchor,bold))

    def rect(self,x,y,w,h,color):
        self.ops.append(("rect",x,y,w,h,color))

    def line(self,points,color=INK,width=2,dash=()):
        if len(points)>1:
            self.ops.append(("line",points,color,width,dash))

    def dot(self,x,y,color=TEAL,r=4.5):
        self.ops.append(("dot",x,y,color,r))

    def legend(self,x,y,items):
        for label,color,dx in items:
            self.line([(x,y-6),(x+25,y-6)],color,3.5)
            self.text(x+32,y,label,17,color)
            x+=dx

    def svg(self):
        body=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{self.height}" '
              f'viewBox="0 0 {W} {self.height}" role="img"><title>{escape(self.title)}</title>',
              '<g font-family="Microsoft YaHei, PingFang SC, Noto Sans CJK SC, Arial, sans-serif">']
        for op in self.ops:
            if op[0]=="text":
                _,x,y,value,size,color,anchor,bold=op
                body.append(f'<text x="{x:.2f}" y="{y:.2f}" text-anchor="{anchor}" fill="{color}" '
                            f'font-size="{size}" font-weight="{700 if bold else 400}">{escape(value)}</text>')
            if op[0]=="rect":
                _,x,y,w,h,color=op
                body.append(f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" fill="{color}"/>')
            if op[0]=="dot":
                _,x,y,color,r=op
                body.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r}" fill="{color}"/>')
            if op[0]=="line":
                _,pts,color,width,dash=op
                data=" ".join(f"{x:.2f},{y:.2f}" for x,y in pts)
                extra=' stroke-dasharray="'+" ".join(map(str,dash))+'"' if dash else ""
                body.append(f'<polyline fill="none" stroke="{color}" stroke-width="{width}" '
                            f'stroke-linejoin="round" {extra} points="{data}"/>')
        return "\n".join(body+["</g>","</svg>",""])


class Panel:
    def __init__(self,g,x,y,w,h,xlim,ylim,title,x_ticks,y_ticks,*,shade=(),vertical=()):
        self.g,self.x,self.y,self.w,self.h=g,x,y,w,h
        self.x0,self.x1=xlim
        self.y0,self.y1=ylim
        g.text(x,y-16,title,18,INK,bold=True)
        for start,end,color in shade:
            g.rect(self.X(start),y,self.X(end)-self.X(start),h,color)
        for item in y_ticks:
            n,s=item if isinstance(item,tuple) else (item,f"{item:g}")
            iy=self.Y(n)
            g.line([(x,iy),(x+w,iy)],GRID if n else "#93ABBA",1.1)
            g.text(x-11,iy+6,s,16,MUTED,"end")
        for item in x_ticks:
            n,s=item if isinstance(item,tuple) else (item,f"{item:g}")
            ix=self.X(n)
            g.line([(ix,y+h),(ix,y+h+5)],MUTED,1)
            g.text(ix,y+h+25,s,16,MUTED,"middle")
        for pos in vertical:
            g.line([(self.X(pos),y),(self.X(pos),y+h)],"#88A6A7",1.3,(6,5))
        g.line([(x,y),(x,y+h),(x+w,y+h)],"#96ADBA",1.1)

    def X(self,v):
        return self.x+(v-self.x0)*self.w/(self.x1-self.x0)

    def Y(self,v):
        return self.y+self.h-(v-self.y0)*self.h/(self.y1-self.y0)

    def plot(self,points,color,width=3,dash=(),markers=False):
        xy=[(self.X(x),self.Y(y)) for x,y in points]
        if any(x<self.x-.01 or x>self.x+self.w+.01 or y<self.y-.01 or y>self.y+self.h+.01 for x,y in xy):
            raise ValueError("out of plot bounds: "+self.g.name)
        self.g.line(xy,color,width,dash)
        if markers:
            for x,y in xy:
                self.g.dot(x,y,color,4.3)

    def steps(self,rows,column,color,unit=3600,dash=(),width=2.7):
        pts=[]
        for r in rows:
            t=f(r,"t_s")/unit
            b=(f(r,"t_s")+f(r,"dt_s"))/unit
            z=f(r,column)
            if not pts or abs(pts[-1][1]-z)>1e-9:
                pts.extend([(t,z),(b,z)])
            else:
                pts[-1]=(b,z)
        self.plot(pts,color,width,dash)



def doc(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


ROOT = Path(__file__).resolve().parent


def clock_plot(folder):
    source = doc(ROOT/"review/before_01/clocks.json")["cases"]
    original = {x["id"]:x["detail"] for x in source}
    data = read(folder/"diagnostics/discrete_clocks.csv")
    g = Scene("01_clocks","同一条指令，观察时刻不再改写结果","5 秒离散控制    /    14:00 限电 10%",
              "修前诊断 clocks.json    ·    diagnostics/discrete_clocks.csv    ·    diagnostics/time.json",510)
    g.text(34,88,"仅改变报告或并行策略时，首步电功率超限量（kW）",18,INK,bold=True)
    g.legend(44,122,[("修前 B",BLUE,112),("修前 C",AMBER,115),("修后 B、C",TEAL,145)])
    for i,(key,sub,label) in enumerate([("original","plain","对照"),("cut_50401","cut_50401","加 1 秒观测"),
                                        ("period_11","period_11","11 秒报表"),("idle","idle","无动作策略")]):
        y=168+i*70
        g.text(138,y+7,label,16,MUTED,"end")
        g.line([(155,y+22),(515,y+22)],GRID,1)
        for j,(mode,color) in enumerate([("B",BLUE),("C",AMBER)]):
            x=original[key+".strict"][mode]["cap_miss_peak_kW"]
            g.rect(155,y-20+20*j,x*15,15,color)
            if x>.001:
                g.text(163+x*15,y-7+20*j,f"{x:.2f}",15,color)
        if not i:
            g.text(176,y+5,"均为 0",16,MUTED)
        q = [f(r,"cap_miss_kW") for r in data if r["case"]==sub and r["mode"] in ("B","C")]
        if len(q)!=2 or max(q)>1e-6:
            raise ValueError("clock invariance")
        g.dot(155,y,TEAL,5)
        g.text(538,y+6,"0",17,TEAL,"end",True)
    g.text(36,451,"修后各组均持续 900 秒。小于 0.000001 kW 按 0 显示。",15,MUTED)
    g.line([(568,72),(568,450)],GRID,1.3)
    old = original["direct_900"]["states_T_Q"]
    new = doc(folder/"diagnostics/time.json")["long_windows"]
    p=Panel(g,652,151,392,242,(0,30),(22,29),"跨窗传态的室温（℃）",[(0,"起点"),(15,"15 分"),(30,"30 分")],[22,23,24,25,26,27,28,29],
            shade=[(0,30,"#F6F9FA")])
    g.legend(644,96,[("修前单步 900 秒",RED,193),("修后自动细分",TEAL,170)])
    for vals,color in [([v[0] for v in old],RED),([v["T1_C"] for v in new],TEAL)]:
        p.plot([(0,24.25),(15,vals[0]),(30,vals[1])],color,3.1,markers=True)
        for j,v in enumerate(vals):
            g.text(p.X(15*(j+1))-5,p.Y(v)+(-10 if v>=24 else 21),
                   f"{v:.4f}" if color==TEAL else f"{v:g}",16,color,"end",True)
    g.text(648,451,"标记为窗末状态，连线仅帮助读数。",15,MUTED)
    return g


def strict_plot(folder):
    g=Scene("02_strict","控制与积分同步细化，严格履约结论会变","原离散判据    /    失败步后解除",
            "flex.csv    ·    refined/flex.csv    /    时长取 60 分钟申请中首个失败步之前的完整段",475)
    g.text(40,91,"相同 273 个工况的首限归类（个）",18,INK,bold=True)
    g.legend(42,132,[("可行",TEAL,106),("爬坡冲突",BLUE,155),("温度越带",AMBER,150)])
    rows=read(folder/"flex.csv")
    for j,(data,label) in enumerate([(rows,"5 秒"),(read(folder/"refined/flex.csv"),"2.5 秒")]):
        counts=[sum(r["feasible"]=="true" for r in data)]+[sum(r["first_limit"]==reason for r in data)
                       for reason in ("ramp_cap_conflict","temperature_band")]
        g.text(102,209+96*j,label,17,MUTED,"end")
        x=118
        for value,col in zip(counts,[TEAL,BLUE,AMBER]):
            w=395*value/273
            g.rect(x,178+96*j,w,47,col)
            g.text(x+w/2,207+96*j if w>26 else 166+96*j,value,17,"#FFFFFF" if w>26 else col,"middle",True)
            x+=w
    g.text(48,388,"步长减半时，单步允许变冷量由 150 降为 75 kW 热。",16,MUTED)
    g.line([(550,70),(550,405)],GRID,1.2)
    p=Panel(g,633,156,417,211,(-.55,2.55),(0,2400),"10% 限电下，越带前持续时长（秒）",[(0,"C0"),(1,"C1"),(2,"C2")],[0,600,1200,1800,2400])
    g.legend(628,94,[("B 直接限电",BLUE,157),("C 预冷后限电",TEAL,174)])
    for i,(mass,_) in enumerate(MASS):
        for j,(mode,color) in enumerate([("B",BLUE),("C",TEAL)]):
            row = next(r for r in rows if r["mass_mode"]==mass and r["strategy"]==mode
                       and f(r,"duration_min")==60 and f(r,"request")==.1)
            value=f(row,"duration_bound_s")
            x=p.X(i)+49*(j-.5)
            g.rect(x-19,p.Y(value),38,p.Y(0)-p.Y(value),color)
            g.text(x,p.Y(value)-8,f"{value:.0f}",16,color,"middle",True)
    g.text(634,422,"5 秒离散控制，C 提前 60 分钟预冷。",15,MUTED)
    return g


def ramp_plot(folder):
    source=read(folder/"fixed/event_start.csv")
    g=Scene("03_ramp","同一控制周期内，末值不能代表整段平均","制冷电功率    /    0.625 秒积分",
            "fixed/event_start.csv    /    左图含连续爬坡与 COP 更新，右图为同一轨迹的局部放大",487)
    g.legend(65,81,[("直接限电 B",BLUE,165),("预冷后限电 C",TEAL,187),("同期 A 的 90% 上限",AMBER,205)])
    for start,end,x,limits,yrange in [
        (0,10,81,(85,170),[90,110,130,150,170]),(4.9,6.3,632,(135.25,135.55),[135.25,135.35,135.45,135.55])]:
        tt=[0,2,4,6,8,10] if start==0 else [5,5.25,5.5,5.75,6,6.25]
        p=Panel(g,x,142,406,231,(start,end),limits,
                "电功率（kW）" if not start else "第 5 秒附近的 B（kW）",tt,yrange,vertical=[5])
        for mode,col in [(None,AMBER),("B",BLUE),("C",TEAL)]:
            if start and mode=="C":
                continue
            xy=[]
            for r in source:
                if f(r,"configured_h_s")!=.625 or r["mode"]!=(mode or "B"):
                    continue
                t=f(r,"t_s")-50400
                u=t+f(r,"dt_s")
                if t>=end or u<=start:
                    continue
                q=f(r,"q0_kWth")
                target=f(r,"q_target_kWth")
                for z in sorted(set([max(t,start),min(u,end),max(t,start,min(u,end,t+abs(target-q)/30))])):
                    val = q+math.copysign(min(abs(target-q),30*(z-t)),target-q)
                    xy.append((z,val/f(r,"cop") if mode else f(r,"cap_kW")))
            p.plot(xy,col,2.5,(6,4) if not mode else ())
        g.text(x+203,429,"限电开始后经过时间（秒）",16,MUTED,"middle")
    return g


def response_plot(folder):
    rows=read(folder/"response.csv")
    g=Scene("04_response","考核时点决定是否达标","固定 5 秒控制    /    同一条轨迹持续限电 900 秒",
            "response.csv    /    单元格数值为最大正超限或实际均值减允许均值（kW），颜色表示综合判定",502)
    g.legend(717,79,[("达标",TEAL,109),("未达标",RED,113)])
    g.text(35,80,"电功率差（kW）  ·  平均值计入最初爬坡",17,MUTED)
    for i,label in enumerate(["策略","积分步长","立即","2 秒后","5 秒后","10 秒后","15 分钟平均"]):
        g.text([94,225,377,530,683,836,989][i],122,label,17,INK,"middle",True)
    for i,r in enumerate(sorted(rows,key=lambda v:(v["mode"],-f(v,"dt_s")))):
        y=137+38*i+(9 if i>=4 else 0)
        if i%4==0:
            g.rect(20,y,145,149,PALE)
            g.text(92,y+66,r["mode"],23,INK,"middle",True)
            g.text(92,y+97,"直接限电" if not i else "预冷限电",16,MUTED,"middle")
        g.text(225,y+23,f'{f(r,"dt_s"):g} 秒',17,MUTED,"middle")
        for j,grace in enumerate([0,2,5,10,None]):
            ok=r["mean_ok" if grace is None else f"ok_{grace}s"]=="true"
            value=-f(r,"mean_margin_kW") if grace is None else f(r,f"max_excess_{grace}s_kW")
            text=f"{value:+.4f}" if grace is None else ("0" if abs(value)<1e-6 else f"{value:.4f}")
            x=377+j*153
            g.rect(x-74,y,148,35,"#E0F2EC" if ok else "#FCEAE4")
            g.text(x,y+24,text,17,TEAL if ok else "#A23528","middle",True)
    return g


def pre_plot(folder):
    g=Scene("05_precooling","提前 15 分钟后，继续预冷的削减增益很小","14:00 事件    /    5 秒离散控制",
            "scenarios.csv    /    0 分钟采用直接限电 B，其余为 C。线段仅连接已算情景",485)
    data=sorted((r for r in read(folder/"scenarios.csv") if r["mode"] in "BC" and f(r,"event_start_s")==50400),
                key=lambda r:f(r,"pre_min"))
    g.legend(60,80,[("平均削减",TEAL,154),("最小削减",BLUE,153)])
    g.legend(610,80,[("预冷段增耗",AMBER,165),("全天净增耗",RED,165)])
    for i,(x,limits,y_ticks,title,items) in enumerate([
        (78,(14,21),[14,15,16,17,18,19,20,21],"事件期制冷电功率削减（kW）",
          [("avg_shed_kW",TEAL),("min_shed_kW",BLUE)]),
        (626,(-2,13),[-2,0,2,4,6,8,10,12],"相对正常控制的电量差（kWh）",
          [("pre_delta_kWh",AMBER),("day_delta_kWh",RED)])]):
        p=Panel(g,x,139,429,238,(0,60),limits,title,[0,5,10,15,30,45,60],y_ticks,
                vertical=[15],shade=[(15,60,"#F6F9FA")])
        for col,color in items:
            p.plot([(f(r,"pre_min"),f(r,col))for r in data],color,3,markers=True)
        key,c=items[i]
        for r in [data[3],data[-1]]:
            v=f(r,key)
            g.text(p.X(f(r,"pre_min"))-3,p.Y(v)-12,f"{v:.2f}",16,c,"end",True)
        g.text(x+215,432,"提前预冷时间（分钟）",16,MUTED,"middle")
    return g


def peak_plot(folder):
    g=Scene("06_peaks","事件窗削减不等于全日削峰","IT 与制冷小计    /    每 15 分钟固定窗口",
            "scenarios.csv    /    单位 kW，右列为各自全天最高窗及其起点。C 提前 60 分钟预冷",544)
    all_rows=read(folder/"scenarios.csv")
    g.legend(178,87,[("事件窗",BLUE,152),("下一窗",TEAL,154),("全天最高窗",AMBER,175)])
    g.text(1045,87,"全日峰值与峰时",17,INK,"end",True)
    for i,s in enumerate([50400,47700]):
        cases={r["mode"]:r for r in all_rows if f(r,"event_start_s")==s and f(r,"pre_min") in (0,60)}
        for j,mode in enumerate("ABCD"):
            row=cases[mode]
            t=f(row,"pair_peak_fixed15_start_s")
            y=128+43*j+182*i
            if j%2==0:
                g.rect(20,y-20,1050,40,"#F4F8FA")
            if not j:
                g.text(34,y+6,"14:00" if not i else "13:15",17,INK,"start",True)
            g.text(127,y+5,mode,17,INK,"middle",True)
            xx = lambda power: 179+(power-680)*8.35
            for k,(col,color) in enumerate([("pair_event_avg_kW",BLUE),("pair_next15_avg_kW",TEAL),
                                           ("pair_peak_fixed15_kW",AMBER)]):
                v=xx(f(row,col))
                if k<2:
                    g.line([(xx(680),y-7+14*k),(v,y-7+14*k)],color,3.7)
                    g.dot(v,y-7+14*k,color,4.3)
                else:
                    g.line([(v,y-15),(v,y+15)],color,3)
            g.text(941,y+5,f'{f(row,"pair_peak_fixed15_kW"):.2f}',17,INK,"end",True)
            g.text(1047,y+5,f"{int(t)//3600:02d}:{int(t)%3600//60:02d}",16,MUTED,"end")
    g.line([(20,284),(1070,284)],GRID,1.2)
    for power in range(680,761,10):
        x=xx(power)
        g.line([(x,455),(x,462)],MUTED,1.2)
        g.text(x,481,str(power),16,MUTED,"middle")
    g.text(916,481,"小计功率（kW）",16,MUTED)
    return g


def all_scenes(folder):
    return [build(folder) for build in (clock_plot,strict_plot,ramp_plot,response_plot,pre_plot,peak_plot)]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--exports",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    scenes=all_scenes(args.exports)
    args.out.mkdir(parents=True,exist_ok=False)
    for g in scenes:
        with (args.out/(g.name+".svg")).open("x",encoding="utf-8",newline="\n") as w:
            w.write(g.svg())
        print(g.name,g.title)


if __name__=="__main__":
    main()
