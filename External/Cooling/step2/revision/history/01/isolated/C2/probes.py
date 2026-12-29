"""Execute the supplied local tests without importing the checker."""
from pathlib import Path
import json
from copy import deepcopy
import sys
from cooling2 import step, choose, Config
from settings2 import physical_slope


def run(probes, spec):
    out = {}
    for key in ("steady_DX", "steady_FC", "idle_step"):
        p = probes[key]
        cfg = deepcopy(spec)
        cfg["control"]["q_initial"] = p.get("Q_prev_kW", "balanced")
        cfg["initial_preference"] = p.get("previous_mode", "DX")
        dt = p.get("dt_s", 5)
        data = dict(site_id=spec["site_id"], boundary=spec["it_boundary"], start=spec["start"],
                    duration_s=dt, T_out_C=p["T_out_C"], solar_W_m2=0, it_kW=p["it_kW"], source="probe")
        a = step(None, data, {}, dt, cfg)["segments"][0]
        names = "Q_load_kW Q_req_kW Q_act_kW P_cool_kW T1_C" if key == "idle_step" else \
                "mode Q_load_kW Q_act_kW COP P_cool_kW"
        out[key] = {k:a[k] for k in names.split()}
    out["physical_slope"] = dict(a_per_K=physical_slope(**probes["physical_slope"]))
    for key in ("selector_fixed", "selector_capacity", "load_step", "no_fallback", "single_valid"):
        p = probes[key]
        cfg = deepcopy(spec)
        if "K_kW_per_K" in p:
            cfg["fc"]["K_scenario"] = p["K_kW_per_K"]
        policy = p.get("strategy", key.split("_")[-1])
        for k in cfg["strategies"][policy]:
            cfg["strategies"][policy][k] = p[k]
        c = Config(cfg, policy)
        r, t = p["Q_req_kWth"], p["T_out_C"]
        pairs = [(t, q) for q in r] if isinstance(r, list) else [(v, r) for v in (t if isinstance(t,list) else [t])]
        last, series = "DX", []
        for to, req in pairs:
            a = choose(c, last, 24, to, req, c.shared)
            last = a["selected"]
            series.append(last)
        if key == "no_fallback":
            data.update(T_out_C=to, it_kW=req-(c.Genv+c.Gair)*(to-24)-c.light-c.other)
            response = step(None, data, {}, dt, c)
            out[key] = dict(Q_FC_max_kW=a["Q_FC_max_kW"], complete=response["complete"],
                            P_cool_kW=response["P_cool_kW"])
        elif key == "single_valid":
            out[key] = dict(mode=last, protection=bool(a["protection"]))
        else:
            out[key] = dict(modes=series)
    return out


if __name__ == "__main__":
    def load(path):
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    a = run(load("review/kit/checks/probes.json"), load("data/year_2026_01/annual_case.json"))
    with Path(sys.argv[1]).open("x", encoding="utf8") as f:
        json.dump(a, f, ensure_ascii=False, indent=2, allow_nan=False)
