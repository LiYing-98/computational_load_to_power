"""Prescribed stress studies and one-at-a-time engineering sensitivity runs."""
from argparse import ArgumentParser
from collections import Counter
from copy import deepcopy
import csv
import gzip
from datetime import timedelta
from math import sin, pi, fsum
from pathlib import Path
from run import load_year, DATA, save, table, aggregate, export_row
from cooling2 import step, Config

POLICIES = ("fixed","capacity")
SEASONS = ("winter","transition","summer")


def drivers(season):
    edges = sorted(set(range(0,72*3600+1,3600)) | {86400-450,86400+90,172800-45,172800+80}
                   | ({"winter":{7200+3300},"summer":{14*3600+300},"transition":set()}[season]))
    for t,b in zip(edges, edges[1:]):
        h = (t//3600) % 24
        it, sun = 500, 600*max(0,sin(pi*(h-6)/12)) if 6 < h < 18 else 0
        avail, target, cap, control = 800,24,None,"A"
        if season == "winter":
            to = -10 if h < 6 else -4
            if 7200 <= t < 7200+3300:
                it = 15.26
        elif season == "transition":
            to = [18.1,17,16.01,16,15.9,16.1,16.9,17,17.9,18,17.1,16.6][h%12]
            it = 410 if h < 19 else 460
        else:
            to = 37+6*max(0,sin(pi*(h-6)/12))
            if 14*3600 <= t < 14*3600+300:
                avail = 300
        if 86400-450 <= t < 86400+90:
            target,control = 22.5,"C"
        elif 172800-45 <= t < 172800+80:
            cap,control = {"winter":5,"transition":30,"summer":70}[season],"B"
        yield dict(season=season,start_s=t,duration_s=b-t,it_kW=it,T_out_C=to,solar_W_m2=sun,
                   available_kW=avail,set_C=target,cap_kW=cap,control_mode=control)


def run_season(spec,out):
    out.mkdir(parents=True)
    table(out/"drivers.csv",[x for s in SEASONS for x in drivers(s)])
    stats, windows, events = [], [], []
    with gzip.open(out/"trace.csv.gz","xt",encoding="utf8",newline="") as trace:
        writer = None
        for season in SEASONS:
            for policy in POLICIES:
                c, state = Config(spec,policy), None
                subset = []
                off = 0
                first = None
                for d in drivers(season):
                    t = d["start_s"]
                    x = dict(start=(c.t0+timedelta(seconds=t)).isoformat(), site_id=c.site,
                             boundary=spec["it_boundary"],source="stress_"+season,
                             **{k:d[k] for k in ("duration_s","it_kW","T_out_C","solar_W_m2")})
                    act = {k:d[k] for k in ("control_mode","available_kW","set_C","cap_kW")}
                    y = step(state,x,act,x["duration_s"],c)
                    if not y["complete"]:
                        raise ValueError((season,policy,t,y["reason"],y["T1_C"]))
                    state = y["next_state"]
                    if first is None and not y["in_band"]:
                        first = t+y["first_out_s"]
                    row = dict(export_row(x,y),season=season,strategy=policy,start_s=t)
                    subset.append(row)
                    windows.append(row)
                    for a in y["segments"]:
                        detail = dict(a,season=season,strategy=policy,start_s=int(t+a["start_s"]))
                        if writer is None:
                            writer = csv.DictWriter(trace,fieldnames=list(detail))
                            writer.writeheader()
                        writer.writerow(detail)
                        if a["event"] or a["protection"]:
                            events.append(detail)
                        if not a["mode"]:
                            off += a["duration_s"]
                stats.append(dict(season=season,strategy=policy,off_s=off,first_out_s=first,**aggregate(subset)))
    table(out/"summary.csv",stats)
    table(out/"windows.csv",windows)
    table(out/"events.csv",events)


def sensitivity(spec, dataset, out):
    out.mkdir(parents=True)
    stats, gaps = [], []
    for strategy in POLICIES:
        cases = [("base",None),("K",60),("K",90),("a",1.2),("a",1.8)]
        cases += [("h",0),("h",2)] if strategy == "fixed" else [("H",0),("H",3)]
        for factor,value in cases:
            cfg = deepcopy(spec)
            if factor in ("K","a"):
                cfg["fc"][factor+"_scenario"] = value
            elif factor in ("h","H"):
                name = "half_band_K" if factor=="h" else "entry_margin_K"
                cfg["strategies"][strategy][name] = value
            c = Config(cfg,strategy)
            state = None
            track = []
            stop = None
            for driver in dataset:
                y = step(state,driver,{},3600,c)
                if not y["complete"]:
                    assert y["valid_s"] == 0
                    stop = driver["start"]
                    gaps.append(dict(strategy=strategy,factor=factor,value=value,start=stop,**y["failure"]))
                    break
                state = y["next_state"]
                track.append(export_row(driver,y))
            bill = aggregate(track)
            stats.append(dict(strategy=strategy,factor=factor,value=value,K=c.K,a=c.a,h=c.h,H=c.H,
                hours=len(track),complete=stop is None,coverage=len(track)/len(dataset),
                longest_gap_h=len(dataset)-len(track),stop=stop,known_kWh=bill["E_cool_kWh"],
                annual_kWh=bill["E_cool_kWh"] if stop is None else None,FC_h=bill["FC_s"]/3600,
                switches=bill["switches"],protections=bill["protections"],shortfall_kWh=bill["shortfall_kWh"],
                out_band_s=bill["out_band_s"]))
    table(out/"cases.csv",stats)
    save(out/"gaps.json",gaps)


if __name__ == "__main__":
    p = ArgumentParser()
    p.add_argument("study",choices=["seasons","sensitivity"])
    p.add_argument("--data",type=Path,default=DATA)
    p.add_argument("--results",type=Path,default=Path("results"))
    args = p.parse_args()
    spec, data = load_year(args.data)
    if args.study == "seasons":
        run_season(spec,args.results/args.study)
    else:
        sensitivity(spec,data,args.results/args.study)
