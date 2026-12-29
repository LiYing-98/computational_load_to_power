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

from cooling2 import step, totals, ratio, Config
from settings2 import VERSION, require, stamp, num

DATA = Path("data/year_2026_01")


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
    require(len(it) == len(weather) == 8760, "expected 8760 h")
    dataset = []
    for i, (p,w) in enumerate(zip(it,weather)):
        t = c.t0+timedelta(hours=i)
        require(p["start"] == w["start"] == t.isoformat() and int(p["duration_s"]) == int(w["duration_s"]) == 3600,
                "gap/overlap or timestamp conflict at hour "+str(i))
        require(p["site_id"] == c.site == w.get("site_id",c.site) and w["source"] == cfg["weather_source"]
                and p["boundary"] == cfg["it_boundary"] and p["evidence"] == cfg["evidence"], "metadata")
        it_kw = num(float(p["it_kW"]), 0)
        require(abs(it_kw-float(p["it_kWh"])) <= 1e-6, "IT energy")
        dataset.append(dict(site_id=c.site, boundary=p["boundary"], it_kW=it_kw, T_out_C=num(float(w["T_out_C"])),
                            solar_W_m2=num(float(w["solar_W_m2"]),0), source=w["source"], start=w["start"], duration_s=3600))
    require(c.t0+timedelta(hours=len(it)) == stamp(cfg["end_exclusive"], c.offset), "end clock")
    return cfg, dataset


SUMS = ("E_cool_kWh Q_cool_kWh E_DX_kWh E_FC_kWh Q_DX_kWh Q_FC_kWh DX_s FC_s "
        "switches protections shortfall_kWh out_band_s valid_s heat_deficit_kWh").split()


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
    return {**x, **{k:v for k,v in resp.items() if k not in ("next_state", "failure", "segments")}}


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


def annual(c, data, folder):
    folder.mkdir(parents=True)
    events, switches, quarters, hours, blocks, hashes = [], [], [], [], [], []
    month = defaultdict(list)
    s = 0
    with gzip.open(folder/"segments.csv.gz", "xt", encoding="utf8", newline="") as stream:
        writer = None
        for s, x, result in trajectory(c, data):
            require(result["complete"], "incomplete prescribed year at "+x["start"])
            hashes.append(fingerprint(result))
            quarters.append(export_row(x, result))
            for a in result["segments"]:
                row = dict(a, start_s=int(s+a["start_s"]), strategy=c.strategy)
                if writer is None:
                    writer = csv.DictWriter(stream, fieldnames=list(row))
                    writer.writeheader()
                writer.writerow(row)
                if a["event"] or a["protection"]:
                    event = dict(start_s=row["start_s"], time=(c.t0+timedelta(seconds=row["start_s"])).isoformat(),
                                 **{k:row[k] for k in ("previous_mode","mode","event","switched","protection",
                                                      "reason","delta_K","entry_C","exit_C","Q_req_kW","Q_FC_max_kW")})
                    events.append(event)
                    if a["switched"] or a["protection"]:
                        switches.append(event)
                blocks.append(a)
            if s % 3600 == 2700:
                hour = export_row(data[s//3600], totals(blocks, 3600))
                hours.append(hour)
                month[hour["start"][:7]].append(hour)
                blocks = []
    end = s+900
    require(len(hours) == 8760 and len(quarters) == 35040 and end == 31536000, "incomplete annual")
    days = Counter(e["time"][:10] for e in events if e["switched"])
    ticks = [0]+[e["start_s"] for e in events if e["switched"]]+[end]
    summary = dict(aggregate(hours), strategy=c.strategy, complete=True, first_out_s=next(
        (i*900+q["first_out_s"] for i,q in enumerate(quarters) if q["first_out_s"] is not None),None),
        stop_s=None, hours=len(hours), quarters=len(quarters), max_daily_switches=max(days.values(),default=0),
        shortest_s=min(v-u for u,v in zip(ticks,ticks[1:])), longest_gap_s=0, coverage=1,
        version=VERSION, config_hash=c.uid, K=c.K, a=c.a, eta=c.eta, C=c.C, G_env=c.Genv, G_air=c.Gair,
        counts=dict(Counter(a["event"] for a in events)), formal=False)
    table(folder/"quarter.csv", quarters)
    table(folder/"hourly.csv", hours)
    table(folder/"monthly.csv", [dict(month=k, **aggregate(rows)) for k,rows in month.items()])
    table(folder/"switches.csv", switches, list(events[0]))
    table(folder/"events.csv", events)
    save(folder/"exceptions.json", dict(protections=[e for e in events if e["protection"]], gaps=[],
         out_of_band=[q["start"] for q in quarters if not q["in_band"]]))
    save(folder/"end_state.json", result["next_state"])
    save(folder/"summary.json", summary)
    (folder/"trace.sha256").write_text("\n".join(hashes)+"\n", encoding="ascii")
    print(json.dumps(summary), flush=True)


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


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--data", type=Path, default=DATA)
    p.add_argument("--results", type=Path, default=Path("results"))
    p.add_argument("--strategy", choices=["fixed","capacity"], required=True)
    p.add_argument("--restarts", type=Path)
    args = p.parse_args()
    spec, data = load_year(args.data)
    model = Config(spec, args.strategy)
    folder = args.results/args.strategy
    if args.restarts:
        for how in ("daily","monthly"):
            restart(model, data, folder, args.restarts/args.strategy, how)
    else:
        annual(model,data,folder)
