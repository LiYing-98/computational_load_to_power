"""Annual reference driver. The same step interface is also available for arbitrary intervals."""
import argparse
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import json
from math import fsum
from pathlib import Path
from datetime import timedelta

from cooling21 import step, totals, ratio, Config
from settings21 import VERSION, require, stamp, num

DATA = Path("runs/01/qa_year")


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def save(path, obj):
    with Path(path).open("x", encoding="utf8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False, allow_nan=False)
        f.write("\n")


def table(path, rows, fields=None):
    with Path(path).open("x", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f, fieldnames=fields or list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def readrows(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def load_year(data):
    cfg = read(data/"annual_case.json")
    c = Config(cfg)
    it, weather = readrows(data/"it_hourly.csv"), readrows(data/"site/weather.csv")
    def by_start(rows):
        lookup={}
        for row in rows:
            t=stamp(row["start"],c.offset)
            offset=(t-c.t0).total_seconds()
            require(0<=offset<8760*3600 and offset%3600==0 and int(row["duration_s"])==3600 and
                    t not in lookup,"off-grid hour, duplicate or overlap")
            lookup[t]=row
        return lookup
    ip,wp=by_start(it),by_start(weather)
    def field(row,k,low):
        return None if row.get(k) in (None,"") else num(float(row[k]),low)
    dataset=[]
    for i in range(8760):
        t=c.t0+timedelta(hours=i)
        p,w=ip.get(t,{}),wp.get(t,{})
        if p:
            require(p["site_id"]==c.site and p["boundary"]==cfg["it_boundary"] and
                    p["evidence"]==cfg["evidence"],"IT metadata")
        if w:
            require(w.get("site_id",c.site)==c.site and w["source"]==cfg["weather_source"],"weather metadata")
        kw=field(p,"it_kW",0)
        if kw is not None:
            require(abs(kw-float(p["it_kWh"]))<=1e-6,"IT energy")
        row=dict(site_id=c.site,boundary=cfg["it_boundary"],it_kW=kw,T_out_C=field(w,"T_out_C",-273.149999),
                 solar_W_m2=field(w,"solar_W_m2",0),source=w.get("source"),start=t.isoformat(),duration_s=3600)
        if "available_kW" in w:
            row["available_kW"]=field(w,"available_kW",0)
        dataset.append(row)
    require(c.t0+timedelta(hours=8760)==stamp(cfg["end_exclusive"],c.offset),"end clock")
    return cfg, dataset


SUMS = ("E_cool_kWh Q_cool_kWh E_DX_kWh E_FC_kWh Q_DX_kWh Q_FC_kWh DX_s FC_s "
        "switches protections shortfall_kWh out_band_s valid_s heat_deficit_kWh "
        "fc_lock_sets fc_lock_clears fc_limited_s fc_limited_entries fc_limited_takeovers "
        "unmet_s ramp_limited_s capped_s signed_heat_kWh").split()


def aggregate(rows):
    a = {k:fsum(x[k] for x in rows) for k in SUMS}
    for mode in ("DX", "FC", "cool"):
        a["COP_"+mode] = ratio(a["Q_"+mode+"_kWh"], a["E_"+mode+"_kWh"])
    a.update(T0_C=rows[0]["T0_C"], T1_C=rows[-1]["T1_C"], T_min_C=min(r["T_min_C"] for r in rows),
             T_max_C=max(r["T_max_C"] for r in rows),
             IT_kWh=fsum(r["it_kW"]*r["duration_s"]/3600 for r in rows))
    return a


def quarter(x, t):
    return dict(x, start=t.isoformat(), duration_s=900)


def export_row(x, resp):
    return {**x, **{k:v for k,v in resp.items() if k not in ("next_state", "failure", "segments", "diagnostics")}}


def trajectory(c, data, checkpoint=None):
    state = None
    for n,x in enumerate(data):
        t = c.t0+timedelta(hours=n)
        if checkpoint and n and t.hour == 0:
            state = checkpoint(t, state)
        for j in range(4):
            driver = quarter(x,t+timedelta(minutes=j*15))
            out = step(state, driver, {}, 900, c)
            state = out["next_state"]
            yield 3600*n+900*j, driver, out
            if not state:
                return


def fingerprint(response):
    return hashlib.sha256(json.dumps(response, sort_keys=True, allow_nan=False).encode()).hexdigest()



def event_summary(events, end):
    changes=[a for a in events if a["switched"]]
    points=[0]+[e["start_s"] for e in changes]+[end]
    times=[v-u for u,v in zip(points,points[1:])]
    return dict(shortest_s=min(times), max_daily_switches=max(Counter(e["time"][:10] for e in changes).values(),default=0),
                ordinary_switches=sum(not a["protection"] for a in changes),
                exits_FC=sum(a["mode"]=="DX" for a in changes), counts=dict(Counter(e["event"] for e in events)),
                reversal_counts={str(t):sum(d<=t for d in times[1:-1]) for t in (300,900,3600)})


def hourly(x, parts):
    """parts are (offset in seconds, step response) pairs. Offset every event exactly once."""
    rows=[]
    for offset,response in parts:
        for a in response["segments"]:
            row=dict(a,start_s=offset+a["start_s"])
            if a["first_out_s"] is not None:
                row["window_first_out_s"]=offset+a["window_first_out_s"]
            rows.append(row)
    fail=next((y["reason"] for _,y in parts if not y["complete"]),None)
    return export_row(x,totals(rows,3600,fail))


def roll(rows):
    valid=[x for x in rows if x["valid_s"]>0]
    complete=all(x["complete"] for x in rows)
    if valid:
        agg=aggregate([dict(x,E_cool_kWh=x["known_cool_kWh"],Q_cool_kWh=x["Q_DX_kWh"]+x["Q_FC_kWh"])
                       for x in valid])
    else:
        agg={**dict.fromkeys(SUMS,0),**dict.fromkeys(["COP_DX","COP_FC","COP_cool","T0_C","T1_C","T_min_C","T_max_C"]), "IT_kWh":0}
    dur=fsum(row["duration_s"] for row in rows)
    agg["fc_cap_lock"] = valid[-1]["fc_cap_lock"] if valid else None
    agg.update(complete=complete,known_cool_kWh=agg["E_cool_kWh"],IT_kWh=fsum(
        row["it_kW"]*row["duration_s"]/3600 for row in rows) if all(row["it_kW"] is not None for row in rows) else None,
        known_Q_kWh=agg["Q_cool_kWh"],coverage=agg["valid_s"]/dur,off_s=agg["valid_s"]-agg["DX_s"]-agg["FC_s"],
        longest_gap_s=dur-agg["valid_s"],stop_s=None if complete else agg["valid_s"],
        first_out_s=next((j*3600+x["first_out_s"] for j,x in enumerate(rows) if x["first_out_s"] is not None),None),
        reason=next((x["reason"] for x in rows if x["reason"]),None),
        peak_hour_kW=max((row["P_cool_kW"] for row in rows if row["complete"]),default=None))
    if not complete:
        agg.update(E_cool_kWh=None,Q_cool_kWh=None,COP_cool=None)
    return agg


def dump_rows(path,rows):
    table(path,rows,list(dict.fromkeys(key for row in rows for key in row)))


def annual(c,data,folder):
    folder.mkdir(parents=True)
    save(folder/"calibration.json",dict(version=VERSION,config_hash=c.uid,policy=c.strategy,H=c.H,h=c.h,
         cap_reentry_fraction=c.cap_reentry_fraction, fraction_source=c.fraction_source,
         reentry_margin_kW=c.reentry_kW, diagnostics=c.diagnostics, actions="empty", max_dt_s=c.max_dt,G=c.G,C=c.C,fc=c.device.audit if c.enabled else None))
    events,quarters,hours,parts,hashes=[],[],[],[],[]
    month=defaultdict(list)
    state=None
    failure=None
    with gzip.open(folder/"segments.csv.gz","xt",encoding="utf8",newline="") as stream:
        writer=None
        for i,driver in enumerate(data):
            t=c.t0+timedelta(hours=i)
            require(driver["start"]==t.isoformat() and driver["duration_s"]==3600,"hour alignment")
            for j in range(4):
                x=quarter(driver,t+timedelta(seconds=j*900))
                s=3600*i+j*900
                if not failure:
                    y=step(state,x,{},900,c)
                    if not y["complete"]:
                        failure=dict(start=x["start"],at_s=s+y["valid_s"],reason=y["reason"],detail=y.get("failure"))
                else:
                    y=dict(totals([],900,"no_restart_state"),next_state=None,segments=[])
                hashes.append(fingerprint(y))
                state=y["next_state"]
                quarters.append(export_row(x,y))
                parts.append((900*j,y))
                for a in y["segments"]:
                    offset=s+a["start_s"]
                    row=dict(a,start_s=int(offset) if offset.is_integer() else offset,strategy=c.strategy)
                    if writer is None:
                        writer=csv.DictWriter(stream,fieldnames=list(row))
                        writer.writeheader()
                    writer.writerow(row)
                    if a["event"] or a["protection"]:
                        events.append(dict(row,time=(c.t0+timedelta(seconds=offset)).isoformat()))
            h=hourly(driver,parts)
            hours.append(h)
            month[h["start"][:7]].append(h)
            parts=[]
    covered = [x["T_out_C"] for x in data if x["T_out_C"] is not None]
    missing = [t for t in covered if not ((c.dx and c.outdoor[0]<=t<=c.outdoor[1]) or
               (c.enabled and c.fc and c.fout[0]<=t<=c.fout[1]))]
    save(folder/"ambient.json",dict(hours=len(data),missing_weather_h=len(data)-len(covered),
         outside_enabled_ranges_h=len(missing),range_C=[min(missing),max(missing)] if missing else None,
         first_failure=failure,notices=c.notices))
    bill=roll(hours)
    changes=[e for e in events if e["switched"] or e["protection"]]
    bill.update(event_summary(events,bill["valid_s"]))
    bill.update(cap_reentry_fraction=c.cap_reentry_fraction,fraction_source=c.fraction_source,
                reentry_margin_kW=c.reentry_kW,actions="empty",strategy=c.strategy,hours=len(hours),quarters=len(quarters),version=VERSION,
                config_hash=c.uid,K=c.K,a=c.a,eta=c.eta,C=c.C,G_env=c.Genv,G_air=c.Gair,formal=False)
    dump_rows(folder/"quarter.csv",quarters)
    dump_rows(folder/"hourly.csv",hours)
    table(folder/"monthly.csv",[dict(month=k,**roll(rows)) for k,rows in month.items()])
    fields=list(events[0]) if events else ["start_s","time","mode","event","switched","protection"]
    table(folder/"events.csv",events,fields)
    table(folder/"switches.csv",changes,fields)
    save(folder/"exceptions.json",dict(gaps=[failure] if failure else [],protections=[e for e in events if e["protection"]],
                                      out_of_band=[q["start"] for q in quarters if q["in_band"] is False]))
    save(folder/"end_state.json",state)
    save(folder/"summary.json",bill)
    (folder/"trace.sha256").write_text("\n".join(hashes)+"\n",encoding="ascii")
    print(c.strategy,bill["complete"],bill["E_cool_kWh"],bill["switches"],bill["protections"])
    return bill

def restart(c, data, folder, outdir, how):
    saved = outdir/how
    saved.mkdir(parents=True)
    hashes = (folder/"trace.sha256").read_text("ascii").splitlines()
    cuts, first, failed = [], None, 0

    def checkpoint(t, state):
        if how == "monthly" and t.day != 1:
            return state
        cuts.append(t.isoformat())
        if how == "monthly":
            path = saved/(t.strftime("%Y-%m")+".json")
            save(path, state)
            return read(path)
        return json.loads(json.dumps(state, allow_nan=False))

    for i, (s, x, res) in enumerate(trajectory(c,data,checkpoint)):
        if hashes[i] != fingerprint(res):
            failed += 1
            if first is None:
                first = x["start"]
    ok = failed == 0 and len(hashes) == i+1 == 35040 and len(cuts) == (364 if how == "daily" else 11)
    save(saved/"comparison.json", dict(ok=ok, route=how, restarts=len(cuts), times=cuts,
         matched=i+1-failed, failed=failed, first_difference=first, max_abs=0 if ok else None,
         full_output_including_substeps_and_state=True))
    require(ok, "restart mismatch "+str(first))



if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--data",type=Path,default=DATA)
    p.add_argument("--config",type=Path)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--strategy",choices=("fixed","capacity"),required=True)
    p.add_argument("--restart",action="store_true")
    args=p.parse_args()
    cfg,data=load_year(args.data)
    if args.config:
        custom=read(args.config)
        for field in ("site_id","timezone","start","end_exclusive","it_boundary","weather_source","evidence"):
            require(cfg[field]==custom[field],"override conflicts with input "+field)
        cfg=custom
    c=Config(cfg,args.strategy)
    path=args.out/args.strategy
    if args.restart:
        for how in ("daily","monthly"):
            restart(c,data,path,args.out/"restarts"/c.strategy,how)
    else:
        annual(c,data,path)
        save(path/"input_config.json",cfg)
