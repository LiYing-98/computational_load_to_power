"""Figures directly from annual billing tables and physical step traces (Pillow)."""
import argparse
import csv
from functools import lru_cache
import gzip
import hashlib
import json
import math
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


W,H,S=1800,1060,2
INK,GREY,GRID,TINT="#142F48","#4C6377","#D7E4ED","#F1F6F9"
DX,FC="#6351A3","#067E71"
BLUE,RUST,RED="#155C9F","#BE510D","#BD2733"
STRATEGIES=("fixed","capacity")
GROUPS=("A","B","C")
NAMES={"A":"原版对照","B":"物理验算","C":"工程估算"}
PROVENANCE={}


def records(root,file):
    file_path=root/file
    with file_path.open("rb") as f:
        PROVENANCE[file]=hashlib.file_digest(f,"sha256").hexdigest()
    opener=gzip.open if file.endswith(".gz") else open
    with opener(file_path,"rt",encoding="utf-8-sig",newline="") as f:
        yield from csv.DictReader(f)


def require(ok,message):
    if not ok:
        raise ValueError(message)


@lru_cache(None)
def font(size,bold):
    windows=Path(os.environ.get("WINDIR","C:/Windows"))/"Fonts"
    for name in (windows/("msyhbd.ttc" if bold else "msyh.ttc"),
                 windows/("Dengb.ttf" if bold else "Deng.ttf"),
                 Path("/System/Library/Fonts/PingFang.ttc"),
                 Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")):
        if name.is_file():
            return ImageFont.truetype(str(name),round(S*size))
    raise RuntimeError("Provide a CJK font")


def pt(x,y):
    return round(S*x),round(S*y)


class Chart:
    def __init__(self,num,title,note):
        self.im=Image.new("RGB",(S*W,S*H),"white")
        self.d=ImageDraw.Draw(self.im)
        self.label(60,55,title,40,bold=True)
        self.label(W-60,55,f"制冷系统    /    Step 2 修订    /    {num:02d}",23,GREY,"rm")
        self.label(60,115,note,24,GREY)
        self.hline(60,W-60,149,GRID)

    def label(self,x,y,s,size=22,c=INK,anchor="lm",bold=False):
        self.d.text(pt(x,y),str(s),font=font(size,bold),fill=c,anchor=anchor)

    def rect(self,x,y,u,v,c):
        self.d.rectangle([pt(x,y),pt(u,v)],fill=c)

    def line(self,path,c,w=2):
        self.d.line([pt(x,y) for x,y in path],fill=c,width=round(w*S),joint="curve")

    def hline(self,x,u,y,c,w=2):
        self.line([(x,y),(u,y)],c,w)

    def dot(self,x,y,r,c):
        self.d.ellipse([pt(x-r,y-r),pt(x+r,y+r)],fill=c)

    def key(self,x,y,c,s,shape="line"):
        if shape=="rect":
            self.rect(x,y-10,x+34,y+10,c)
        elif shape=="dot":
            self.dot(x+16,y,8,c)
        elif shape=="dash":
            for start in (0,20):
                self.hline(x+start,x+start+13,y,c,5)
        else:
            self.hline(x,x+34,y,c,5)
        self.label(x+46,y,s,22)

    def save(self,out,name,foot):
        self.hline(60,W-60,H-76,GRID)
        self.label(60,H-40,foot,21,GREY)
        self.im.resize((W,H),Image.Resampling.LANCZOS).save(out/name,dpi=(180,180))


class Axis:
    def __init__(self,f,left,right,top,bottom,n,ticks,fmt=".0f",step=3,last=False):
        self.f,self.l,self.r,self.t,self.b=f,left,right,top,bottom
        self.n=n
        self.low,self.high=ticks[0],ticks[-1]
        for val in ticks:
            y=self.y(val)
            f.hline(left,right,y,GRID,1.5)
            f.label(left-14,y,format(val,fmt),19,GREY,"rm")
        for v in range(0,n+1,step):
            x=self.x(v)
            f.line([(x,top),(x,bottom)],GRID,1)
            if last:
                f.label(x,bottom+27,v,19,GREY,"mm")

    def x(self,v):
        return self.l+(self.r-self.l)*v/self.n

    def y(self,v):
        return self.b-(self.b-self.t)*(v-self.low)/(self.high-self.low)

    def step(self,values,c,width=4,dashed=False):
        for i,v in enumerate(values):
            y=self.y(v)
            x,x2=self.x(i),self.x(i+1)
            if dashed:
                while x<x2-0.5:
                    self.f.hline(x,min(x+11,x2),y,c,width)
                    x+=18
            else:
                self.f.hline(x,x2,y,c,width)
            if i and values[i-1]!=v:
                self.f.line([(self.x(i),self.y(values[i-1])),(self.x(i),y)],c,width)

    def modes(self,sequence,y,height=30):
        for i,mode in enumerate(sequence):
            self.f.rect(self.x(i),y,self.x(i+1),y+height,{"DX":DX,"FC":FC}[mode])


def monthly(root,out):
    data={}
    high=0.
    for group in GROUPS:
        for strategy in STRATEGIES:
            key=group+"_"+strategy
            rs=list(records(root,f"{group}/{strategy}/monthly.csv"))
            require([r["month"] for r in rs]==[f"2026-{i:02}" for i in range(1,13)],"Wrong month")
            data[key]=[]
            for r in rs:
                require(r["E_cool_kWh"] and r.get("complete","true").lower()=="true","Incomplete month")
                pair=[float(r["E_"+m+"_kWh"])/1000 for m in ("DX","FC")]
                require(math.isclose(sum(pair),float(r["E_cool_kWh"])/1000,abs_tol=1e-8),"Month integral")
                data[key].append(pair)
                high=max(high,sum(pair))
    top=20*math.ceil(high/20)
    f=Chart(1,"每月制冷用电及冷源构成","2026 年合成情景   ·   各组使用同一套气象与 IT 驱动。每月左柱为固定温度策略，右柱为能力策略。")
    f.label(62,193,"制冷电量 / MWh",23,GREY)
    f.key(430,193,DX,"机械制冷  DX","rect")
    f.key(705,193,FC,"自然冷却  FC","rect")
    f.label(1705,193,"全年合计 / MWh",23,GREY,"rm")
    x0,x1=286,1475
    for j,g in enumerate(GROUPS):
        y=235+240*j
        f.label(62,y+57,g+" 组",28,INK,bold=True)
        f.label(62,y+100,NAMES[g],23,GREY)
        ax=Axis(f,x0,x1,y,y+177,12,[0,top/2,top],step=1)
        for i,s in enumerate(STRATEGIES):
            series=data[g+"_"+s]
            for m,(dx,fc) in enumerate(series):
                x=ax.x(m+.5)+(i-.5)*30
                if dx:
                    f.rect(x-12,ax.y(dx),x+12,ax.y(0),DX)
                if fc:
                    f.rect(x-12,ax.y(dx+fc),x+12,ax.y(dx),FC)
            f.label(1510,y+52+62*i,("固定","能力")[i],21,GREY)
            f.label(1720,y+52+62*i,f"{math.fsum(map(sum,series)):.3f}",25,INK,"rm",True)
        for m in range(12):
            f.label(ax.x(m+.5),y+201,f"{m+1} 月",19,GREY,"mm")
    f.save(out,"monthly.png","月表按北京时间归属。各冷源实际电量独立积分。A 至 B 同时改变参数和切换规则，不能直接作为控制优化收益。")
    return dict(file="monthly.png",source_columns=["E_DX_kWh","E_FC_kWh"],monthly_pair_MWh=data)


def ticks(values,minimum=1):
    lo,hi=min(values),max(values)
    span=max(minimum,(hi-lo)/2)
    mult=10**math.floor(math.log10(span))
    step=next(k*mult for k in (1,2,2.5,5,10) if k*mult>=span-1e-10)
    low,high=math.floor(lo/step)*step,math.ceil(hi/step)*step
    if high-low<1.5*step:
        low-=step/2
        high+=step/2
    return [low,(low+high)/2,high]


def typical(root,out):
    series={}
    for g in ("B","C"):
        for s in STRATEGIES:
            fields="start T_out_C P_cool_kW T0_C T1_C mode_end DX_s FC_s".split()
            series[g+"_"+s]=[{k:r[k] for k in fields} for r in records(root,f"{g}/{s}/hourly.csv")]
    ref=series["B_fixed"]
    for key,table in series.items():
        require(len(table)==8760 and all(a["start"]==b["start"] and a["T_out_C"]==b["T_out_C"]
                and b["mode_end"] in ("FC","DX") and float(b[b["mode_end"]+"_s"])==3600
                for a,b in zip(ref,table)),f"Non-comparable or mixed-mode hours in {key}")
    days=range(0,len(ref),24)
    def disagreement(d,g):
        return sum(series[g+"_fixed"][k]["mode_end"]!=series[g+"_capacity"][k]["mode_end"]
                   for k in range(d,d+24))
    winter=min(days,key=lambda d:math.fsum(float(r["T_out_C"]) for r in ref[d:d+24]))
    transition=max(days,key=lambda d:(disagreement(d,"B")+disagreement(d,"C"),disagreement(d,"B"),-d))
    f=Chart(2,"典型冬日和过渡日的功率、室温与冷源","B、C 组同一时钟下的逐小时结果   ·   冬日取日均气温最低日，过渡日取两组策略分歧小时数合计最多的一天。")
    f.key(65,187,BLUE,"固定温度策略")
    f.key(356,187,RUST,"能力策略","dash")
    f.key(630,187,DX,"DX","rect")
    f.key(790,187,FC,"FC","rect")
    f.key(990,187,INK,"室外温度")
    f.key(1230,187,FC,"室温")
    f.label(1735,187,"横轴为北京时间 / h",21,GREY,"rm")
    snapshots={}
    for j,(d,kind) in enumerate(((winter,"冬日"),(transition,"过渡日"))):
        left,right=160+866*j,873+866*j
        day={k:v[d:d+24] for k,v in series.items()}
        weather=[float(r["T_out_C"]) for r in ref[d:d+24]]
        room=[float(x["T1_C"]) for v in day.values() for x in v]
        require(max(room)-min(room)<1e-6,"Room curves differ; use separate room axes")
        room_line=[float(x["T1_C"]) for x in day["B_fixed"]]
        dt=ref[d]["start"][:10]
        snapshots[("winter","transition")[j]]=dict(date=dt,B_disagreement_h=disagreement(d,"B"),
                                C_disagreement_h=disagreement(d,"C"),inputs=day)
        f.label(left,243,kind+"   "+dt,27,bold=True)
        f.label(right,243,f"室温 {room[0]:.1f} ℃",22,GREY,"rm")
        ax=Axis(f,left,right,282,402,24,[-10,10,30])
        ax.step(weather,INK)
        ax.step(room_line,FC)
        f.label(left-97,332,"℃",22,GREY,"mm")
        for i,g in enumerate(("B","C")):
            panel=[[float(row["P_cool_kW"]) for row in day[g+"_"+s]] for s in STRATEGIES]
            y=463+250*i
            ax=Axis(f,left,right,y,y+125,24,ticks(panel[0]+panel[1]),".1f")
            ax.step(panel[0],BLUE,5)
            ax.step(panel[1],RUST,3,True)
            f.label(left-100,y+48,g+" 组",21,INK,"mm",True)
            f.label(left-100,y+83,"kW",20,GREY,"mm")
            for pos,s in enumerate(STRATEGIES):
                yy=y+146+pos*38
                f.label(left-18,yy+13,("固定","能力")[pos],20,GREY,"rm")
                ax.modes([row["mode_end"] for row in day[g+"_"+s]],yy,25)
        for v in range(0,25,3):
            f.label(ax.x(v),952,v,19,GREY,"mm")
    f.save(out,"typical.png","上图室温按小时末点绘制，四条室温曲线在容差内重合。下图为两组制冷电功率与冷源。左右两列功率轴按当日范围独立标定。")
    return dict(file="typical.png",**snapshots)


def switching(source,events,out,forced):
    keys=("fixed_forced",) if forced else ("fixed_cross_H0","fixed_cross_H2")
    records_by_case={}
    for name in keys:
        trace=[x for x in source if x["case"]==name]
        changes=[x for x in events if x["case"]==name and int(x["switched"])]
        require([float(x["time_s"]) for x in changes]==[float(x["time_s"]) for x in trace if int(x["switched"])],
                "Event and step clocks disagree")
        minutes=[x for x in trace if float(x["time_s"])%60==0]
        require([float(x["time_s"]) for x in minutes]==[t*60 for t in range(60)],"Bad 60 minute scan")
        audit={int(x["i"]):x for x in minutes}
        for x in trace:
            for k in ("T_out_C","Q_req_kW","Q_FC_max_kW","mode"):
                require(audit[int(x["i"])][k]==x[k],"Within-minute variation")
        keep="time_s it_kW T_out_C Q_req_kW Q_FC_max_kW r_K Q_margin_kW mode switched protection reason".split()
        records_by_case[name]=dict(changes=len(changes),protections=sum(int(row["protection"]) for row in changes),
            change_times_s=[float(x["time_s"]) for x in changes],minute_values=[{k:row[k] for k in keep} for row in minutes])
    data=records_by_case[keys[0]]["minute_values"]
    for j in keys[1:]:
        for a,b in zip(data,records_by_case[j]["minute_values"]):
            require(all(a[k]==b[k] for k in ("T_out_C","Q_req_kW","Q_FC_max_kW")),"Drivers differ")
    temp,need,maximum=[[float(r[k]) for r in data] for k in ("T_out_C","Q_req_kW","Q_FC_max_kW")]
    load=float(data[0]["it_kW"])
    caption=f"IT {load:g} kW   ·   室外温度在 {min(temp):.2f} 与 {max(temp):.2f} ℃ 间逐分钟交替   ·   固定温度策略，B 组物理输入"
    if forced:
        f=Chart(4,"越过机械制冷温域下限时，保护要求优先接替",caption)
        note="14.98 ℃ 时 DX 越域，FC 保护接替。15.02 ℃ 时 FC 能力不足，恢复 DX。保护计入切换总数，首启不计入。"
    else:
        f=Chart(3,"同一能力边界下，进入裕度改变再次启动条件",caption)
        note="H 只限定进入，不限定保持。两轨迹共享温度、请求与能力。冷量余量由负转正时，2 K 进入裕度仍未满足。"
    f.key(60,193,INK,"室外温度")
    f.key(320,193,RUST,"请求净冷量")
    f.key(595,193,FC,"FC 可用能力")
    f.key(925,193,DX,"DX","rect")
    f.key(1120,193,FC,"FC","rect")
    f.key(1320,193,INK,"常规切换","dot")
    f.key(1555,193,RED,"保护切换","dot")
    left,right=280,1735
    centre=(min(temp)+max(temp))/2
    a=Axis(f,left,right,252,407,60,[centre-.02,centre,centre+.02],".2f",5)
    a.step(temp,INK)
    f.label(60,325,"气温 / ℃",24)
    if forced:
        f.label(left,441,"15.00 ℃ 为 DX 温域下限",21,RED)
    b=Axis(f,left,right,497,648,60,[math.floor(min(maximum)), round(sum(need)/60), math.ceil(max(maximum))],".0f",5)
    b.step(maximum,FC)
    b.step(need,RUST)
    f.label(60,570,"冷量 / kW",24)
    gap=[x-y for x,y in zip(maximum,need)]
    f.label(left,683,f"FC 相对请求的实际冷量余量     {min(gap):+.3f} 至 {max(gap):+.3f} kW 热",21,GREY)
    for j,k in enumerate(keys):
        dd=records_by_case[k]
        y=785 if forced else 747+97*j
        level=0 if k.endswith("_H0") else 2
        f.label(60,y+14,f"H = {level} K",25,bold=True)
        f.label(60,y+47,f"{dd['changes']} 次切换",20,GREY)
        b.modes([v["mode"] for v in dd["minute_values"]],y,42)
        for v in dd["minute_values"]:
            if int(v["switched"]):
                col=RED if int(v["protection"]) else INK
                f.dot(b.x(float(v["time_s"])/60),y-14,6.5,col)
    if forced:
        event=records_by_case[keys[0]]
        f.label(left,875,f"保护接替 {event['protections']} 次     ·     FC 不足后切回 DX {event['changes']-event['protections']} 次",23,RED)
    f.hline(left,right,914,GRID)
    for i in range(0,61,5):
        f.label(b.x(i),942,i,20,GREY,"mm")
    f.label(60,942,"相对时间 / min",21,GREY)
    name="forced.png" if forced else "boundary.png"
    f.save(out,name,note)
    return dict(file=name,series=records_by_case)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",required=True,type=Path)
    parser.add_argument("--out",required=True,type=Path)
    args=parser.parse_args()
    root,out=args.root,args.out
    out.mkdir(parents=True,exist_ok=False)
    selection={"fixed_forced","fixed_cross_H0","fixed_cross_H2"}
    trace=[x for x in records(root,"switch_trace.csv.gz") if x["case"] in selection]
    events=[x for x in records(root,"switch_events.csv") if x["case"] in selection]
    data=dict(monthly=monthly(root,out),typical=typical(root,out),
              boundary=switching(trace,events,out,False),forced=switching(trace,events,out,True),
              sources_sha256=PROVENANCE,timezone="+08:00",scope="synthetic 2026 and prescribed switching probes")
    with (out/"chart_inputs.json").open("x",encoding="utf8",newline="\n") as f:
        json.dump(data,f,indent=2,ensure_ascii=False,allow_nan=False)
        f.write("\n")
    print({k:data["typical"][k]["date"] for k in ("winter","transition")})


if __name__=="__main__":
    main()
