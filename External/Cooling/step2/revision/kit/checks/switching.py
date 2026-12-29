"""Read-only input builder and trace checker. See switching.md. No third-party packages."""
import argparse
import json
import math
import sys
from collections import Counter
from datetime import timedelta
from pathlib import Path

FC = dict(epsilon_net=0.70, rho_kg_m3=1.2, cp_J_kgK=1005, Vmax_m3_s=90,
          dp_eq_Pa=480, eta_eq=0.60, limit_kWth=800)
K = 0.70 * 1.2 * 1005 * 90 / 1000
HEAT = 1.185  # kW/K, building and background ventilation only
SWEEP = [19.] + [v for t in (18,17,16) for _ in range(30) for v in (t+.02,t-.02)] + [19.]
MP = {"D":"DX", "F":"FC"}


def ensure(ok, msg):
    if not ok:
        raise ValueError(msg)


def cases():
    """Simple prescribed mode strings, independent of model source. No controller here."""
    tests, expected = {}, {}
    def add(name, temps, load, modes, strategy="fixed", center=17, h=1, safety=()):
        if isinstance(load, (int, float)):
            load = [load] * len(temps)
        ensure(len(temps)==len(load)==len(modes), name)
        tests[name] = dict(strategy=strategy, center_C=center, half_band_K=h, entry_margin_K=2,
                           T_out_C=temps, it_kW=load)
        expected[name] = (modes, set(safety))

    # D = mechanical, F = dry indirect. First switch only after initialisation.
    for i, t in enumerate((18,17,16)):
        add("single_"+str(t), SWEEP, 250, "D"*(1+60*i)+"DF"*30+"F"*(120-60*i)+"D",
            center=t, h=0)
    add("two_thresholds", SWEEP, 250, "D"*122+"F"*59+"D")
    add("fixed_memory", [19,17,16,17,18,17,16,17], 250, "DDFFDDFF")
    # IT giving exact steady capacity equality at a requested T, evaluated from physics.
    def boundary(t):
        return round((K+HEAT)*(24-t)-4, 8)
    q = boundary(15.8)
    for strategy in ("fixed","capacity"):
        def probe(name, temps, it, modes, safety=()):
            add(strategy+"_"+name, temps, it, modes, strategy, safety=safety)
        probe("raw620", [15.78,15.82]*30, 620, "D"*60)
        probe("temp_edge", [15.78,15.82]*30, q, "D"*60)
        probe("temp_zero", [15.8]*60, q+0.5, "D"*60)
        # Same endpoint in the band with two different histories. Load jumps under 150 kW.
        offsets = [-170,-80]+[-.5,.5]*30+[-80,-170,-80]
        probe("load_edge", [15.8]*len(offsets), [round(q+x,8) for x in offsets],
              "FFF"+"D"*60+"FF")
        # Start with DX feasible to remove any ambiguity about the first activation.
        probe("raw681", [15.02,14.98]*30, 681.65, "D"+"F"*59, [1])
        probe("forced", [15.02,14.98]*30, boundary(15), "DF"*30, range(1,60,2))
    return tests, expected


def generate():
    return dict(fc_physical=FC, start="2026-01-01T00:00:00+08:00", duration_s=60,
                control_s=5, initial_mode="DX", started=False, T0_C=24, target_C=24,
                solar_W_m2=0, cases=cases()[0])


def baseline(root):
    """Replay old version only. Deliberately keeps the archived plant and selectors."""
    sys.path.insert(0,str(root.resolve()))
    from cooling2 import Config, step, VERSION
    ensure(VERSION=="cooling2/2.0.0", "requires original v2.0.0")
    cfg=json.loads((root/"data/year_2026_01/annual_case.json").read_text(encoding="utf-8-sig"))
    result={}
    def replay(name, temps, it, strategy, count, center=17, h=1):
        cfg["strategies"]["fixed"].update(center_C=center, half_band_K=h)
        c=Config(cfg, strategy)
        state=None
        sw=prot=0
        for i, t in enumerate(temps):
            x=dict(site_id=c.site, boundary=cfg["it_boundary"], start=(c.t0+timedelta(minutes=i)).isoformat(),
                   duration_s=60, it_kW=it, T_out_C=t, solar_W_m2=0, source="test")
            row=step(state,x,{},60,c)
            ensure(row["complete"], name+" incomplete")
            state=row["next_state"]
            sw+=row["switches"]
            prot+=row["protections"]
        ensure(sw==count, f"{name}: expected {count}, got {sw}")
        result[name]=dict(switches=sw, protection_events=prot)
    for t in (16,17,18):
        replay("single_"+str(t),SWEEP,400,"fixed",60,t,0)
    replay("two_thresholds",SWEEP,400,"fixed",2)
    for s in ("fixed","capacity"):
        replay(s+"_620",[15.78,15.82]*30,620,s,59 if s=="fixed" else 0)
        replay(s+"_681.65",[14.98,15.02]*30,681.65,s,59)
    return dict(version=VERSION, baseline=result)


def close(a,b):
    return type(a) in (int,float) and math.isfinite(a) and abs(a-b)<=1e-6


def check(actual):
    tests, expected=cases()
    ensure(type(actual) is dict and set(actual)==set(tests), "missing or unexpected cases")
    summary={}
    for key,t in tests.items():
        modes, safety=expected[key]
        rows=actual[key]
        ensure(type(rows) is list and len(rows)==len(modes), key+" row count")
        counts=Counter()
        for i,r in enumerate(rows):
            msg=f"{key} minute {i}: "
            temp=t["T_out_C"][i]
            it=t["it_kW"][i]
            req=it+4+HEAT*(temp-24)
            sw=int(i>0 and modes[i]!=modes[i-1])
            for k,v in dict(i=i, switches=sw, protective_entry=int(i in safety)).items():
                ensure(type(r[k]) is int and r[k]==v,msg+k)
            ensure(r["complete"] is True and r["mode_end"]==MP[modes[i]],msg+"mode or gap")
            for k,v in dict(T_out_C=temp,it_kW=it,Q_req_kW=req,Q_FC_max_kW=min(800,K*(24-temp)),
                            T1_C=24, valid_s=60).items():
                ensure(close(r[k],v),msg+k)
            counts["switches"]+=sw
            counts["protective_FC_entries"]+=r["protective_entry"]
        summary[key]=dict(counts)
    return dict(trace_check="matched", cases=summary)


def selftest():
    # Internal checker smoke test only. These rows are never exported as evidence.
    tests, expected=cases()
    trial={}
    for key,t in tests.items():
        modes, safety=expected[key]
        trial[key]=[dict(i=i,complete=True,mode_end=MP[modes[i]],T_out_C=T,it_kW=P,
                         T1_C=24, valid_s=60, Q_req_kW=P+4-1.185*(24-T),
                         Q_FC_max_kW=min(800,75.978*(24-T)),protective_entry=int(i in safety),
                         switches=int(i>0 and modes[i-1]!=modes[i]))
                    for i,(T,P) in enumerate(zip(t["T_out_C"],t["it_kW"]))]
    result=check(trial)["cases"]
    ensure([result[k]["switches"] for k in ("single_16","single_17","single_18","two_thresholds")]
           ==[60,60,60,2],"sweep construction")
    for field,val in [("switches",0),("protective_entry",0),("mode_end","DX"),("T1_C",20)]:
        row=trial["capacity_forced"][1]
        old=row[field]
        row[field]=val
        try:
            check(trial)
        except ValueError:
            row[field]=old
        else:
            raise ValueError("mutation not rejected")
    return dict(checker_only="ok",model_tested=False,case_count=len(tests),rejected_mutations=4)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="cmd",required=True)
    for name in ("generate","selftest"):
        sub.add_parser(name)
    sub.add_parser("baseline").add_argument("step2",type=Path)
    sub.add_parser("check").add_argument("results",type=Path)
    a=p.parse_args()
    if a.cmd=="baseline": data=baseline(a.step2)
    elif a.cmd=="generate": data=generate()
    elif a.cmd=="selftest": data=selftest()
    else: data=check(json.loads(a.results.read_text(encoding="utf-8-sig")))
    print(json.dumps(data, indent=2, allow_nan=False))
