"""Sealed full-station replay and second-strategy stress test. Run after annual base."""
from datetime import datetime
import argparse
import csv
import gzip
import hashlib
import io
import json
from math import fsum, isclose
from pathlib import Path
import sys
from time import perf_counter
sys.path.insert(0,str(Path(__file__).resolve().parent))
from plant_run import p, original, check, enc, save, save_table, plus, NEW

SELECTION=NEW/"audit/plant/selection.json"
FIELDS=("it_kW","shared_kW","cooling_kW","loss_kW","aux_kW","center_kW",
        "out_band_s","unmet_s","DX_s","FC_s","T0_C","T1_C","switches")
STRICT={"out_band_s","unmet_s","DX_s","FC_s","switches"}
WATTS=("it_kW","cooling_kW","center_kW","loss_kW")
TOTAL=("DX_s","FC_s","out_band_s","unmet_s","switches","heat_deficit_kWh","shortfall_kWh")


def sha(path):
    with path.open("rb") as h:
        return hashlib.file_digest(h,"sha256").hexdigest()


def qfloor(time):
    return time[:14]+f"{int(time[14:16])//15*15:02d}"+":00+08:00"


def hour(time):
    return time[:13]+":00:00+08:00"


def table(path):
    op=gzip.open if path.suffix==".gz" else open
    with op(path,"rt",encoding="utf-8-sig",newline="") as h:
        yield from csv.DictReader(h)


def select(code,qpath,spath,start,finish,rules):
    quarters={r["start"]:float(r["center_kWh"]) for r in table(qpath)}
    ranking=sorted(quarters,key=lambda t:-quarters[t])
    year=start[:4]
    keys=dict(first=start,last=plus(finish,-900),
         feb_last=plus(year+"-03-01T00:00:00+08:00",-900),
         jul15_noon=year+"-07-15T12:00:00+08:00",
         apr01_noon=year+"-04-01T12:00:00+08:00",highest=ranking[0],
         lowest=min(quarters,key=quarters.get))
    for r in table(spath):
        key=qfloor(r["start"])
        if key!=r["start"] and "first_subquarter_event" not in keys:
            keys["first_subquarter_event"]=key
        if float(r["switches"])>0 and "first_switch" not in keys:
            keys["first_switch"]=key
        if "first_subquarter_event" in keys and "first_switch" in keys:
            break
    required=rules["ordered_quarter_rules"][:]
    if code=="A":
        for i in range(2,6):
            keys[f"highest{i}"]=ranking[i-1]
        required+=rules["extra_A_quarters"]
    check(set(keys)==set(required) and set(keys.values())<=quarters.keys() and len(set(keys.values()))>=6,"selection")
    season=sorted(year+"-"+d for d in rules["seasonal_full_days"])
    return keys,season,{key:quarters[key] for key in keys.values()}


def weather(site,start,end):
    rows=p.weather(site,start,end)
    return {v["start"]:v for v in rows}


def means(path):
    return {k:float(path[k]) for k in FIELDS}


def verify(r,y,errors):
    t=r["start"]
    check(y["start"]==t and y["complete"] and y["thermal_complete"] and y["duration_s"]==int(r["duration_s"])
          and y["center_valid_s"]==int(r["duration_s"]),t+" coverage")
    check(enc(y["next_state"])==enc(json.loads(r["thermal_after"])),t+" thermal state")
    for k,value in means(r).items():
        err=abs(y[k]-value)
        check((y[k]==value if k in STRICT else isclose(y[k],value,rel_tol=1e-9,abs_tol=1e-6)),t+" "+k)
        if k not in errors or err>errors[k]["abs"]:
            errors[k]=dict(abs=err,start=t)


def metric(rows,prefix):
    values={k+"h":fsum(r[prefix+k]*r["duration_s"]/3600 for r in rows) for k in WATTS}
    values.update({k:fsum(r[prefix+k] for r in rows) for k in TOTAL})
    values.update(pue=values["center_kWh"]/values["it_kWh"],T_min_C=min(r[prefix+"T_min_C"] for r in rows),
                  T_final_C=rows[-1][prefix+"T1_C"],T_max_C=max(r[prefix+"T_max_C"] for r in rows))
    q={}
    for r in rows:
        k=qfloor(r["start"])
        q[k]=q.get(k,0)+r[prefix+"center_kW"]*r["duration_s"]/900
    values.update(peak_kW=max(q.values()),peak_start=max(q,key=q.get))
    return values


def comparison(rows,first,second):
    base,changed=metric(rows,first+"_"),metric(rows,second+"_")
    return dict(start=rows[0]["start"],end=rows[-1]["end"],duration_s=sum(r["duration_s"] for r in rows),
         segments=len(rows),base=base,variant=changed,reference=first,alternative=second,
         delta_center_kWh=changed["center_kWh"]-base["center_kWh"],
         delta_cooling_kWh=changed["cooling_kWh"]-base["cooling_kWh"],
         delta_separate_peak_kW=changed["peak_kW"]-base["peak_kW"])


def metrics(info,prefix,y):
    info.update({prefix+"_"+k:y[k] for k in FIELDS})
    info.update({prefix+"_"+k:y["thermal"][k] for k in ("T_min_C","T_max_C","shortfall_kWh","heat_deficit_kWh")})


def compare_year(code,base,out):
    begin=perf_counter()
    spath=base/"segments.csv.gz"
    qpath=base/"quarter.csv"
    if not qpath.is_file():
        qpath=base/"exchange/quarter.csv"
    sources={k:sha(path) for k,path in [("segments",spath),("quarter",qpath),("selection",SELECTION)]}
    sealed=json.loads((base/"seal.json").read_bytes())
    check(sealed[spath.name]==sources["segments"] and sealed[qpath.relative_to(base).as_posix()]==sources["quarter"],"base changed")
    rules=json.loads(SELECTION.read_bytes())
    main=p.site(code)
    check(main["strategy"]=="fixed","base strategy")
    alt=dict(main,strategy=rules["alternative_strategy"])
    origin=main["spec"]["start"]
    finish=str(int(origin[:4])+1)+origin[4:]
    keys,season,quarters=select(code,qpath,spath,origin,finish,rules)
    switch_date=keys["first_switch"][:10]
    out.mkdir(parents=True,exist_ok=False)
    save(out/"selected.json",dict(sources=sources,quarters=quarters,rules=keys,season=season,
                                    first_switch_day=switch_date))
    wm=weather(main,origin,finish)
    leap,leap_end,sub=None,None,{}
    if code=="B":
        leap=origin[:4]+"-"+rules["leap_day"]+"T00:00:00+08:00"
        leap_end=plus(leap,86400)
        sub={v["start"]:v for v in p.weather(main,leap,leap_end,leap="feb28")}
    seasonal,leap_rows={},[]
    chosen={t:[] for t in quarters}
    errors={}
    previous=None
    last=None
    start=origin
    aq=0
    ns=0
    nt=0
    q_fixed=q_alt=None
    with gzip.open(out/"replay.jsonl.gz","xb",compresslevel=2) as replay:
        for r in table(spath):
            check(start==r["start"],start+" continuity")
            d,kw=int(r["duration_s"]),float(r["server_kW"])
            end=plus(start,d)
            floor=qfloor(start)
            check(r["end"]==end and d>0 and end<=plus(floor,900),start+" segment")
            day=start[:10]
            in_leap=leap is not None and leap<=start<leap_end
            if floor in quarters or in_leap or day in season or day==switch_date:
                baseline=json.loads(r["thermal_before"])
                if previous is not None:
                    check(enc(json.loads(previous))==enc(baseline),start+" supplied state")
                else:
                    check(baseline==original.initial(main,origin),"initial state")
                wx=wm[hour(start)]
                direct=original.point(main,start,d,kw,wx,{},baseline)
                verify(r,direct,errors)
                check(direct["events"]==json.loads(r["events"]) and direct["mode_end"]==r["mode_end"],
                      start+" events")
                info=dict(start=start,end=end,duration_s=d,server_kW=kw)
                metrics(info,"base",direct)
                item=dict(start=start,weather=wx,server_kW=kw,duration_s=d,
                      before=baseline,reply=direct,selected=floor in quarters,seasonal=day in season)
                if day in season:
                    if day not in seasonal:
                        print(code,"season",start,round(perf_counter()-begin,2),flush=True)
                        check(start[11:19]=="00:00:00",start+" seasonal start")
                        seasonal[day]=[]
                        # Independent planning trial with the SAME design seed. Never recycle a
                        # UID or graft fields from one strategy onto another strategy's state.
                        q_fixed=original.initial(main,start)
                        q_alt=original.initial(alt,start)
                        check(q_fixed["uid"]!=q_alt["uid"],"distinct strategy identity")
                    fixed=original.point(main,start,d,kw,wx,{},q_fixed)
                    changed=original.point(alt,start,d,kw,wx,{},q_alt)
                    check(fixed["complete"] and changed["complete"] and
                          fixed["it_kW"]==changed["it_kW"]==direct["it_kW"],start+" identical forcing")
                    metrics(info,"fixed",fixed)
                    metrics(info,"capacity",changed)
                    item.update(fixed_before=q_fixed,fixed=fixed,capacity_before=q_alt,capacity=changed)
                    q_fixed=fixed["next_state"]
                    q_alt=changed["next_state"]
                    seasonal[day].append(dict(info))
                if in_leap:
                    if last is None:
                        check(start==leap,"leap origin")
                        last=baseline
                    altered=original.point(main,start,d,kw,sub[hour(start)],{},last)
                    check(altered["complete"] and altered["it_kW"]==direct["it_kW"],start+" leap contrast")
                    item.update(leap_weather=sub[hour(start)],leap_before=last,leap_reply=altered)
                    metrics(info,"leap",altered)
                    leap_rows.append(info)
                    last=altered["next_state"]
                replay.write(enc(item)+b"\n")
                ns+=1
                if item["selected"]:
                    aq+=1
                    chosen[floor].append(direct["center_kW"]*d/3600)
            start=end
            previous=r["thermal_after"]
            nt+=1
    check(start==finish and json.loads(previous)["start"]==finish,"year end")
    check(sources["segments"]==sha(spath) and sources["quarter"]==sha(qpath),"sealed annual source")
    for key,value in quarters.items():
        check(isclose(value,fsum(chosen[key]),abs_tol=1e-6,rel_tol=1e-9),"selected inlet "+key)
    check(len(seasonal)==4 and all(sum(r["duration_s"] for r in rows)==86400 for rows in seasonal.values()),
          "missing season")
    records=[r for rows in seasonal.values() for r in rows]
    save_table(out/"strategy.csv.gz",records)
    result=dict(code=code,status="PASS",sources=sources,formal=False,
        basis="sealed joint server series; no new scheduling or re-fitting",
        seasonal_scope="4 independent planning days, same design seed for each strategy; separate annual state replay",
        selected_quarters=len(quarters),selected_segments=aq,direct_segments=ns,source_segments=nt,
        n_point_annual_fixed=ns,n_point_seasonal_fixed=len(records),n_point_seasonal_capacity=len(records),
        n_point_leap=len(leap_rows),errors=errors,
        days={day:comparison(rows,"fixed","capacity") for day,rows in seasonal.items()},
        historical_state={day:metric(rows,"base_") for day,rows in seasonal.items()},
        elapsed_s=perf_counter()-begin)
    if leap_rows:
        check(last["start"]==leap_end and sum(r["duration_s"] for r in leap_rows)==86400,"leap length")
        save_table(out/"feb29.csv",leap_rows)
        result.update(leap=comparison(leap_rows,"base","leap"),leap_final=last)
    save(out/"summary.json",result)
    print(code,result["status"],result["selected_quarters"],result["direct_segments"],
          "seasonal deltas kWh",[day["delta_center_kWh"] for day in result["days"].values()],
          "Feb29 delta kWh",result.get("leap",{}).get("delta_center_kWh"),result["elapsed_s"],flush=True)


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--results",type=Path,required=True)
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--case",choices=("B","A"))
    args=ap.parse_args()
    for code in ([args.case] if args.case else ["B","A"]):
        compare_year(code,args.results/code/"base",args.out/code)

