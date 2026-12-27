"""Generate scalable, offline research figures from the saved tables. No plotting dependencies."""
import argparse
import csv
import math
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
        self.text(W-17,height-12,"DX_DAY_V1  /  规划情景",16,MUTED,"end")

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


def heat_chart(folder):
    data=[r for r in read(folder/"windows.csv") if r["mode"]=="A"]
    g=Scene("01_heat","稳态显热由 IT 主导","A  /  目标 24℃  /  15 分钟窗均值",
            "底表  windows.csv · mode=A     热量除以各窗时长，传入机房为正。")
    for i,r in enumerate(data):
        r.update(t_s=i*900,dt_s=900)
        for k in ("load","it","env","solar","air","light","other"):
            r[k]=4*f(r,"Q_"+k+"_kWhth")
    ticks=[(t,f"{t}时") for t in [0,6,12,18,24]]
    p=Panel(g,73,135,440,282,(0,24),(500,620),"总显热与 IT 放热  /  kW 热",ticks,[500,530,560,590,620])
    q=Panel(g,615,135,436,282,(0,24),(0,16),"其余五项显热  /  kW 热",ticks,[0,4,8,12,16])
    g.legend(75,80,[("总显热",TEAL,131),("IT 放热",INK,135)])
    g.legend(565,80,[("围护",BLUE,97),("日射",AMBER,97),("新风",TEAL,97),("照明",VIOLET,97),("其他",MUTED,84)])
    p.steps(data,"load",TEAL)
    p.steps(data,"it",INK)
    for k,c in [("env",BLUE),("solar",AMBER),("air",TEAL),("light",VIOLET),("other",MUTED)]:
        q.steps(data,k,c,width=2.4)
    g.text(560,480,"两幅图纵轴尺度不同。日射在夜间降至零，照明及其他热源全天开启。",17,MUTED,"middle")
    return g


def cop_chart(folder):
    v=read(folder/"cop_sweep.csv")
    g=Scene("02_cop","同一显冷量下的温度效应","净显冷量固定为 550 kW  /  稳态",
            "底表  cop_sweep.csv     折线只连接试算点，灰色虚线为固定额定 COP 对照。")
    ticks=[15,20,25,30,35,40,45]
    g.legend(150,80,[("室内 22℃",BLUE,210),("室内 24℃",TEAL,210),("室内 26℃",AMBER,210),("固定额定 COP",MUTED,230)])
    for sub,(k,y,yt,label,fix) in enumerate([
            ("cop",(0,13),[0,2,4,6,8,10,12],"净显冷 COP  /  kW 热 / kW 电",4),
            ("P_cool_kW",(0,200),[0,40,80,120,160,200],"整套制冷电功率  /  kW",137.5)]):
        panel=Panel(g,68+sub*553,135,445,282,(15,45),y,label,ticks,yt)
        panel.plot([(15,fix),(45,fix)],MUTED,2.2,(8,5))
        for t,color in [(22,BLUE),(24,TEAL),(26,AMBER)]:
            panel.plot([(f(x,"T_out_C"),f(x,k)) for x in v if f(x,"T_C")==t],
                       color,3.5 if t==24 else 2.4,markers=True)
        g.text(panel.x+panel.w/2,480,"室外干球温度  /  ℃",17,MUTED,"middle")
    return g


def step_chart(folder):
    r=read(folder/"step_response.csv")
    g=Scene("03_step","阶跃响应与热容","合成阶跃  /  5 秒步长  /  时间以分钟计",
            "底表  step_response.csv     10、25 分钟改变 IT，40 分钟室外升温 5 K。",720)
    r1=[x for x in r if x["label"]=="C1x5" and x["control"]=="ramp"]
    ticks=[0,10,20,25,30,40,50,55]
    p=Panel(g,88,102,966,111,(0,55),(100,200),"C1 五倍  /  实际制冷电功率  kW",ticks,[100,125,150,175,200],
            vertical=(10,25,40))
    p.steps(r1,"P_cool_kW",TEAL,60)
    g.text(1020,125,"室外升温",16,AMBER,"end")
    q=Panel(g,88,303,966,133,(0,55),(-.05,.05),"室温相对 24℃ 的偏差  /  K",ticks,[-.04,-.02,0,.02,.04],
            vertical=(10,25,40))
    g.legend(501,287,[("C0",BLUE,80),("C1 五倍",TEAL,134),("C2",AMBER,83),("瞬时跟踪",MUTED,115)])
    q.plot([(0,0),(55,0)],MUTED,1.7,(5,4))
    for mass,color in [("C0",BLUE),("C2",AMBER),("C1x5",TEAL)]:
        values=[((f(x,"t_s")+f(x,"dt_s"))/60,f(x,"T1_C")-24) for x in r if x["label"]==mass and x["control"]=="ramp"]
        q.plot([(0,0)]+values,color,2.7)
    for i,t in enumerate((600,1500)):
        h=Panel(g,87+526*i,532,426,94,(t-5,t+15),(480,740),
            ("负荷上跳" if not i else "负荷下跳")+"  /  kW 热，横轴秒",list(range(t-5,t+16,5)),[500,600,700])
        sub=[x for x in r1 if t-5<=f(x,"t_s")<t+15]
        h.steps(sub,"Q_load_kW",INK,1,width=2)
        h.steps(sub,"Q_cool_kW",RED,1,dash=(7,4),width=3)
    g.legend(743,490,[("净热负荷",INK,145),("实际移热",RED,145)])
    return g


def event_chart(folder):
    g=Scene("04_strategies","事件前后制冷功率与室温","C1 五倍  /  5 秒子步  /  当地时间",
            "底表  event_series.csv     浅蓝为预冷时段，浅橙为限电或调温时段。",685)
    rr=read(folder/"event_series.csv")
    g.legend(125,76,[("A 正常",INK,167),("B 直接削峰",BLUE,185),("C 预冷后削峰",RED,223),
                     ("D 调温",TEAL,162),("电上限",VIOLET,120)])
    times=[(t,f"{t//60:02d}:{t%60:02d}") for t in range(780,886,15)]
    kwargs=dict(shade=[(780,840,"#EDF5FB"),(840,855,"#FCEED9")],vertical=(780,840,855))
    a=Panel(g,82,127,975,187,(775,885),(75,220),"制冷电功率  /  kW",times,[80,110,140,170,200],**kwargs)
    b=Panel(g,82,401,975,185,(775,885),(21.7,26.3),"等效室温  /  ℃",times,[22,23,24,25,26],**kwargs)
    for y in (22,26):
        b.plot([(775,y),(885,y)],MUTED,1.7,(7,5))
    paths={k:[r for r in rr if r["mode"]==k] for k,_ in MODES}
    for k,color in MODES:
        data=paths[k]
        a.steps(data,"P_cool_kW",color,60,width=2.8,dash=(5,3) if k=="D" else ())
        b.plot([(f(r,"t_s")/60,f(r,"T0_C")) for r in data]+[(885,f(data[-1],"T1_C"))],
               color,2.7,(6,4) if k=="D" else ())
    cap=[v for v in paths["B"] if v["cap_kW"]]
    a.steps(cap,"cap_kW",VIOLET,60,dash=(4,6),width=2)
    g.text(1055,384,"灰虚线为 22 至 26℃ 情景温带",16,MUTED,"end")
    g.text(550,640,"B 和 C 的电功率在事件后段重合。解除限电后的峰值按子步记录。",17,MUTED,"middle")
    return g



def grid_chart(folder):
    g=Scene("05_duration","各时长的最大持续电功率","5 秒网格  /  仅列全程可行键  /  单位 kW",
            "底表  power_duration.csv     取同一时长各可行策略参数的最小送达功率中的最大值。",547)
    records=read(folder/"power_duration.csv")
    grid={(r["mass_mode"],r["strategy"],int(f(r,"duration_min"))):r for r in records}
    mins=[1,2,5,10,15,30,60]
    g.legend(279,79,[("C0 空气",BLUE,170),("C1 空气五倍",TEAL,211),("C2 分项",AMBER,130)])
    for idx,(key,label) in enumerate([("B","B 直接削减"),("C","C 预冷后削减"),("PRE","PRE 预冷增载")]):
        p=Panel(g,61+idx*358,136,298,265,(-.5,6.5),(0,45),label+"  /  kW",
                [(i,str(t)) for i,t in enumerate(mins)],[0,10,20,30,40])
        for j,(mass,color) in enumerate(MASS):
            for i,m in enumerate(mins):
                r=grid[mass,key,m]
                x=p.X(i)+(j-1)*10
                if not int(r["feasible_count"]):
                    g.text(x,p.Y(0)-6,"×",14,color,"middle")
                else:
                    v=f(r,"max_sustained_kW")
                    assert p.y0<=v<=p.y1
                    g.rect(x-4,p.Y(v),8,p.Y(0)-p.Y(v),color)
    g.text(W/2,465,"指令时长  /  分钟，横轴按试算档位等距排列",17,INK,"middle")
    g.text(W/2,493,"三类事件均从 14:00 开始。PRE 为独立预冷，正值表示相对 A 增载。",16,MUTED,"middle")
    return g


def cycle_chart(folder):
    g=Scene("06_cycle","预冷、事件与恢复的净电量","C1 五倍  /  5 秒积分  /  各段均取策略减 A",
            "底表  metrics.csv · phase_balance.csv     恢复段积分至日末。最大反弹取解除指令后相对 A 的最大增载。")
    m={r["mode"]:r for r in read(folder/"metrics.csv")}
    p=Panel(g,78,143,570,264,(-.5,2.5),(-7.5,14),"分段电量差  /  kWh",
            [(0,"B 直接削峰"),(1,"C 预冷后削峰"),(2,"D 调温")],[-5,0,5,10])
    q=Panel(g,754,143,294,264,(-.5,2.5),(0,58),"最大反弹  /  kW",[(0,"B"),(1,"C"),(2,"D")],[0,15,30,45])
    keys=[("pre_delta_kWh",1,"预冷",BLUE),("event_reduction_kWh",-1,"事件",TEAL),
          ("recovery_delta_kWh",1,"恢复",AMBER),("day_delta_kWh",1,"全日",INK)]
    g.legend(94,80,[(label,c,139) for _,_,label,c in keys]+[("解除后反弹",RED,150)])
    for i,k in enumerate("BCD"):
        for j,(field,sign,_,col) in enumerate(keys):
            v=f(m[k],field)*sign
            x=p.X(i)+(j-1.5)*41
            g.rect(x-13,min(p.Y(v),p.Y(0)),26,abs(p.Y(0)-p.Y(v)),col)
            g.text(x,p.Y(v)+(-8 if v>=0 else 18),f"{v:.2f}" if v else "0",14,col,"middle")
        v=f(m[k],"rebound_kW")
        x=q.X(i)
        g.rect(x-21,q.Y(v),42,q.Y(0)-q.Y(v),RED)
        g.text(x,q.Y(v)-10,f"{v:.2f}",16,RED,"middle")
    g.text(W/2,478,"正值为增耗或增载，负值为减耗。左图单位为电量，右图单位为电功率。",17,MUTED,"middle")
    return g


def sensitivity_chart(folder):
    g=Scene("07_resolution","指令刚下达时的爬坡影响","C1 五倍  /  10% 限电  /  完整执行 15 分钟",
            "底表  event_series.csv · switching.csv     仅作步长诊断。实线按每步实际功率保持，子步间不插值。",546)
    records=read(folder/"event_series.csv")+read(folder/"switching.csv")
    tests=[(5,TEAL),(2.5,BLUE),(1.25,AMBER),(.625,RED)]
    g.legend(110,77,[(f"{dt:g} 秒",c,157) for dt,c in tests]+[("限电上限",VIOLET,190)])
    for i,(key,title) in enumerate([("B","B 直接削峰"),("C","C 预冷后削峰")]):
        p=Panel(g,76+i*543,134,443,278,(-1,6),((130,166) if i==0 else (85,166)),title+"  /  制冷电功率 kW",
                [-1,0,1,2,3,4,5,6],[130,135,140,145,150,155,160,165] if i==0 else [90,105,120,135,150,165],vertical=(0,))
        for dt,c in tests:
            rr=[r for r in records if r["mode"]==key and f(r,"dt_s")==dt and
                -1-dt < f(r,"t_s")-50400 < 6]
            pts=[]
            for r in rr:
                t=f(r,"t_s")-50400
                v=f(r,"P_cool_kW")
                pts.extend([(max(-1,t),v),(min(t+dt,6),v)])
            if not pts or pts[0][0]!=-1 or pts[-1][0]!=6:
                raise ValueError("incomplete switching time series")
            p.plot(pts,c,4.7 if dt==5 else 2.7,dash=(7,5) if dt==2.5 and key=="B" else ())
        limit=next(f(x,"cap_kW") for x in rr if x["cap_kW"])
        p.plot([(0,limit),(6,limit)],VIOLET,2,(6,5))
    g.text(W/2,466,"相对 14:00 的时间  /  秒",17,INK,"middle")
    g.text(W/2,492,"纵轴尺度不同。B 的 5 秒与 2.5 秒线重合。5 秒下 C 首步低于上限，更短步长可见超限。",16,MUTED,"middle")
    return g


def electric_chart(folder):
    day=[r for r in read(folder/"windows.csv") if r["mode"]=="A"]
    assert len(day)==96 and all(f(r,"duration_s")==900 for r in day)
    for i,r in enumerate(day):
        r.update(t_s=i*900,dt_s=900,fixed_kW=f(r,"Q_cool_kWhth")*3600/(900*4))
    g=Scene("08_electric","百台演示日的电力需求","A  /  C1 五倍  /  每 15 分钟平均电功率",
            "底表  windows.csv · mode=A     固定效率对照逐窗使用相同移热量，额定 COP 取 4。")
    ticks=[(t,f"{t}时") for t in [0,6,12,18,24]]
    p=Panel(g,73,135,440,282,(0,24),(500,760),"IT 与 IT＋制冷小计  /  kW",ticks,[500,550,600,650,700,750])
    q=Panel(g,615,135,436,282,(0,24),(80,170),"制冷电功率  /  kW",ticks,[80,100,120,140,160])
    g.legend(75,80,[("完整 IT",INK,160),("IT＋制冷",TEAL,167)])
    g.legend(610,80,[("变温 COP",BLUE,169),("固定 COP",AMBER,170)])
    p.steps(day,"P_pair_kW",TEAL)
    p.steps(day,"it_kW",INK)
    q.steps(day,"P_cool_kW",BLUE)
    q.steps(day,"fixed_kW",AMBER,dash=(7,4))
    g.text(W/2,478,"当地时间  /  小时。曲线不含供配电损耗、照明用电和其他设施用电。",17,MUTED,"middle")
    return g


def all_scenes(folder):
    return [fn(Path(folder)) for fn in (heat_chart,cop_chart,step_chart,event_chart,
                                         grid_chart,cycle_chart,sensitivity_chart,electric_chart)]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exports",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    scenes=all_scenes(args.exports)
    args.out.mkdir(parents=True,exist_ok=False)
    for g in scenes:
        with (args.out/(g.name+".svg")).open("x",encoding="utf-8",newline="\n") as w:
            w.write(g.svg())
        print(g.name,g.title)


if __name__=="__main__":
    main()
