"""Seren historical occupancy ledger. Only source jobs, hour counts, provenance and training catalogue are read."""
import csv
import hashlib
import json
import math
import os
from datetime import datetime, timedelta
from pathlib import Path
from collections import Counter
from statistics import mean, median
from functools import lru_cache

DAY = timedelta(days=1)
HOUR = timedelta(hours=1)
CAT = Path("Training/step7/revision/parameters/frozen.csv")
DURATION = ["<1 分钟", "1–5 分钟", "5–60 分钟", "1–6 小时", "6–24 小时", "≥24 小时"]
DAYS = "一二三四五六日"


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write(path, rows, header=None):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=header or list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def quant(x, q):
    """Linear interpolation at zero-based (n-1)*q."""
    y = sorted(x)
    t = (len(y)-1)*q
    i = int(t)
    return y[i]+(y[min(i+1, len(y)-1)]-y[i])*(t-i)


def stats(x):
    return dict(mean=mean(x), median=median(x), p90=quant(x,.9), p95=quant(x,.95),
                p99=quant(x,.99), maximum=max(x))


def generate(bundle: Path, out: Path):
    bundle, out = Path(bundle), Path(out)
    d = out/"results/training/history"
    d.mkdir(parents=True, exist_ok=True)
    cfg = json.loads((bundle/"experiment.json").read_text(encoding="utf-8-sig"))["training"]
    src = bundle/"inputs"
    origin = json.loads((src/"seren_source.json").read_text(encoding="utf-8-sig"))
    jobs = read(src/"seren_jobs.csv")
    start, end = map(datetime.fromisoformat,[cfg["source_start"],cfg["source_end_exclusive"]])
    span = (end-start).days
    weeks = span//7
    path = Path(__file__).resolve().parents[3]/CAT
    cat = read(path)
    sizes = sorted({int(x["total_cards"]) for x in cat})
    # Basic identifiers and original values survive all checks and partitions.
    anomalies = []
    keys = ("job_id","original_csv_line","library_index")
    tallies = {k:Counter(j[k] for j in jobs) for k in keys}
    def log(j, name, val, expected):
        anomalies.append({**{k:j.get(k,"") for k in keys}, "field":name, "actual":val, "expected":expected})
    hours = [dict(submitted=0, submitted_gpu_s=0, active_gpu_s=0, active_node_s=0)
             for _ in range(span*24)]
    mat = [[0]*168 for _ in range(weeks)]
    bins = [[] for _ in range(168)]
    ends, dates, submits = [], set(), []
    err = {"runtime_h":0.0,"node_h":0.0}
    for index,j in enumerate(jobs):
        before = len(anomalies)
        for field, v in j.items():
            if not v.strip():
                log(j, field, "", "nonblank")
        for k,c in tallies.items():
            if c[j[k]] != 1:
                log(j, k, c[j[k]], "unique")
        try:
            sub,a,z = [datetime.fromisoformat(j[k]) for k in ("submit_time","start_time","end_time")]
            n,g = int(j["node_num"]), int(j["gpu_num"])
            for field,val,ok in [
                ("clock",j["submit_time"], all(t.utcoffset()==8*HOUR and not t.microsecond for t in (sub,a,z))),
                ("order",j["start_time"],sub<=a<z),("submission_window",j["submit_time"],start<=sub<end),
                ("node_num",n,n>0), ("gpu_num",g,g>0 and g==n*8), ("type",j["type"],j["type"]=="Pretrain"),
                ("library_index",j["library_index"],int(j["library_index"])==index),
                ("original_csv_line",j["original_csv_line"],int(j["original_csv_line"])>0)]:
                if not ok:
                    log(j,field,val,"check rule")
            if len(anomalies)>before:
                continue
            wait,run=int((a-sub).total_seconds()),int((z-a).total_seconds())
            for k,v in dict(queue=wait,duration=run,gpu_time=run*g,
                            source_weekday=sub.weekday(),source_hour=sub.hour).items():
                if int(j[k]) != v:
                    log(j,k,j[k],v)
            for k,v in dict(runtime_h=run/3600,node_h=run/3600*n).items():
                delta=abs(float(j[k])-v)
                err[k]=max(delta,err[k])
                if delta != 0:
                    log(j,k,j[k],v)
            day=(sub-start).days
            slot=sub.weekday()*24+sub.hour
            band=sum(run>=x for x in cfg["duration_bin_edges_s"])-1
            j.update(weekday=sub.weekday(),hour=sub.hour,week=day//7+1,runtime_s=run,wait_s=wait,
                     gpu_s=g*run,node_s=n*run,gpu_h=g*run/3600,source_time_slot=slot,
                     size_exact=int(g in sizes),within_max=int(g<=max(sizes)),
                     duration_band=DURATION[band],submitted_date=str(sub.date()),end_after_window=int(z>end))
            mat[day//7][slot]+=1
            bins[slot].append(j)
            dates.add(sub.date())
            submits.append(sub)
            ends.append(z)
            hour=hours[day*24+sub.hour]
            hour["submitted"]+=1
            hour["submitted_gpu_s"]+=g*run
            # Keep the tail until the last observed end, including post-study hours.
            for i in range((a-start)//HOUR,math.ceil((z-start)/HOUR)):
                if i>=len(hours):
                    hours.extend(dict(submitted=0,submitted_gpu_s=0,active_gpu_s=0,active_node_s=0)
                                 for _ in range(i-len(hours)+1))
                left=start+i*HOUR
                dt=int((min(z,left+HOUR)-max(a,left)).total_seconds())
                hours[i]["active_gpu_s"]+=g*dt
                hours[i]["active_node_s"]+=n*dt
        except (ValueError,TypeError,ArithmeticError,KeyError) as ex:
            log(j,"parse",str(ex),"valid record")
    write(d/"anomalies.csv",anomalies,[*keys,"field","actual","expected"])
    if anomalies:
        raise ValueError(f"Seren row discrepancies: {len(anomalies)}, see anomalies.csv")
    write(d/"jobs.csv",jobs)
    write(d/"week_matrix.csv",[{"week":i+1,**{f"w{k:03}":v for k,v in enumerate(row)}}
                               for i,row in enumerate(mat)])
    ref=read(src/"seren_hour_counts.csv")
    freq={(int(x["weekday"]),int(x["hour"])):int(x["source_job_count"]) for x in ref}
    slots=[]
    for k,rows in enumerate(bins):
        key=divmod(k,24)
        slots.append(dict(weekday=key[0],hour=key[1],jobs=len(rows),weeks=len({r["week"] for r in rows}),
                          users=len({r["user"] for r in rows}),reference_jobs=freq.get(key),
                          match=int(len(rows)==freq.get(key)),gpu_h=sum(r["gpu_s"] for r in rows)/3600))
    write(d/"slots.csv",slots)
    for idx,r in enumerate(hours):
        tm=start+idx*HOUR
        r.update(start=tm.isoformat(),week=idx//168+1,hour_in_week=idx%168,
                 submitted_gpu_h=r["submitted_gpu_s"]/3600,active_gpu_h=r["active_gpu_s"]/3600,
                 in_submission_window=int(tm<end))
    write(d/"hourly.csv",hours)
    days=[]
    for i in range(span):
        seg=hours[24*i:24*(i+1)]
        days.append(dict(date=str((start+i*DAY).date()),week=i//7+1,submitted=sum(r["submitted"] for r in seg),
                         submitted_gpu_h=sum(r["submitted_gpu_s"] for r in seg)/3600,
                         active_gpu_h=sum(r["active_gpu_s"] for r in seg)/3600))
    write(d/"daily.csv",days)
    N=len(jobs)
    G=sum(j["gpu_s"] for j in jobs)
    B=sum(j["node_s"] for j in jobs)
    def summary(rows,**labels):
        g=sum(j["gpu_s"] for j in rows)
        b=sum(j["node_s"] for j in rows)
        return dict(**labels,jobs=len(rows),job_share=len(rows)/N,node_s=b,node_h=b/3600,
                    node_share=b/B,gpu_s=g,gpu_h=g/3600,gpu_share=g/G,
                    excluded_jobs=N-len(rows),excluded_gpu_h=(G-g)/3600)
    gpu=[]
    for g in sorted({int(j["gpu_num"]) for j in jobs}):
        subset=[j for j in jobs if int(j["gpu_num"])==g]
        gpu.append({**summary(subset,gpu_num=g),**{"duration_s_"+k:v for k,v in stats([j["runtime_s"] for j in subset]).items()},
                    "size_exact":int(g in sizes),"within_max":int(g<=max(sizes)),
                    "candidate_by_size_only":"|".join(r["configuration"] for r in cat if int(r["total_cards"])==g)})
    write(d/"by_gpu.csv",gpu)
    users=sorted(set(j["user"] for j in jobs))
    by={}
    for name,field,keys_ in [("duration","duration_band",DURATION),("state","state",sorted(set(j["state"] for j in jobs))),
                             ("week","week",range(1,weeks+1)),("user","user",users)]:
        rows=[summary([j for j in jobs if j[field]==key],**{field:key}) for key in keys_]
        if name=="week":
            for i,r in enumerate(rows):
                r.update(start_date=days[i*7]["date"],end_date=days[i*7+6]["date"],
                         active_gpu_h=sum(x["active_gpu_s"] for x in hours[i*168:(i+1)*168])/3600,
                         jobs_per_day=r["jobs"]/7,submitted_gpu_h_per_day=r["gpu_h"]/7)
        if name=="user":
            rows.sort(key=lambda r:-r["gpu_s"])
            for i,r in enumerate(rows):
                r.update(alias=f"U{i+1:02}")
        by[name]=rows
        write(d/f"by_{name}.csv",rows)
    write(d/"quantiles.csv",[dict(metric=k,**stats([float(j[k]) for j in jobs]))
                             for k in ["runtime_s","wait_s","gpu_num","gpu_h"]])
    write(d/"coverage.csv",[summary([j for j in jobs if int(j["gpu_num"])<=pool],pool_gpus=pool)
                           for pool in cfg["gpu_pool_sizes"]])
    write(d/"power_gap.csv",[summary([j for j in jobs if test(j)],criterion=name) for name,test in [
        ("within_max",lambda j:j["within_max"]),("size_exact",lambda j:j["size_exact"]),
        ("below_max_no_match",lambda j:j["within_max"] and not j["size_exact"]),
        ("above_max",lambda j:not j["within_max"]),
        ("native_evidenced",lambda j:any(j["type"]==r["workload"] and int(j["gpu_num"])==int(r["total_cards"])
                               and int(j["node_num"])==int(r["job_nodes"]) for r in cat))]])
    write(d/"layout.csv",[dict(hosts=h,installed_per_host=n,active_per_host=k,gpu_h=h*k,
                               host_h=h,nonparticipating_gpu_h=h*(n-k),native_topology_only=int(n==k==4))
                          for h,n,k in [(4,4,4),(2,8,8),(4,8,4)]])
    periods=[]
    for tag,pred in [("first11",lambda i:i<77),("last12",lambda i:i>=77),
                     ("weekday",lambda i:i%7<5),("weekend",lambda i:i%7>=5)]:
        ids=[i for i in range(span) if pred(i)]
        days_set={days[i]["date"] for i in ids}
        r=summary([j for j in jobs if j["submitted_date"] in days_set],period=tag)
        periods.append(dict(**r,days=len(ids),jobs_per_day=r["jobs"]/len(ids),gpu_h_per_day=r["gpu_h"]/len(ids)))
    write(d/"periods.csv",periods)
    sens=[summary(jobs,case="all",omitted=""),
          summary([j for j in jobs if j["state"]=="COMPLETED"],case="completed",omitted=""),
          summary([j for j in jobs if j["state"]!="CANCELLED"],case="no_cancelled",omitted="")]
    for k in ("week","user"):
        for row in by[k]:
            sens.append(summary([j for j in jobs if j[k]!=row[k]],case=f"drop_{k}",omitted=row.get("alias",row[k])))
    for r in sens:
        r["gpu_h_per_job"]=r["gpu_h"]/r["jobs"]
    write(d/"sensitivity.csv",sens)
    ranked=sorted(jobs,key=lambda j:(-j["gpu_s"],int(j["library_index"])))
    running=0
    concentration=[]
    for i,j in enumerate(ranked,1):
        running+=j["gpu_s"]
        concentration.append(dict(rank=i,library_index=j["library_index"],jobs_cumulative=i/N,
                                  gpu_s_cumulative=running,gpu_share_cumulative=running/G))
    write(d/"concentration.csv",concentration)
    wb=by["week"]
    md=median(r["gpu_s"] for r in wb)
    q=dict(**summary(jobs),original_rows_declared=origin["original_rows"],selected_rows_declared=origin["selected_rows"],
           declared_filter=origin["this_run_filter"],source_start=start.isoformat(),source_end=end.isoformat(),
           unique_job_ids=len(tallies["job_id"]),unique_users=len(users),gpu_levels=len(gpu),
           earliest_submit=min(submits).isoformat(),latest_submit=max(submits).isoformat(),last_end=max(ends).isoformat(),
           days_with_submissions=len(dates),days_in_window=span,zero_wait=sum(j["wait_s"]==0 for j in jobs),
           zero_slots=sum(r["jobs"]==0 for r in slots),slots_match=sum(r["match"] for r in slots),
           zero_days=span-len(dates),anomalies=len(anomalies),max_abs_column_error=err,
           beyond_end_jobs=sum(j["end_after_window"] for j in jobs),tail_gpu_s=sum(r["active_gpu_s"] for r in hours[span*24:]),
           integrated_gpu_s=sum(r["active_gpu_s"] for r in hours),integrated_node_s=sum(r["active_node_s"] for r in hours),
           typical_week=min(wb,key=lambda r:abs(r["gpu_s"]-md))["week"],peak_week=max(wb,key=lambda r:r["gpu_s"])["week"],
           frozen_source=CAT.as_posix(),frozen_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
           supported_total_gpus=sizes,catalogue_rows=len(cat),gpus_per_host=sorted(set(int(r["installed"]) for r in cat)),
           reference_slots=len(ref),source_jobs_sha256=hashlib.sha256((src/"seren_jobs.csv").read_bytes()).hexdigest())
    (d/"quality.json").write_text(json.dumps(q,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    if (G,B)!=(q["integrated_gpu_s"],q["integrated_node_s"]) or len(ref)!=168 or q["slots_match"]!=168:
        raise ValueError("Seren interval or slot reconciliation failed")
    return q

def render(bundle: Path, out: Path):
    """Render all plots and prose from the derived tables, never from acceptance keys."""
    from PIL import Image, ImageDraw, ImageFont
    out=Path(out)
    d=out/"results/training/history"
    f=out/"figures/history"
    f.mkdir(parents=True,exist_ok=True)
    reports=out/"reports"
    reports.mkdir(parents=True,exist_ok=True)
    def table(name):
        return read(d/(name+".csv"))
    q=json.loads((d/"quality.json").read_text(encoding="utf-8"))
    blue,teal,orange,ink,gray,line="#205394","#008876","#C45929","#133149","#405E75","#dae4ed"
    @lru_cache(None)
    def font(s,bold):
        fn="msyhbd.ttc" if bold else "msyh.ttc"
        p=Path(os.environ.get("WINDIR","C:/Windows"))/"Fonts"/fn
        return ImageFont.truetype(str(p) if p.exists() else os.environ["WORKLOAD_CJK_FONT"],s)
    def label(x,y,t,s=23,c=ink,anchor="lm",bold=False):
        paint.text((x,y),str(t),font=font(s,bold),anchor=anchor,fill=c)
    def title(text,note,height=990):
        nonlocal im,paint
        im=Image.new("RGB",(1740,height),"white")
        paint=ImageDraw.Draw(im)
        label(65,59,text,39,ink,bold=True)
        label(67,117,note,24,gray)
    im=paint=None
    def panel(x,y,w,h,name,series,xticks,top=None):
        label(x,y-37,name,26,ink,bold=True)
        top=top or max(max(arr) for arr,_ in series)
        for j in range(5):
            yy=y+h*j/4
            paint.line((x,yy,x+w,yy),line,2)
            label(x-14,yy,f"{top*(4-j)/4:,.1f}".removesuffix(".0"),19,gray,"rm")
        for pos,txt in xticks:
            label(x+pos*w,y+h+26,txt,19,gray,"mm")
        for arr,color in series:
            paint.line([(x+w*i/(len(arr)-1),y+h*(1-v/top)) for i,v in enumerate(arr)],
                       fill=color,width=4,joint="curve")
    def save(name):
        im.save(f/(name+".png"))
    def col(data,k):
        return [float(x[k]) for x in data]
    days=table("daily")
    hours=table("hourly")
    series=table("by_week")
    typ,peak=series[q["typical_week"]-1],series[q["peak_week"]-1]
    title("23 周每日提交量与在运卡时","Seren 预训练  ·  2023 年 3 月 6 日至 8 月 13 日（北京时）  ·  横轴为日历日，含无提交日")
    ticks=[(i/(len(days)-1),days[i]["date"][5:]) for i in range(0,len(days),14)]
    for j,(key,name,c) in enumerate([("submitted","每日提交作业数（条）",blue),
             ("submitted_gpu_h","按提交日归集的全部卡时（万卡时）",orange),
             ("active_gpu_h","按当天运行区间交集计量（万卡时）",teal)]):
        panel(151,209+j*270,1480,154,name,[([v/(10000 if j else 1) for v in col(days,key)],c)],ticks)
    label(68,963,"运行曲线仅覆盖所列提交样本。提交日归集整项卡时，跨窗运行的尾段另计。",20,gray)
    save("daily")
    slots=table("slots")
    title("同一时段的提交频次与资源需求","23 周累计  ·  按提交时刻分组  ·  横轴为北京时间  ·  两幅图分别按各自最大值着色",1020)
    for j,(key,tit) in enumerate([("jobs","提交作业数（条）"),("gpu_h","整项卡时（万卡时）")]):
        y=231+j*413
        label(70,y-52,tit,26,ink,bold=True)
        vals=[v/(10000 if j else 1) for v in col(slots,key)]
        for k,v in enumerate(vals):
            a,c=divmod(k,24)
            if a==0: label(180+63*c,y-15,c,19,gray,"mm")
            if c==0: label(93,y+22+45*a,"周"+DAYS[a],20,gray,"mm")
            t=math.sqrt(v/max(vals))
            color=tuple(int(b+t*(p-b)) for b,p in zip((241,245,249),(18,90,142) if j==0 else (0,112,93)))
            paint.rectangle((150+63*c,y+45*a,210+63*c,y+42+45*a),fill=color)
            label(180+63*c,y+22+45*a,("0" if not v else (("<0.1" if v<.05 else f"{v:.1f}") if j else int(v))),
                 17,"white" if t>.61 else ink,"mm")
    label(68,988,"格内数字为累计值。颜色深度采用平方根刻度，以便辨识低频时段。",20,gray)
    save("heat")
    title("提交与运行常发生在不同小时","左列为提交卡时居中的一周，右列为提交卡时最高周  ·  横轴为周一至周日  ·  同行使用相同纵轴",1110)
    subsets=[[r for r in hours if r["week"]==wk["week"]] for wk in [typ,peak]]
    for i,wk in enumerate([typ,peak]):
        label(157+i*802,186,f"第 {wk['week']} 周    {wk['start_date']} 至 {wk['end_date']}",26,ink,bold=True)
    for j,(key,name,c) in enumerate([("submitted","提交作业数（条）",blue),
             ("submitted_gpu_h","按提交小时归集（万卡时）",orange),("active_gpu_h","按在运交集计量（卡时）",teal)]):
        arrs=[[v/(10000 if j==1 else 1) for v in col(data,key)] for data in subsets]
        for i,arr in enumerate(arrs):
            panel(160+i*802,288+j*275,675,172,name,[(arr,c)],[(24*k/167,"周"+DAYS[k]) for k in range(7)],
                  top=max(map(max,arrs)))
    label(68,1070,"在运曲线按所有样本与该小时相交的秒数乘卡数后汇总，含前周提交后持续运行的作业。",20,gray)
    save("weeks")
    gpus=table("by_gpu")
    jobs=table("jobs")
    rank=table("concentration")
    title("大作业与长时作业如何影响累计卡时","每点对应一个作业，重叠点可能遮挡。时长用对数坐标。右图按卡时从高到低累加。",1090)
    def logy(t):
        return 530-55*math.log10(max(1,t))
    for i in range(7):
        y=logy(10**i)
        paint.line((168,y,818,y),line,2)
        label(154,y,f"{10**i:,}",19,gray,"rm")
    label(165,175,"GPU 数与运行时长（秒）",26,ink,bold=True)
    for j in jobs:
        x=168+650*int(j["gpu_num"])/1024
        y=logy(float(j["runtime_s"]))
        paint.ellipse((x-3,y-3,x+3,y+3),fill=teal)
    for k in [0,128,256,512,768,1024]:
        label(168+650*k/1024,557,str(k),19,gray,"mm")
    panel(995,205,635,325,"累计卡时占比（%）",[([0]+[100*t for t in col(rank,"gpu_share_cumulative")],blue)],
          [(j/4,f"{25*j}%") for j in range(5)],100)
    label(1307,597,"累计作业占比",20,gray,"mm")
    major=sorted(sorted(gpus,key=lambda x:-int(x["jobs"]))[:10],key=lambda x:int(x["gpu_num"]))
    label(165,652,"作业数最多的十个卡数档，等距排列  ·  运行时长（秒）",26,ink,bold=True)
    for i in range(7):
        y=987-43*i
        paint.line((168,y,1630,y),line,2)
        label(154,y,f"{10**i:,}",19,gray,"rm")
    for i,r in enumerate(major):
        label(168+1462*i/9,1015,r["gpu_num"]+" 卡",19,ink,"mm")
        label(168+1462*i/9,1046,"n="+r["jobs"],18,gray,"mm")
    for i,(key,clr,title_) in enumerate([("median",teal,"中位"),("p90",blue,"P90"),("p99",orange,"P99")]):
        label(1170+158*i,652,"● "+title_,23,clr)
        points=[(168+1462*t/9,987-43*math.log10(v)) for t,v in enumerate(col(major,"duration_s_"+key))]
        paint.line(points,fill=clr,width=4)
        for x,y in points:
            paint.ellipse((x-5,y-5,x+5,y+5),fill=clr)
    save("joint")

    pools=table("coverage")
    gaps=table("power_gap")
    title("空池能装下的作业，贡献了多少卡时？","各池单独核算一次。分母为全部作业和整项卡时。容量筛查不改变抽样库，也不代表已有功率模型能用。",970)
    label(335,188,"●   作业数占比",25,blue)
    label(700,188,"●   卡时占比",25,teal)
    for k in range(5):
        x=350+280*k
        paint.line((x,225,x,893),line,2)
        label(x,922,f"{25*k}%",21,gray,"mm")
    for i,r in enumerate(pools):
        y=263+i*94
        label(310,y,r["pool_gpus"]+" 卡",28,ink,"rm",True)
        for j,(k,c) in enumerate([("job_share",blue),("gpu_share",teal)]):
            x=350+1120*float(r[k])
            mid=y-16+32*j
            if x>350:
                paint.rectangle((350,mid-10,x,mid+10),fill=c)
            label(x+13,mid,f"{float(r[k]):.4%}" if 0<float(r[k])<.01 else f"{float(r[k]):.2%}",21,c)
    save("coverage")

    def fmt(row,key):
        return f"{float(row[key]):,.2f}"
    def pc(row,key="gpu_share"):
        return f"{float(row[key]):.4%}"
    def group_table(data,key):
        lines=["|分组|作业数|条数占比|台时|卡时|卡时占比|",
               "|---|---:|---:|---:|---:|---:|"]
        for r in data:
            lines.append(f"|{r[key]}|{r['jobs']}|{pc(r,'job_share')}|{fmt(r,'node_h')}|{fmt(r,'gpu_h')}|{pc(r)}|")
        return "\n".join(lines)
    def fig(file,alt):
        return f"![{alt}](../figures/history/{file}.png)"
    from statistics import correlation
    def ranks(key):
        counts = Counter(int(j[key]) for j in jobs)
        offset, lookup = 0, {}
        for value, count in sorted(counts.items()):
            lookup[value] = offset + (count+1)/2
            offset += count
        return [lookup[int(j[key])] for j in jobs]
    rho = correlation(ranks("gpu_num"), ranks("runtime_s"))
    gpu_rank=sorted(gpus,key=lambda x:-int(x["gpu_s"]))
    status=table("by_state")
    durations=table("by_duration")
    sensitivities=table("sensitivity")
    users=table("by_user")
    top_two=sum(col(users[:2],"gpu_share"))
    heavy=sum(col(gpu_rank[:2],"gpu_share"))
    td=math.ceil(.05*len(rank))
    zero=[r for r in slots if int(r["jobs"])==0]
    busiest=max(slots,key=lambda r:int(r["jobs"]))
    sparse=sum(1 for x in slots if 0<int(x["weeks"])<=3)
    short_n=sum(col(durations[:3],"job_share"))
    short_g=sum(col(durations[:3],"gpu_share"))
    ptext="\n".join(f"|{label_}|{r['days']}|{r['jobs']}|{fmt(r,'jobs_per_day')}|{fmt(r,'gpu_h_per_day')}|"
                    for label_,r in zip(["前 11 周","后 12 周","周一至周五","周六至周日"],table("periods")))
    qtext="\n".join("|"+name+"|"+"|".join(fmt(r,k) for k in ("mean","median","p90","p95","p99","maximum"))+"|"
                    for r,name in zip(table("quantiles"),["在运秒","排队秒","卡数","单项卡时"]))
    pools_text="\n".join(f"|{r['pool_gpus']}|{r['jobs']}|{pc(r,'job_share')}|{fmt(r,'gpu_h')}|{pc(r)}|{r['excluded_jobs']}|{fmt(r,'excluded_gpu_h')}|"
                      for r in pools)
    for r,name in zip(gaps,["不超过最大卡档","总卡数精确重合","低于上限但没有对应卡档","超过最大卡档","业务和拓扑均已有匹配证据"]):
        r["name"]=name
    text=f"""# 训练占用的历史证据与功率模型覆盖差距

**全量保留，分开标识功率支持。** 经核验的 {q['jobs']:,} 条作业合计 {q['gpu_h']:,.2f} 卡时。卡时最多的是 {gpu_rank[0]['gpu_num']} 卡和 {gpu_rank[1]['gpu_num']} 卡，两档合计占作业数 {sum(col(gpu_rank[:2],'job_share')):.2%}，却贡献 {heavy:.2%} 的卡时。按作业卡时降序取前 {td} 条（约 5%），累计已占 {pc(rank[td-1],'gpu_share_cumulative')}。若把功率模板支持范围当作抽样条件，将系统性低估大规模、长时占用。

## 1　容量覆盖与功率适用性

{fig("coverage","空池容量与卡时覆盖")}

|空池卡数|可放条数|占总条数|可放卡时|占总卡时|超限条数|超限卡时|
|---:|---:|---:|---:|---:|---:|---:|
{pools_text}

分母均为完整样本。64 卡空池能放下 40、48、56、64 卡作业，其中 64 卡一档的数量最多。仅 768 和 1,024 卡两档就会排除约四成卡时。即使单项可放，仍须检查并发、拓扑和同时独占。16 卡小样仅检验接口。若研究更小集群，应另采 1、2、4、8、16、24、32 卡作业，覆盖秒级短试、小时级联调、跨日训练及不同终止状态，并区分预训练、微调、扩散与其他任务。保留提交、开工、结束、主机卡位和真实业务标签。

读取仓库 {q['frozen_source']} 的 {q['catalogue_rows']} 档，单作业总卡数去重为 {', '.join(map(str,q['supported_total_gpus']))}。下表按总卡数和业务证据逐层筛查，仅第一行与第四行互补，第二、三行合计第一行。各行均保留原整项卡时。

{group_table(gaps,"name")}

现有模型针对四卡 H100 双路 EPYC 9554 独占整机的 Stable Diffusion v2 训练及 Llama-2 70B LoRA 微调。Seren 是每机八卡的 Pretrain，精确重合的仅有 64 卡这一个数字。原生有据匹配为零，功率仍未知。即便假设把同一项 16 卡作业连续执行 1 小时，4 台四卡、2 台八卡、4 台八卡各用 4 卡的作业卡时均为 16，主机台时依次为 4、2、4，未参与卡时依次为 0、0、16。只有第一种与原生四卡拓扑一致，仍需业务和设备证据。后续单列并行规模、拓扑和换卡迁移，优先覆盖卡时集中的大档。

## 2　时间边界与采集限制

来源声明原表 {q['original_rows_declared']:,} 行，Pretrain 且 GPU 数为正的初筛 {q['selected_rows_declared']:,} 行。现有表还要求完整的 23 周提交窗口、正运行时长和每机八卡，前两级原件未取得。当前核验范围为北京时间 [2023-03-06 00:00, 2023-08-14 00:00)，首次与末次实际提交为 {q['earliest_submit']}、{q['latest_submit']}。共 {q['days_in_window']} 日，有提交 {q['days_with_submissions']} 日。最后结束为 {q['last_end']}。{q['beyond_end_jobs']} 条跨窗，另含窗后 {q['tail_gpu_s']/3600:,.2f} 卡时。

按提交、启动和结束原时刻分别重建排队与在运秒，逐条核对类型、正整数台数与卡数、八倍关系、星期与小时、原行号、库索引、空值与重复。gpu_time 为卡秒，运行秒乘卡数的总量为 {q['gpu_s']:,}，按在运区间与每小时的交叠秒数重算为 {q['integrated_gpu_s']:,}，另合计 {q['node_h']:,.2f} 台时。整秒、卡秒按整数比较。派生列按原表先除以 3,600 再乘节点数的计算次序复核，绝对容差为零，最大绝对差为 {max(q['max_abs_column_error'].values()):.3g} 小时。异常 {q['anomalies']} 条。排队为零 {q['zero_wait']:,} 条（{q['zero_wait']/q['jobs']:.2%}），重新排程应仅计新队列等待。

{fig("daily","逐日提交条数、提交卡时、在运卡时")}

{fig("heat","各星期与小时的提交次数及卡时")}

周一为 0。按提交时刻重建 23 × 168 矩阵，逐格核对频次 {q['slots_match']}/168 相符。最密集的是周{DAYS[int(busiest['weekday'])]} {busiest['hour']} 时，共 {busiest['jobs']} 条。非零格中 {sparse} 格仅出现于 1 至 3 周。全期 {len(zero)} 个零频次格按原规则不会产生新提交，先前作业仍可在运。无记录仅说明筛选表该格计数为零，无法证明原始采集完整，也无法判定未来必然无需求。

|时段|日历日|提交条数|条/日|提交卡时/日|
|---|---:|---:|---:|---:|
{ptext}

采用全部日历日含零日，工作日按星期近似，不调整节假日。前后段每日卡时差异明显，样本不能独立确定季节趋势。按整项提交卡时中位数和最大值选周，第 {typ['week']} 周（{typ['start_date']} 至 {typ['end_date']}）提交 {fmt(typ,'gpu_h')} 卡时，在运 {fmt(typ,'active_gpu_h')} 卡时。第 {peak['week']} 周（{peak['start_date']} 至 {peak['end_date']}）分别为 {fmt(peak,'gpu_h')} 和 {fmt(peak,'active_gpu_h')}。跨日、跨周作业解释了两种归集的差异。缺少窗口之前提交的在途作业，不能还原完整中心在运曲线。

{fig("weeks","典型周与峰值周逐时对比")}

## 3　时长、终止状态与集中度

|指标|均值|中位|P90|P95|P99|最大值|
|---|---:|---:|---:|---:|---:|---:|
{qtext}

每条作业等权，分位数按升序零基位置 (n−1)q 线性插值。时长分组左闭右开。短于 1 小时的作业占 {short_n:.2%}，卡时仅占 {short_g:.2%}。持续至少一天的作业占 {pc(durations[-1],'job_share')}，却贡献 {pc(durations[-1])}。按每条作业的卡数与在运秒数计算 Spearman 秩相关系数为 {rho:.3f}（并列取平均秩）。相同卡数下仍有数量级不同的时长，且短时取消和超长作业都参与比较。任务量与完成质量未知，不能从分档差异推断扩卡加速。

{group_table(durations,"duration_band")}

{fig("joint","卡数、运行时长分位和卡时集中度")}

{group_table(status,"state")}

仅留正常完成会保留 {pc(sensitivities[1])} 卡时，排除取消后仅余 {pc(sensitivities[2])}。无论终止原因，已经运行的片段都占用资源。样本只用于占用行为抽样，不推断成功产出、取消原因和重试关系。{q['unique_users']} 个匿名用户按卡时降序编号。前两位合计 {top_two:.2%}，仅剔除 U01 即减少 {pc(users[0])}。逐周移除的总卡时降幅在 {min(col(series,'gpu_share')):.2%} 至 {max(col(series,'gpu_share')):.2%} 之间。移除只表示样本依赖，不重标其余记录的权重。后续应检验按整周抽样是否更能保留集中提交。

## 4　全部 {q['gpu_levels']} 个卡数档

{group_table(gpus,"gpu_num")}

## 5　复核入口

[全部结果表](../results/training/history/)均由 src/history.py 生成。quality.json 列来源摘要及时间边界，jobs.csv 以 library_index 回连源行，anomalies.csv 保留差异。week_matrix.csv 的 w000 至 w167 对应周一 0 时至周日 23 时，slots.csv 列频次、用户数和出现周数。每日图取 daily.csv，周图取 hourly.csv 按 week 筛选，热图取 slots.csv。by_week.csv 与 periods.csv 给出选周和分母。by_gpu.csv 列各档样本和时长分位，联合图读取 jobs.csv、by_gpu.csv、concentration.csv。coverage.csv 按 pool_gpus 汇总，power_gap.csv 区分 within_max、size_exact 与 native_evidenced，layout.csv 单列 16 卡例。quantiles.csv、by_duration.csv、by_state.csv、by_user.csv、sensitivity.csv 记录分布和逐项移除。job_share、gpu_share 分别按全样本作业数和卡秒相除。所有源数据保留原样。
"""
    (reports/"history.md").write_text(text,encoding="utf-8",newline="\n")



