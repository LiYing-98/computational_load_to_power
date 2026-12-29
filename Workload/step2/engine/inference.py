"""Hourly inference workload. Adapted from Workload/step1/src/inference.py.

Only business demand, service and batch accounting. No power or benchmark inputs.
All pool work is in full-load instance-hours. FIFO preserves original arrivals.
"""
from collections import deque
import csv
from datetime import datetime, timedelta
from decimal import Decimal, localcontext
from fractions import Fraction as F
import json
import math
from pathlib import Path
import re

import numpy as np

HOUR = timedelta(hours=1)
ZERO = F(0)
LEDGER_FIELDS = ["cohort_id", "arrival", "event_time", "event", "age_h",
                 "work_instance_h", "work_exact", "remaining_instance_h", "remaining_exact"]
PENDING_FIELDS = ["cohort_id", "arrival", "remaining_instance_h", "remaining_exact"]


def require(valid, field, reason):
    if not valid:
        raise ValueError(f"{field}: {reason}")


def fraction(value, field, *, serialized=False):
    if isinstance(value, bool) or (not serialized and not isinstance(value, (int, float, Decimal, F))):
        raise ValueError(f"{field}: 需要非负有限数")
    try:
        x = F(str(value))
    except (ValueError, TypeError, OverflowError, ZeroDivisionError):
        raise ValueError(f"{field}: 需要非负有限数") from None
    require(x >= 0, field, "不能为负数")
    return x


def integer(value, field, minimum=1):
    require(type(value) is int and value >= minimum, field, f"需要不小于 {minimum} 的整数")
    return value


def plain(x):
    """Use fixed notation. Exact rational columns remain available for replay."""
    if not x:
        return "0"
    if x.denominator == 1:
        return str(x.numerator)
    with localcontext() as ctx:
        ctx.prec = 38
        text = format(Decimal(x.numerator) / Decimal(x.denominator), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def transmitted(online, batch):
    # Round aggregate and components on a common decimal grid. Boundary ticks
    # stay exact; the batch share is the difference of the two integer totals.
    total = online + batch
    require(0 <= online <= total <= 1, "rho_exec", "执行比例越界")
    for digits in (24, 40, 80, 160, 320):
        scale = 10**digits
        a, t = int(online * scale), int(total * scale)
        if (a or not online) and (t > a or not batch):
            def show(v):
                if v in (0, scale):
                    return str(v // scale)
                return "0." + str(v).zfill(digits).rstrip("0")
            return show(a), show(t-a), show(t)
    raise ValueError("rho_exec: 数据精度超出可传输范围")


def write_csv(path, rows, fields=None):
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields or list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def weeks(rows):
    """Step1 weeks with discovered keys, strict duplicate and source index checks."""
    fields = ("source_week_start_day", "week_hour_index", "source_hour_index",
              "source_day", "source_hour", "conversation_arrivals")
    by_day = {}
    for line, row in enumerate(rows, 2):
        for key in fields:
            value = row.get(key)
            require(bool(re.fullmatch("[0-9]+", str(value))), f"burst[{line}].{key}",
                    "需要非负有限整数")
        day, slot, idx, actual_day, hour, count = (int(row[key]) for key in fields)
        require(0 <= slot < 168 and idx == day*24 + slot == actual_day*24 + hour and hour < 24,
                f"burst[{line}].week_hour_index", "周时段和源时轴不一致")
        values = by_day.setdefault(day, [None]*168)
        require(values[slot] is None, f"burst[{line}].week_hour_index", "重复时段")
        values[slot] = count
    require(bool(by_day), "burst", "没有完整周")
    starts = sorted(by_day)
    for day in starts:
        if None in by_day[day]:
            raise ValueError(f"burst[{day}].week_hour_index: 缺少第 {by_day[day].index(None)} 小时")
    return starts, [by_day[d] for d in starts]


def annual(matrix, rng, cut, length):
    """Step1 annual, now passing the live PCG64 stream between independent groups."""
    picks = rng.integers(0, len(matrix), size=math.ceil((cut+length)/168)).tolist()
    counts = [v for i in picks for v in matrix[i]][cut:cut+length]
    peaks = [max(matrix[i]) for i in picks]
    return picks, counts, peaks


def ratio(c, p, alpha):
    if not p:
        require(not c, "burst", "源周峰值为零但时段非零")
        return ZERO
    return alpha * c / p


def _clock(origin):
    require(isinstance(origin, datetime) and origin.utcoffset() == 8*HOUR
            and not (origin.minute or origin.second or origin.microsecond), "origin", "需要北京时间整点")


def _opening(cohorts, origin):
    require(isinstance(cohorts, list), "initial_batch_cohorts", "须提供数组，空队列填 []")
    fifo = []
    for i, c in enumerate(cohorts):
        at = f"initial_batch_cohorts[{i}]"
        require(isinstance(c, dict) and isinstance(c.get("arrival"), str), at+".arrival", "缺少原始到达时刻")
        try:
            tm = datetime.fromisoformat(c["arrival"])
        except ValueError:
            raise ValueError(at+".arrival: 时间格式必须为 ISO 8601") from None
        require(tm.utcoffset() == 8*HOUR and not (tm.minute or tm.second or tm.microsecond)
                and tm < origin, at+".arrival", "须为起点之前的北京时间整点")
        amount = fraction(c.get("remaining_instance_h"), at+".remaining_instance_h", serialized=True)
        if "remaining_exact" in c:
            precise = fraction(c["remaining_exact"], at+".remaining_exact", serialized=True)
            require(plain(precise) == str(c["remaining_instance_h"]), at+".remaining_exact", "续算余额不一致")
            amount = precise
        require(amount > 0, at+".remaining_instance_h", "期初批次余额须为正")
        cid = c.get("cohort_id", f"initial_{i:06}")
        require(isinstance(cid, str) and bool(cid.strip()), at+".cohort_id", "编号须非空")
        fifo.append([(tm-origin)//HOUR, cid, amount])
    require(len({r[1] for r in fifo}) == len(fifo), "initial_batch_cohorts", "批次编号重复")
    return deque(sorted(fifo, key=lambda r:r[0]))


def batch_series(online, beta, deadline_h, n, reserve_fraction, origin, initial_batch_cohorts=None):
    """Step1 queue extended to absolute time, reservations and warm starts.

    The inputs can be raw ratios or generated hourly records. Exact fractions
    replace the one-year common denominator so state can pass across segments.
    """
    _clock(origin)
    integer(n, "instances")
    integer(deadline_h, "batch_deadline_hours")
    reserve = fraction(reserve_fraction, "reserve_fraction")
    require(reserve <= 1, "reserve_fraction", "应处于 0 到 1")
    add = n * fraction(beta, "beta")
    fifo = _opening([] if initial_batch_cohorts is None else initial_batch_cohorts, origin)
    known_ids = {r[1] for r in fifo}
    balance = sum((r[2] for r in fifo), ZERO)
    rows, ledger = [], []
    def event(old, cid, t, kind, amount, remaining):
        ledger.append(dict(cohort_id=cid, arrival=(origin+old*HOUR).isoformat(),
                           event_time=(origin+t*HOUR).isoformat(), event=kind, age_h=t-old,
                           work_instance_h=plain(amount), work_exact=str(amount),
                           remaining_instance_h=plain(remaining), remaining_exact=str(remaining)))
    for old, cid, amount in fifo:
        event(old, cid, 0, "opening", amount, amount)
    for t, raw in enumerate(online):
        now = origin+t*HOUR
        if isinstance(raw, dict):
            require(raw.get("time_beijing")==now.isoformat(), "online.time_beijing", "分段时钟不连续")
            raw = raw["rho_online_exact"]
        demand = n * fraction(raw, f"online[{t}]", serialized=True)
        done = min(F(n), demand)
        start = balance
        due = ZERO
        while fifo and t - fifo[0][0] >= deadline_h:
            old, cid, amount = fifo.popleft()
            balance -= amount
            due += amount
            event(old, cid, t, "expired", amount, ZERO)
        if add:
            cid = now.strftime("batch_%Y%m%d%H")
            require(cid not in known_ids, "cohort_id", "期初编号与本年批次冲突")
            fifo.append([t, cid, add])
            balance += add
            event(t, cid, t, "arrival", add, add)
        cap = max(ZERO, n*(1-reserve) - done)
        used = weight = ZERO
        max_age = 0
        while fifo and used < cap:
            old, cid, amount = fifo[0]
            take = min(amount, cap-used)
            used += take
            balance -= take
            age = t-old
            weight += take*age
            max_age = max(age, max_age)
            fifo[0][2] -= take
            event(old, cid, t, "served", take, fifo[0][2])
            if not fifo[0][2]:
                fifo.popleft()
        if start+add != due+used+balance or balance<0 or used+done>n:
            raise ArithmeticError(f"batch hour {t}: 业务账不平")
        a,b,c = transmitted(done/n, used/n)
        rows.append(dict(hour_index=t, time_beijing=now.isoformat(), capacity=n,
                         rho_online_demand=plain(demand/n), rho_online_exact=str(demand/n),
                         rho_online_exec=a, rho_batch_exec=b, rho_exec=c,
                         online_arrivals=plain(demand), online_served=plain(done),
                         online_unserved=plain(demand-done), queue_start=plain(start),
                         queue_start_exact=str(start), batch_arrivals=plain(add), batch_capacity=plain(cap), batch_served=plain(used),
                         batch_expired=plain(due), queue_end=plain(balance), wait_work_h=plain(weight),
                         max_wait_h=max_age, batch_served_exact=str(used), batch_expired_exact=str(due),
                         queue_end_exact=str(balance), wait_work_exact=str(weight)))
    pending = []
    for old,cid,amount in fifo:
        event(old, cid, len(rows), "carry", amount, amount)
        pending.append(dict(cohort_id=cid, arrival=(origin+old*HOUR).isoformat(),
                            remaining_instance_h=plain(amount), remaining_exact=str(amount)))
    return rows,pending,ledger


def batch_micro(online, beta, deadline_h, n=1, reserve_fraction=0, initial_queue=0):
    require(initial_queue==0, "initial_queue", "非空请使用带时间的 batch_series")
    rows, _, _ = batch_series(online, beta, deadline_h, n, reserve_fraction,
                              datetime.fromisoformat("2000-01-01T00:00:00+08:00"))
    return {k:[float(r[v]) for r in rows] for k,v in
            [("batch_served","batch_served"), ("batch_expired","batch_expired"),
             ("queue_at_end","queue_end"), ("rho_exec","rho_exec")]}


def validate_group(g, origin):
    require(isinstance(g, dict), "inference.groups", "组必须是对象")
    k = g.get("group_id")
    require(isinstance(k, str) and re.fullmatch(r"[\w-][\w.-]*",k) and not k.endswith(".")
            and k.split(".")[0].upper() not in {"CON","PRN","AUX","NUL",*(f"COM{i}" for i in range(10)),
                                                 *(f"LPT{i}" for i in range(10))}
            and k.lower() not in {"summary.json","source_weeks.csv"}, "group_id", "须为安全且唯一的目录名")
    for key in ("instances", "cards_per_instance", "batch_deadline_hours"):
        integer(g.get(key), key)
    mode = g.get("pool_mode")
    require(mode in ("shared", "online_only", "batch_only"), "pool_mode", "须选 shared、online_only 或 batch_only")
    alpha, beta, reserve = (fraction(g.get(key), key) for key in ("alpha", "beta", "reserve_fraction"))
    require(reserve <= 1, "reserve_fraction", "不得大于 1")
    enabled = g.get("batch_enabled")
    require(type(enabled) is bool, "batch_enabled", "须为布尔量")
    require(enabled or not beta, "beta", "关闭批量新增须令 beta=0")
    opening = _opening(g.get("initial_batch_cohorts"),origin)
    if mode=="online_only":
        require(not enabled and not opening, "pool_mode", "在线专用组须关闭批量且期初无积压")
    if mode=="batch_only":
        require(not alpha, "alpha", "批量专用组须将 alpha 设为 0")
    return alpha,beta,reserve


def _summarize(rows, n, demand, draws, cut):
    size = len(rows)
    online = [min(x,F(1)) for x in demand]
    batch = [F(r["batch_served_exact"]) for r in rows]
    total = [o+b/n for o,b in zip(online,batch)]
    served, arrivals = sum(batch,ZERO), sum((F(r["batch_arrivals"]) for r in rows),ZERO)
    waiting = sum((F(r["wait_work_exact"]) for r in rows),ZERO)
    unsatisfied = n*(sum(demand,ZERO)-sum(online,ZERO))
    expired = sum((F(r["batch_expired_exact"]) for r in rows),ZERO)
    queues = [F(r["queue_end_exact"]) for r in rows]
    peak = max(queues)
    initial = F(rows[0]["queue_start_exact"])
    if initial+arrivals != served+expired+queues[-1]:
        raise ArithmeticError("批量总账不平")
    return dict(hours=size, instances=n, unit="instance_h", capacity_instance_h=n*size,
                cut_h=cut, weeks=len(draws), first_3_week_offsets_days=[r["source_week_start_day"] for r in draws[:3]],
                zero_source_week_draws=sum(r["zero_week"] for r in draws),
                online_mean=float(sum(demand)/size), online_exec_mean=float(sum(online)/size),
                online_peak=float(max(demand)), online_arrivals_instance_h=float(sum(demand)*n),
                online_executed_instance_h=float(sum(online)*n), online_unserved_instance_h=float(unsatisfied),
                online_unserved_hours=sum(x>1 for x in demand),
                zero_demand_hours=demand.count(0), low_demand_hours=sum(0<10*x<1 for x in demand),
                online_full_hours=online.count(1), exec_mean=float(sum(total)/size), full_hours=total.count(1),
                exec_peak=float(max(total)), zero_exec_hours=total.count(0), low_exec_hours=sum(0<10*x<1 for x in total),
                opening_instance_h=float(initial), batch_arrivals_instance_h=float(arrivals),
                batch_executed_instance_h=float(served), expired_instance_h=float(expired),
                expired_share=float(expired/arrivals) if arrivals and not initial else None,
                year_end_pending_instance_h=float(queues[-1]), max_queue_instance_h=float(peak),
                first_queue_peak_index=queues.index(peak) if peak else None,
                backlog_hours=sum(v>0 for v in queues),
                mean_wait_h=float(waiting/served) if served else None,
                max_wait_h=max(r["max_wait_h"] for r in rows) if served else None)


def generate(cfg, source:Path, out:Path, origin:datetime, hours:int):
    """Return per-group hourly rows and scalars. Source is a BurstGPT hourly CSV."""
    _clock(origin)
    integer(hours,"hours")
    spec = cfg["inference"]
    require(spec.get("normalization")=="each_complete_source_week_before_crop",
            "inference.normalization","仅支持完整周峰值归一化后裁剪")
    seed = integer(spec.get("inference_seed"), "inference.inference_seed",0)
    factors = spec.get("month_factors")
    require(isinstance(factors, list) and len(factors)==12, "inference.month_factors","须提供 12 个自然月系数")
    factors = [fraction(x,f"inference.month_factors[{i}]") for i,x in enumerate(factors)]
    groups = spec.get("groups")
    require(isinstance(groups, list),"inference.groups","需要同质组列表")
    parsed, seen = [], set()
    for i,g in enumerate(groups):
        try:
            parsed.append(validate_group(g, origin))
        except ValueError as exc:
            raise ValueError(f"inference.groups[{i}].{exc}") from exc
        name = g["group_id"].casefold()
        require(name not in seen, f"inference.groups[{i}].group_id", "组名重复")
        seen.add(name)
    with Path(source).open(encoding="utf-8-sig",newline="") as f:
        starts,matrix = weeks(csv.DictReader(f))
    root = Path(out)/"inference"
    root.mkdir(parents=True,exist_ok=True)
    for p in [root/"summary.json",root/"source_weeks.csv",*(root/g["group_id"] for g in groups)]:
        if p.exists():
            raise FileExistsError(f"避免覆盖已有推理结果，请使用新目录：{p}")
    write_csv(root/"source_weeks.csv", [dict(source_week_start_day=d, count=sum(m), peak=max(m),
                                            zero_week=int(not max(m)), zero_hours=m.count(0))
                                       for d,m in zip(starts,matrix)])
    rng = np.random.Generator(np.random.PCG64(seed))
    cut = origin.weekday()*24+origin.hour
    items,summary = {},{}
    for g,(alpha,beta,reserve) in zip(groups,parsed):
        k,n = g["group_id"], g["instances"]
        folder = root/k
        folder.mkdir()
        picks,counts,peaks = annual(matrix,rng,cut,hours)
        demand,draws = [],[]
        for j,(i,peak) in enumerate(zip(picks,peaks)):
            a=j*168-cut
            lo,hi=max(0,a),min(hours,a+168)
            draws.append(dict(block=j, source_week_start_day=starts[i], source_index=i,
                              monday=(origin+HOUR*a).isoformat(),begin=lo,end_exclusive=hi,
                              hours=hi-lo,week_peak=peak,zero_week=int(not peak),
                              retained_peak=max(counts[lo:hi])))
        for t,c in enumerate(counts):
            month = (origin+t*HOUR).month
            demand.append(ratio(c,peaks[(cut+t)//168],alpha)*factors[month-1])
        rows,pending,ledger = batch_series(demand,beta,g["batch_deadline_hours"],n,reserve,
                                           origin,g["initial_batch_cohorts"])
        for t,row in enumerate(rows):
            j,w=divmod(cut+t,168)
            d=starts[picks[j]]
            row.update(group_id=k, source_week_start_day=d, block=j, week_hour_index=w,
                       source_hour_index=d*24+w, conversation_arrivals=counts[t],
                       week_peak=peaks[j], zero_week=int(not peaks[j]),
                       month_factor=plain(factors[(origin+t*HOUR).month-1]))
        write_csv(folder/"hourly.csv",rows)
        write_csv(folder/"week_draws.csv",draws)
        write_csv(folder/"batch_ledger.csv",ledger,LEDGER_FIELDS)
        write_csv(folder/"pending.csv",pending,PENDING_FIELDS)
        items[k] = rows
        summary[k] = _summarize(rows,n,demand,draws,cut)
        summary[k].update(pool_mode=g["pool_mode"],batch_enabled=g["batch_enabled"])
    (root/"summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    return items,summary

