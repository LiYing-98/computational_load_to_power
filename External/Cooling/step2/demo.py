"""Independent process example. Restore a JSON checkpoint inside a 5 s control period."""
from argparse import ArgumentParser
from datetime import timedelta
from pathlib import Path
from cooling2 import Config, step
from run import read, readrows, save, table, DATA

def example(out):
    out.mkdir(parents=True)
    cfg = read(DATA/"annual_case.json")
    c = Config(cfg, "capacity")
    t = c.t0
    spec = dict(site_id=c.site, boundary=cfg["it_boundary"], T_out_C=16, it_kW=520,
                solar_W_m2=15, source="illustration")
    a = dict(control_mode="B",cap_kW=40)
    one = step(None,dict(spec,start=t.isoformat(),duration_s=15),a,15,c)
    left = step(None,dict(spec,start=t.isoformat(),duration_s=7),a,7,c)
    save(out/"cut_7s.json",left["next_state"])
    right = step(read(out/"cut_7s.json"),dict(spec,start=(t+timedelta(seconds=7)).isoformat(),
                 duration_s=8),a,8,Config(cfg,"capacity"))
    diff = {k:right["next_state"][k]-one["next_state"][k] for k in ("T_C","Q_prev_kW")}
    diff["E_cool_kWh"] = left["E_cool_kWh"]+right["E_cool_kWh"]-one["E_cool_kWh"]
    assert max(map(abs,diff.values())) <= 1e-6
    save(out/"report.json", dict(one=one,left=left,right=right,max_difference_fields=diff))
    # Small file interface, with one real action change 2 s after a native tick.
    d = out/"batch"
    (d/"site").mkdir(parents=True)
    save(d/"site/site.json",dict(site_id=c.site, timezone=c.offset, thermal_id=cfg["case_id"],
        it_heat_fraction=1, conditioned_zones=1, formal=False, weather_source=cfg["weather_source"]))
    end = t+timedelta(hours=2)
    save(d/"annual_case.json",{k:v for k,v in dict(cfg,end_exclusive=end.isoformat()).items()
                              if k != "annual_it_kWh"})
    for f in ("site/weather.csv","it_hourly.csv"):
        table(d/f,readrows(DATA/f)[:2])
    table(d/"actions.csv",[dict(start=(t+timedelta(seconds=3597)).isoformat(),duration_s=10,
                                 control_mode="B",cap_kW=3)])

if __name__ == "__main__":
    p = ArgumentParser()
    p.add_argument("--out", type=Path, required=True)
    example(p.parse_args().out)
