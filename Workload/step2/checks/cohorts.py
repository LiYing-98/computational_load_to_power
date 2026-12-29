"""Independent audit of batch event flows and daily checkpoints.

No generator imports. Each cohort owns an interval on a cumulative work axis.
Service and expiration must advance the left frontier of that axis. The
remaining cohort IDs and exact balances are checked at each saved boundary.
"""
from collections import OrderedDict
from datetime import datetime, timedelta
from decimal import Decimal as D, localcontext
from fractions import Fraction as F
from itertools import zip_longest
from pathlib import Path
from .reconcile import Evidence, read, obj

HOUR = timedelta(hours=1)


def need(ok, *msg):
    if not ok:
        raise ValueError(" ".join(map(str, msg)))


def dec(value):
    v = F(value)
    with localcontext() as ctx:
        ctx.prec = 60
        return D(v.numerator)/v.denominator


def display_matches(display, exact):
    # Ordinary columns are written at 38 significant decimal digits.
    with localcontext() as ctx:
        ctx.prec = 38
        return D(str(display)) == D(exact.numerator)/exact.denominator


def compare_pending(actual, outstanding, removed, kind):
    for i,(r,item) in enumerate(zip_longest(actual,outstanding.items())):
        need(r is not None and item is not None,kind,"count mismatch",i)
        cid,(at,left,right) = item
        rest = right-max(left,removed)
        need((r["cohort_id"],r["arrival"],F(r["remaining_exact"]))==(cid,at,rest)
             and display_matches(r["remaining_instance_h"],rest), kind,"pending record",i,cid)


def audit_group(folder,g,origin,summary,check,days):
    gid = g["group_id"]
    prefix = "inference/"+gid+"/"
    events = iter(read(folder/"batch_ledger.csv"))
    flow = OrderedDict()
    total = gone = weighted = served = expired = first = new = F(0)
    maximum = count = 0
    lifetime = g["batch_deadline_hours"]
    arrivals = F(g["beta"])*g["instances"]
    opening = sorted(((r.get("cohort_id",f"initial_{i:06d}"),datetime.fromisoformat(r["arrival"]).isoformat(),
                       F(r.get("remaining_exact",r["remaining_instance_h"])))
                      for i,r in enumerate(g["initial_batch_cohorts"])), key=lambda v:v[1])
    seen = set()
    order = {"opening":0,"expired":1,"arrival":2,"served":3,"carry":4}
    row = next(events,None)
    for t,h in enumerate(read(folder/"hourly.csv")):
        clock = origin+t*HOUR
        when = clock.isoformat()
        need(int(h["hour_index"])==t and h["time_beijing"]==when,gid,"hour index",t)
        old = (total-gone) if t else sum((x[2] for x in opening),F(0))
        hour_served = hour_expired = hour_weight = received = F(0)
        high = opened = 0
        phase = -1
        while row and row["event_time"]==when:
            kind = row["event"]
            cid = row["cohort_id"]
            at = row["arrival"]
            age = int(row["age_h"])
            work = F(row["work_exact"])
            remaining = F(row["remaining_exact"])
            count += 1
            need(work>0 and remaining>=0 and at==(clock-age*HOUR).isoformat() and age>=0,gid,"event clock/work",cid,t)
            need(display_matches(row["work_instance_h"],work) and display_matches(row["remaining_instance_h"],remaining),
                 gid,"event display",cid,t)
            need(kind in order and phase<=order[kind]<4,gid,"event order",kind,t)
            phase=order[kind]
            if kind in ("opening","arrival"):
                need(cid and cid not in seen and remaining==work,gid,"cohort identity",cid,t)
                if kind=="opening":
                    need(t==0 and opened<len(opening) and (cid,at,work)==opening[opened],gid,"opening",cid)
                    opened += 1
                    first += work
                else:
                    need(not received and age==0 and work==arrivals,gid,"arrival",t)
                    received += work
                    new += work
                flow[cid] = (at,total,total+work)
                total += work
                seen.add(cid)
            else:
                need(flow and next(iter(flow))==cid,gid,"FIFO violation",cid,t)
                arrived,left,right = flow[cid]
                need(arrived==at and left<=gone<right and gone+work<=right,gid,"cohort frontier",cid,t)
                gone += work
                need(remaining==right-gone,gid,"residual work",cid,t)
                if kind=="expired":
                    need(age>=lifetime and not remaining,gid,"premature/partial expiry",cid,t)
                    hour_expired += work
                else:
                    need(age<lifetime,gid,"served after deadline",cid,t)
                    hour_served += work
                    hour_weight += work*age
                    high = max(high,age)
                if not remaining:
                    del flow[cid]
            row = next(events,None)
        need(t or opened==len(opening),gid,"opening omitted")
        if flow:
            oldest = datetime.fromisoformat(next(iter(flow.values()))[0])
            need(clock-oldest < lifetime*HOUR,gid,"expired work still present",t)
        actual = tuple(F(h[k]) for k in ("queue_start_exact","batch_served_exact","batch_expired_exact",
                                         "queue_end_exact","wait_work_exact"))
        need(received==arrivals and actual==(old,hour_served,hour_expired,total-gone,hour_weight)
             and int(h["max_wait_h"])==high and display_matches(h["wait_work_h"],hour_weight),
             gid,"flow/hour mismatch",t)
        maximum = max(maximum,high)
        weighted += hour_weight
        served += hour_served
        expired += hour_expired
        if days and (t+1)%24==0:
            day=(t+1)//24
            compare_pending(days[day]["inference"][gid],flow,gone,f"{gid} day {day}")
            check.yes(f"{gid} 第 {day} 日批次及余额逐项相符",True,f"day_{day}.json")
    hours = summary["hours"]
    need(t+1==hours,gid,"hours")
    end = origin+hours*HOUR
    for cid,(at,left,right) in flow.items():
        rest = right-max(gone,left)
        need(row and (row["event"],row["cohort_id"],row["arrival"],row["event_time"])==("carry",cid,at,end.isoformat())
             and datetime.fromisoformat(at)+int(row["age_h"])*HOUR==end
             and F(row["work_exact"])==rest==F(row["remaining_exact"])
             and display_matches(row["work_instance_h"],rest) and display_matches(row["remaining_instance_h"],rest),
             gid,"missing/wrong carry",cid)
        count+=1
        row=next(events,None)
    need(row is None,gid,"unmatched ledger rows")
    compare_pending(read(folder/"pending.csv"),flow,gone,gid)
    ledger = prefix+"batch_ledger.csv"
    check.yes(f"{gid} 逐窗累计前沿、期限及批次去向，共 {count} 条事件",True,ledger)
    check.yes(f"{gid} 年末逐批余额与到达时间，共 {len(flow)} 条",True,prefix+"pending.csv")
    check.num(gid+" 期初＋新增－完成－超期－结转",0,dec(first+new-served-expired-(total-gone)),"实例小时",ledger)
    for key,exact in [("opening_instance_h",first),("batch_arrivals_instance_h",new),
                      ("batch_executed_instance_h",served),("expired_instance_h",expired),
                      ("year_end_pending_instance_h",total-gone)]:
        check.num(gid+" 批次账 "+key,dec(exact),summary[key],"实例小时",ledger,"1e-7")
    if served:
        check.num(gid+" 按完成量加权平均等待",dec(weighted/served),summary["mean_wait_h"],"小时",ledger,"1e-12")
        check.num(gid+" 最长已完成等待",maximum,summary["max_wait_h"],"小时",ledger)
    else:
        check.yes(gid+" 无完成量时等待留空",summary["mean_wait_h"] is None and summary["max_wait_h"] is None,ledger)
    if new and not first:
        check.num(gid+" 超期率",dec(expired/new),summary["expired_share"],"比例",ledger,"1e-12")
    else:
        check.yes(gid+" 无新增或含期初时不混记超期率",summary["expired_share"] is None,ledger)


def daily_checks(root,audit,check,origin,hours):
    import json
    parts=list(read(audit/"by_day.csv"))
    jobs=list(read(root/"training/ledger.csv"))
    days={}
    need(hours==24*len(parts),"分日数量与时域不符")
    for d,r in enumerate(parts,1):
        a,b=86400*(d-1),86400*d
        need(int(r["day"])==d,"分日索引",d)
        file=f"day_{d}.json"
        snap=days[d]=obj(audit/file)
        need(snap["next_start"]==(origin+24*d*HOUR).isoformat(),"分日时钟",d)
        nodes=gpus=0
        running,waiting=[],[]
        for j in jobs:
            if j["status"]!="accepted":
                continue
            submit,start,end = (int(j[k]) for k in ("submit","start","end"))
            delta=max(0,min(b,end)-max(a,start))
            machines=json.loads(j["hosts"])
            nodes+=delta*len(machines)
            gpus+=delta*int(j["gpu_num"])
            if submit<b<end:
                row=(j["job_id"],submit-b,max(0,b-start),end-max(start,b),int(j["gpu_num"]))
                if start<b:
                    running.append(row+(start-b,machines))
                else:
                    waiting.append(row)
        for name,expected in [("running",running),("queued",waiting)]:
            actual=[(j["job_id"],j["submit"],j["elapsed_s"],j["remaining_s"],j["gpu_num"])
                    + ((j["start"],j["hosts"]) if name=="running" else ()) for j in snap["training"][name]]
            check.yes(f"第 {d} 日训练 {name} 编号、时间及占用",expected==actual,file)
            check.num(f"第 {d} 日训练 {name} 数量",len(expected),r["running" if name=="running" else "waiting"],"作业","by_day.csv")
        check.num(f"第 {d} 日执行台秒",nodes,r["node_s"],"台秒","by_day.csv")
        check.num(f"第 {d} 日执行卡秒",gpus,r["gpu_s"],"卡秒","by_day.csv")
        mix=sum((F(x["remaining_exact"]) for x in snap["inference"]["Mixed"]),F(0))
        check.num(f"第 {d} 日 Mixed 余额",dec(mix),r["mixed_end"],"实例小时","by_day.csv","1e-12")
    return days


def verify(root:Path,audit:Path) -> int:
    root,audit=Path(root),Path(audit)
    check=Evidence()
    audit.mkdir(exist_ok=True,parents=True)
    m=obj(root/"run.json")
    origin=datetime.fromisoformat(m["start"])
    cfg=obj(root/"effective.json")
    summary=obj(root/"summary.json")["inference"]
    days=daily_checks(root,audit,check,origin,m["hours"]) if cfg["scenario_id"]=="C_crossday" else {}
    check.yes("组清单与汇总一致",set(summary)=={r["group_id"] for r in cfg["inference"]["groups"]},"summary.json")
    for group in cfg["inference"]["groups"]:
        gid=group["group_id"]
        need(summary[gid]["hours"]==m["hours"],gid,"hours")
        audit_group(root/"inference"/gid,group,origin,summary[gid],check,days)
    return check.finish(audit/"cohorts.csv")
