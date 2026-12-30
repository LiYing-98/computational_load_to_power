"""Generate v2.1.2 response for the v2.1.0 72 h drivers in a separate process."""
from argparse import ArgumentParser
from collections import Counter
from copy import deepcopy
import csv
import gzip
from datetime import timedelta
import shutil
from pathlib import Path
import sys
SRC=Path(__file__).resolve().parents[2]/"src"
sys.path.insert(0,str(SRC))
from years21 import load_year, save, table, aggregate, export_row
import years21, cooling21, settings21
from cooling21 import step, Config

POLICIES = ("fixed","capacity")
SEASONS = ("winter","transition","summer")


# Keep archived input bytes, independent of platform-specific trigonometric rounding.
ARCHIVE = SRC.parent.parent/"revision"/"runs"/"03"/"seasons"/"drivers.csv"


def drivers(season):
    with ARCHIVE.open(encoding="utf-8-sig",newline="") as stream:
        for d in csv.DictReader(stream):
            if d["season"]==season:
                for key in ("start_s","duration_s"):
                    d[key]=int(d[key])
                for key in ("it_kW","T_out_C","solar_W_m2","available_kW","set_C","cap_kW"):
                    d[key]=float(d[key]) if d[key]!="" else None
                yield d


def run_season(spec,out):
    out.mkdir(parents=True)
    shutil.copyfile(ARCHIVE,out/"drivers.csv")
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
    if settings21.VERSION!="cooling21/2.1.2":
        raise ImportError(settings21.VERSION)
    spec,data=load_year(args.data)
    print("loaded",settings21.VERSION,*(str(Path(m.__file__).resolve().relative_to(SRC.parent))
                                        for m in (years21,cooling21,settings21)))
    run_season(spec,args.root/"seasons")
