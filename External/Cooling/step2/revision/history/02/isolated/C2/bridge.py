"""Small Step2-file adapter for the site clock. No business scheduling or grid roll-up."""
from datetime import timedelta
from pathlib import Path
import argparse
from cooling2 import simulate, Config, initial
from settings2 import stamp, num, micros, require
from run import read, readrows, save, table, export_row


def index(rows, c, begin, end, tag):
    periods = []
    last = begin
    for row in rows:
        a = stamp(row["start"], c.offset)
        b = a+timedelta(microseconds=micros(float(row["duration_s"])))
        require(last <= a < b <= end, "duplicate, overlap, order or clock conflict "+tag)
        require(row.get("site_id", c.site) == c.site, "site conflict")
        periods.append((a,b,row))
        last = b
    return periods


def align(site, weather, it, c, end, actions=(), start=None):
    """Split at physical and clock edges. Input order is significant."""
    require(site["site_id"] == c.site and site.get("timezone", c.offset) == c.offset and
            site["formal"] is False and site.get("conditioned_zones",1) == 1 and
            site.get("it_heat_fraction",c.fraction) == c.fraction, "site semantics")
    begin = c.t0 if start is None else stamp(start,c.offset)
    finish = stamp(end,c.offset)
    require(begin < finish, "empty period")
    groups = [index(rows,c,begin,finish,tag) for rows,tag in ((weather,"weather"),(it,"IT"),(actions,"action"))]
    edges = sorted({begin,finish} | {t for group in groups for a,b,_ in group for t in (a,b)})
    offsets = [0]*3
    for first,last in zip(edges,edges[1:]):
        matches = []
        for j,seq in enumerate(groups):
            k = offsets[j]
            while k < len(seq) and seq[k][1] <= first:
                k += 1
            offsets[j] = k
            matches.append(seq[k][2] if k < len(seq) and seq[k][0] <= first else {})
        w, p, act = matches
        def field(row, key):
            val = row.get(key)
            if val is None or val == "":
                return None
            require(type(val) is not bool, "boolean in numeric field")
            return num(float(val))
        if w:
            require(w.get("source","").strip() and
                    (not site.get("weather_source") or site["weather_source"] == w["source"]), "weather source")
        kw = field(p,"it_kW")
        if p:
            require(p.get("site_id") == c.site and p["boundary"] == "site_IT_AC_input"
                    and p.get("evidence","").strip(), "IT scope")
            if kw is not None:
                num(kw,0)
                if field(p,"it_kWh") is not None:
                    require(abs(kw*float(p["duration_s"])/3600-field(p,"it_kWh")) <= 1e-6, "IT integral")
        inputs = dict(start=first.isoformat(), duration_s=(last-first).total_seconds(),
                      site_id=c.site, it_kW=kw, boundary="site_IT_AC_input",
                      T_out_C=field(w,"T_out_C"), solar_W_m2=field(w,"solar_W_m2"), source=w.get("source"))
        action = {k:field(act,k) for k in ("set_C","available_kW","cap_kW") if act.get(k) not in ("",None)}
        action["control_mode"] = act.get("control_mode","A")
        yield inputs,action


def batch(site, weather, it, c, end, actions=(), state=None):
    records = list(align(site,weather,it,c,end,actions,state["start"] if state else None))
    for (x,a), y in zip(records,simulate(records,c,state)):
        row = export_row(x,y)
        row["control_mode"] = a["control_mode"]
        row["it_kWh"] = x["it_kW"]*x["duration_s"]/3600 if x["it_kW"] is not None else None
        yield row, y["next_state"]


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--strategy", choices=["fixed","capacity"], required=True)
    p.add_argument("--state", type=Path)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    d = args.data
    spec = read(d/"annual_case.json")
    c = Config(spec,args.strategy)
    site = read(d/"site/site.json")
    require(site.get("thermal_id") == spec["case_id"], "select Step2 explicitly")
    rows = []
    for row, state in batch(site,readrows(d/"site/weather.csv"),readrows(d/"it_hourly.csv"),
                            c,spec["end_exclusive"],readrows(d/"actions.csv") if (d/"actions.csv").exists() else (),
                            read(args.state) if args.state else None):
        rows.append(row)
    args.out.mkdir(parents=True)
    table(args.out/"windows.csv", rows)
    save(args.out/"next_state.json",state)
