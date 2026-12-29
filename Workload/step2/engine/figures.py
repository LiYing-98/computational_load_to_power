"""Step2 A/B 72-hour displays. Read only the generated joint business ledgers."""
import csv
from datetime import datetime, timedelta
from functools import lru_cache
import math
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


CASES = ("A_baseline_2025", "B_leap_2040")
INK, MUTED, GRID, BLUE, GREEN, ORANGE = "#112F47", "#4A6376", "#D9E4ED", "#2360AD", "#007D6B", "#C05227"
HOUR = timedelta(hours=1)
S = 2


@lru_cache(None)
def _font(size,bold):
    fn = "msyhbd.ttc" if bold else "msyh.ttc"
    file = Path(os.environ.get("WINDIR", "C:/Windows"))/"Fonts"/fn
    return ImageFont.truetype(str(file) if file.is_file() else os.environ["WORKLOAD_CJK_FONT"],size*S)


def _slice(raw,scenario,training):
    # Include a whole preceding and following day unless clipped by the year.
    field = "train_queue_end_jobs" if training else "G01_queue_end"
    if not max(float(r[field]) for r in raw):
        field = "train_active_node_s" if training else "G01_rho_exec"
    peak = max(range(len(raw)),key=lambda i:float(raw[i][field]))
    left = min(max(peak//24*24-24,0),len(raw)-72)
    selected = []
    for t,r in enumerate(raw[left:left+72]):
        ts = datetime.fromisoformat(r["time"])
        entry = dict(scenario_id=scenario,selection=field,anchor_hour_index=peak,
                     hour_of_display=t,hour_index=r["hour_index"],time=ts.isoformat(),
                     anchor=int(t+left==peak))
        if training:
            for key in ("train_submitted_jobs","train_active_jobs","train_queue_end_jobs",
                        "train_active_node_s","train_active_gpu_s"):
                entry[key] = int(r[key])
            entry["mean_active_hosts"] = entry["train_active_node_s"]/3600
        else:
            for key in ("rho_online_demand","rho_online_exec","rho_batch_exec","rho_exec",
                        "queue_end","batch_served","batch_expired","online_unserved"):
                entry[key] = r["G01_"+key]
        selected.append(entry)
    return selected


def _nice(peak):
    if peak<=0:
        return 1
    base = 10**math.floor(math.log10(peak))
    return next(k*base for k in (1,1.2,1.6,2,2.4,3,4,5,6,8,10) if k*base>=peak)


def _fmt(v):
    return f"{v:,.2f}".rstrip("0").rstrip(".")


def _chart(groups, folder, training):
    tag="training" if training else "inference"
    data=[r for group in groups for r in group]
    with (folder/(tag+".csv")).open("w",encoding="utf-8",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(data[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(data)
    height = 1500 if training else 1230
    image=Image.new("RGB",(1960*S,height*S),"white")
    draw=ImageDraw.Draw(image)

    def label(x,y,txt,size=24,color=INK,bold=False,anchor="lm"):
        draw.text((round(x*S),round(y*S)),str(txt),fill=color,font=_font(size,bold),anchor=anchor)
    def line(points,color,width=1):
        draw.line([(round(x*S),round(y*S)) for x,y in points],fill=color,width=round(S*width),joint="curve")
    def rect(x1,y1,x2,y2,color):
        draw.rectangle(tuple(round(i*S) for i in (x1,y1,x2,y2)),fill=color)
    def label_key(x,y,txt,c):
        line([(x,y),(x+47,y)],c,5)
        label(x+62,y,txt,23,c,True)
    title = "训练提交、在运与队列" if training else "在线与批量推理的联合执行"
    label(70,65,title,44,INK,True)
    label(1890,65,"年度情景 A / B     ·     72 小时",25,MUTED,True,"rm")
    line([(70,116),(1890,116)],GRID,2)
    if training:
        label(70,158,"按年内首次出现的最大小时末排队数选日。全年无排队时，取小时平均占用主机数最高的首日。",25)
        plots = [("新提交（项 / 小时）","train_submitted_jobs",BLUE,"bar"),
                 ("小时内曾运行的作业（项）","train_active_jobs",GREEN,"line"),
                 ("平均占用主机数（台）","mean_active_hosts",GREEN,"line"),
                 ("小时末仍在排队的作业（项）","train_queue_end_jobs",ORANGE,"bar")]
        top,stride,h=380,250,164
    else:
        label(70,158,"按年内首次出现的最大小时末积压选日。全年无积压时，取综合执行比例最高的首日。",25)
        label_key(1265,158,"在线执行",BLUE)
        label_key(1480,158,"综合执行",GREEN)
        label_key(1698,158,"批量积压",ORANGE)
        plots = [("执行比例（%）","rho_exec",GREEN,"overlay"),
                 ("批量完成量（实例小时）","batch_served",GREEN,"bar"),
                 ("小时末批量积压（实例小时）","queue_end",ORANGE,"bar")]
        top,stride,h=380,245,153
    for i,group in enumerate(groups):
        left=162+942*i
        width=765
        start=datetime.fromisoformat(group[0]["time"])
        end=start+72*HOUR
        year=start.year
        anchor=next(r for r in group if r["anchor"])
        point=anchor["hour_of_display"]
        peak_time=start+HOUR*point
        label(left-55,226,f"{'AB'[i]}   {year} 年",30,INK,True)
        label(left+width,226,f"{start:%m 月 %d 日 %H 时} 至 {end:%m 月 %d 日 %H 时}",24,MUTED,False,"rm")
        key=anchor["selection"]
        units={"train_queue_end_jobs":"排队", "train_active_node_s":"平均占用主机",
               "G01_queue_end":"批量积压", "G01_rho_exec":"综合执行"}
        details={"train_queue_end_jobs":("train_queue_end_jobs"," 项",1),
                 "train_active_node_s":("mean_active_hosts"," 台",1),
                 "G01_queue_end":("queue_end"," 实例小时",1),
                 "G01_rho_exec":("rho_exec","%",100)}
        field,unit,scale=details[key]
        label(left-55,277,f"峰值窗  {peak_time:%m-%d %H}:00 起     {units[key]} {_fmt(float(anchor[field])*scale)}{unit}",24,ORANGE,True)
        for j,(name,field,clr,style) in enumerate(plots):
            y=top+stride*j
            label(left,y-36,name,23,INK,True)
            values=[float(r[field])*(100 if style=="overlay" else 1) for r in group]
            ymax=100 if style=="overlay" else _nice(max(values))
            rect(left+width/3,y,left+2*width/3,y+h,"#F4F8FB")
            rect(left+width*point/72,y,left+width*(point+1)/72,y+h,"#FCE3CF")
            grid_ticks=4 if not training or ymax>=4 else 2
            for tick in range(grid_ticks+1):
                level=tick*ymax/grid_ticks
                yy=y+h-h*tick/grid_ticks
                line([(left,yy),(left+width,yy)],GRID)
                label(left-15,yy,_fmt(level),18,MUTED,False,"rm")
            for tick in (0,24,48,72):
                xx=left+width*tick/72
                line([(xx,y),(xx,y+h)],GRID)
            def project(t,v):
                return left+width*(t+.5)/72,y+h*(1-v/ymax)
            def trace(vals,c):
                # Hourly execution ratios are held constant within a window.
                segments=[]
                for t,v in enumerate(vals):
                    x0,y0=project(t,v)
                    segments.extend([(x0-width/144,y0),(x0+width/144,y0)])
                line(segments,c,3)
            if style=="bar":
                for t,v in enumerate(values):
                    if v:
                        x0,y0=project(t,v)
                        rect(x0-3.6,y0,x0+3.6,y+h,clr)
            else:
                trace(values,clr)
                if style=="overlay":
                    trace([float(r["rho_online_exec"])*100 for r in group],BLUE)
            if not max(values):
                label(left+width/2,y+h/2,"本时段为零",23,MUTED,True,"mm")
            for tick in range(0,73,12):
                ts=start+HOUR*tick
                label(left+width*tick/72,y+h+26,ts.strftime("%m-%d") if not ts.hour else "12 时",
                      18,MUTED,False,"mm")
    line([(70,height-104),(1890,height-104)],GRID,2)
    note1="北京时间，横轴日期为当日 0 时。浅橙标出选中小时，窗口含当日与相邻两日，年界时整体移入年内。各列按本组数据定标。"
    note2=("在运数按实际运行与该小时有交集的作业计，平均占用主机数按主机秒除以 3,600。提交和排队分别按新增与期末计。"
           if training else "G01 组以驻留实例数为分母。综合执行减在线执行即为批量实际执行比例。队列另按等效满负荷实例小时计。")
    label(70,height-71,note1,21,MUTED)
    label(70,height-34,note2,21,MUTED)
    image.resize((1960,height),Image.Resampling.LANCZOS).save(folder/(tag+".png"))


def render(step2_root:Path):
    """Generate figures and matching 144-row source tables from formal A/B ledgers."""
    root=Path(step2_root)
    folder=root/"figures"
    folder.mkdir(parents=True,exist_ok=True)
    training,inference=[],[]
    for key in CASES:
        with (root/"results"/key/"hourly.csv").open(encoding="utf-8-sig",newline="") as fp:
            raw=list(csv.DictReader(fp))
        if len(raw)<72 or any(int(r["hour_index"])!=i for i,r in enumerate(raw)):
            raise ValueError(f"{key}: 逐时索引有缺口或截断")
        training.append(_slice(raw,key,True))
        inference.append(_slice(raw,key,False))
    _chart(training,folder,True)
    _chart(inference,folder,False)

