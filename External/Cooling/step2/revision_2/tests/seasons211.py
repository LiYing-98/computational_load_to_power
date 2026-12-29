"""Generate v2.1.1 response for the v2.1.0 72 h drivers in a separate process."""
from argparse import ArgumentParser
from collections import Counter
from copy import deepcopy
import csv
import gzip
from datetime import timedelta
from math import sin, pi, fsum
from pathlib import Path
import sys
SRC=Path(__file__).resolve().parents[1]/"src"
sys.path.insert(0,str(SRC))
from years21 import load_year, save, table, aggregate, export_row
import years21, cooling21, settings21
from cooling21 import step, Config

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



if __name__=="__main__":
    ap=ArgumentParser()
    ap.add_argument("--root",type=Path,required=True)
    ap.add_argument("--data",type=Path,required=True)
    args=ap.parse_args()
    for m in (years21,cooling21,settings21):
        if Path(m.__file__).resolve().parent!=SRC:
            raise ImportError(m.__name__)
    if settings21.VERSION!="cooling21/2.1.1":
        raise ImportError(settings21.VERSION)
    spec,data=load_year(args.data)
    print("loaded",settings21.VERSION,*(str(Path(m.__file__).resolve().relative_to(SRC.parent))
                                        for m in (years21,cooling21,settings21)))
    run_season(spec,args.root/"seasons")
