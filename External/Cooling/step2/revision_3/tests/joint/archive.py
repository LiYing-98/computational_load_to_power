"""JP-1.1 / archived R1b and JP72 synthetic replay.

Adapted from revision_2/tests/joint211.py. The comparison uses only source
IT, weather, a DX initial seed and a site/time binding. Historical DX outputs
are checked only where available. No facility or upstream model is imported.
"""
import argparse
from copy import deepcopy
import csv
from datetime import datetime, timedelta
import hashlib
import json
import math
from pathlib import Path
import sys
from zipfile import ZipFile

HERE = Path(__file__).resolve().parents[2]
OLD = HERE.parent / "revision"
SRC = HERE / "src"
sys.path.insert(0,str(SRC))
from cooling21 import step, initial, simulate
from settings21 import Config, VERSION
from bridge21 import map_initial, batch, align


def need(good, message):
    if not good:
        raise ValueError(message)


def read(path):
    return path.read_text(encoding="utf-8-sig")


def save(path, data):
    with path.open("x",encoding="utf8",newline="\n") as f:
        json.dump(data,f,indent=2,ensure_ascii=False,allow_nan=False)
        f.write("\n")


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def imports():
    paths={k:Path(sys.modules[k].__file__).resolve() for k in ("cooling21","settings21","bridge21","years21")}
    need(all(p.parent==SRC for p in paths.values()) and VERSION=="cooling21/2.1.2","wrong version")
    return {str(p.relative_to(HERE).as_posix()):sha(p) for p in paths.values()}


def coverage(rows, expected_s):
    valid = math.fsum(y["valid_s"] for y in rows)
    gap = next((y for y in rows if not y["complete"]),None)
    first = None if not gap else (datetime.fromisoformat(gap["start"])+timedelta(seconds=gap["valid_s"])).isoformat()
    known = math.fsum(a["known_cool_kWh"] for a in rows)
    good=valid-math.fsum(y["out_band_s"] for y in rows)
    need(0<=good+1e-6 and good<=valid+1e-6 and valid<=expected_s+1e-6,"range")
    complete=gap is None and abs(valid-expected_s)<1e-6
    fields=("shortfall_kWh","heat_deficit_kWh","fc_limited_s","fc_limited_entries","fc_limited_takeovers","unmet_s","protections","switches")
    return dict(requested_s=expected_s,valid_s=valid,unknown_s=expected_s-valid,coverage=valid/expected_s,
                band_s=good,band_fraction_valid=good/valid if valid else None,known_cool_kWh=known,
                E_cool_kWh=known if complete else None,complete=complete,first_gap=first,
                reason=None if gap is None else gap["reason"],
                **{key:math.fsum(y[key] for y in rows) for key in fields})


def exchange(y):
    """One non-IT electrical branch. Keep the cooling aliases out of sums."""
    need(y["cooling_kW"]==y["P_cool_kW"] and y["cooling_kWh"]==y["E_cool_kWh"],"alias")
    if not y["complete"]:
        need(y["P_cool_kW"] is None and y["E_cool_kWh"] is None,"unknown power")
        return None
    p=y["P_cool_kW"]
    need(math.isclose(p*y["duration_s"]/3600,y["E_cool_kWh"],abs_tol=1e-6,rel_tol=1e-9),"electrical integral")
    return p


def parsed(path):
    return json.loads(read(path))


def table(path):
    return list(csv.DictReader(read(path).splitlines()))


def export(path,rows):
    with path.open("x",encoding="utf8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


class Compare:
    def __init__(self):
        self.values=dict(max_abs={},samples={},failures=[],first_difference=None)

    def check(self,t,k,x,y):
        d=abs(float(x)-float(y))
        v=self.values
        v["samples"][k]=v["samples"].get(k,0)+1
        if k not in v["max_abs"] or d>v["max_abs"][k]["error"]:
            v["max_abs"][k]=dict(error=d,at=t)
        if d and v["first_difference"] is None:
            v["first_difference"]=dict(start=t,field=k,observed=x,reference=y,abs=d)
        if not math.isclose(float(x),float(y),abs_tol=1e-6,rel_tol=1e-9):
            v["failures"].append(dict(start=t,field=k,observed=x,reference=y,abs=d))


def bind(spec,policy,site,begin,end):
    need(site["thermal_id"]=="DX_DAY_V1" and site["formal"] is False and
         site["conditioned_zones"]==1 and site["it_heat_fraction"]==1 and
         site["control_mode"]=="A","unsupported JP initial source")
    cfg=deepcopy(spec)
    cfg.update(site_id=site["site_id"],start=begin,end_exclusive=end)
    c=Config(cfg,policy)
    s=map_initial(c,site)
    need(s["start"]==begin and s["T_C"]==site["initial"]["T_C"] and
         s["Q_prev_kW"]==site["initial"]["Q_prev_kW"] and s["mode"]=="DX","initial mapping")
    return c,s


def forcing(site,w,t,dt,p):
    a=datetime.fromisoformat(w["start"])
    need(a<=t<t+timedelta(seconds=dt)<=a+timedelta(seconds=int(w["duration_s"])),"weather clock")
    return dict(site_id=site["site_id"],start=t.isoformat(),duration_s=dt,boundary="site_IT_AC_input",
                it_kW=p,T_out_C=float(w["T_out_C"]),solar_W_m2=float(w["solar_W_m2"]),source=w["source"])


def response(y):
    keys=("T0_C","T1_C","Q_cool_kW","P_cool_kW","E_cool_kWh","valid_s","known_cool_kWh",
          "FC_s","DX_s","switches","protections","mode_end","reason","complete","first_out_s","stop_s",
          "shortfall_kWh","heat_deficit_kWh","out_band_s","fc_cap_lock","fc_limited_s","fc_limited_entries","fc_limited_takeovers","unmet_s")
    need(y["E_cool_kWh"]==y["cooling_kWh"] and y["P_cool_kW"]==y["cooling_kW"],"alias")
    return {**{k:y[k] for k in keys},"psd_cooling_kW":exchange(y),"Q_last_kW":(y["next_state"] or {}).get("Q_prev_kW")}


def batch_check(rows,inputs,model,site,weather,source_seed,detail,comp):
    # Only two-field seeds from DX_DAY_V1. Register Step2 explicitly and do not reuse the legacy identifier.
    adapted_site=dict(site,thermal_id=model.case,timezone=model.offset)
    adapted_site.pop("initial")
    adapted_site.pop("thermal_config",None)
    it=[dict(site_id=x["site_id"],boundary=x["boundary"],start=x["start"],duration_s=x["duration_s"],
             it_kW=x["it_kW"],it_kWh=x["it_kW"]*x["duration_s"]/3600,evidence=site["evidence"])
        for x in rows]
    outputs=batch(adapted_site,weather,it,model,inputs[-1]["end"],state=source_seed)
    n=0
    for (new,s),ref,baseline in zip(outputs,rows,detail,strict=True):
        t=ref["start"]
        need(t==new["start"] and new["duration_s"]==ref["duration_s"],"batch clock mismatch")
        for field in ["P_cool_kW","E_cool_kWh","valid_s","T0_C","T1_C","Q_cool_kW","known_cool_kWh","FC_s","DX_s"]:
            comp.check(t,"batch_"+field,new[field],ref[field])
        need(s==baseline and new["mode_end"]==ref["mode_end"] and new["fc_cap_lock"]==ref["fc_cap_lock"] and
             new["switches"]==ref["switches"] and new["protections"]==ref["protections"],
             "batch state mismatch")
        n+=1
    return n


def short(name,spec,policy,source,out,current=False, winter=False):
    source = source if current else source/"JP"
    site=parsed(source/"cases"/name/"site/site.json")
    weather=table(source/"cases"/name/"site/weather.csv")
    reference=table(source/"results"/("new_A" if current else "batch_A")/name/"segments.csv")
    c,state=bind(spec,policy,site,reference[0]["start"],reference[-1]["end"])
    comp=Compare()
    rows=[]
    seed,states=state,[]
    for ref in reference:
        t=ref["start"]
        tm=datetime.fromisoformat(t)
        dt=float(ref["duration_s"])
        need((datetime.fromisoformat(ref["end"])-tm).total_seconds()==dt and ref["site_id"]==site["site_id"],
             "JP segment clock")
        w=next(row for row in weather if datetime.fromisoformat(row["start"])<=tm<
               datetime.fromisoformat(row["start"])+timedelta(seconds=int(row["duration_s"])))
        x=forcing(site,w,tm,dt,float(ref["it_kW"]))
        comp.check(t,"IT_scope_kW",x["it_kW"],math.fsum(float(ref[k]) for k in ("server_kW","shared_kW")))
        for k in ("T_out_C","solar_W_m2"):
            if ref[k]!="":
                comp.check(t,k,x[k],ref[k])
        y=step(state,x,{},dt,c)
        need(y["complete"],"short JP replay incomplete")
        state=y["next_state"]
        states.append(state)
        match=ref["cooling_kW"]!=""
        row=dict(**x,**response(y),comparable=match,original_status=ref["thermal_status"])
        for key,prior in [("P_cool_kW","cooling_kW"),("E_cool_kWh","known_cooling_kWh"),
                          ("T1_C","T_end_C"),("Q_cool_kW","Q_cool_kWth"),("Q_last_kW","Q_prev_end_kWth")]:
            row["reference_"+key]=ref[prior]
            if match:
                comp.check(t,key,row[key],ref[prior])
        rows.append(row)
    if name=="weather_gap":
        cold=[row for row in rows if row["T_out_C"]==14.99]
        expected="DX_s" if winter and policy=="fixed" else "FC_s"
        need(cold and all(x[expected]==x["duration_s"] for x in cold) and
             math.fsum(x["duration_s"] for x in cold)==3600,"14.99C policy mismatch")
    else:
        need(all(x["comparable"] for x in rows),"unexpected reference gap")
    checked=batch_check(rows,reference,c,site,weather,seed,states,comp)
    export(out/f"{name}_{policy}.csv",rows)
    same=[a for a in rows if a["comparable"]]
    it_sum=math.fsum(x["duration_s"]*x["it_kW"]/3600 for x in rows)
    if current:
        summary=parsed(source/"results/new_A"/name/"summary.json")
        comp.check("case","it_kWh",it_sum,summary["it_kWh"])
        need(summary["valid_s"]==sum(x["duration_s"] for x in same),"wrong reference duration")
    return dict(n=len(rows),uid=c.uid,it_kWh=it_sum,metrics=coverage(rows,math.fsum(x["duration_s"] for x in rows)),batch_state_matches=checked,comparable=len(same),comparable_s=math.fsum(x["duration_s"] for x in same),
                comparable_kWh=math.fsum(x["E_cool_kWh"] for x in same),
                total_kWh=math.fsum(x["E_cool_kWh"] for x in rows),
                first_noncomparable=next((x["start"] for x in rows if not x["comparable"]),None),
                **{k:math.fsum(a[k] for a in rows) for k in ("valid_s","DX_s","FC_s","switches","protections")},
                **comp.values)


def load_long(file):
    with ZipFile(file) as f:
        def text(name):
            return f.read("fixtures/continuous_72h/"+name).decode("utf-8-sig")
        def rows(name):
            return list(csv.DictReader(text(name).splitlines()))
        site=json.loads(text("site/site.json"))
        summary=json.loads(text("expected/summary.json"))
        weather=rows("site/weather.csv")
        hist=rows("expected/windows_15min.csv")
        job,=rows("business/training_jobs.csv")
    start,stop=(datetime.fromisoformat(job[k]) for k in ("start","end"))
    need(len(hist)==288 and len(weather)==72,"fixture size")
    prepared=[]
    for i,ref in enumerate(hist):
        t=datetime.fromisoformat(ref["start"])
        need(t==datetime.fromisoformat(summary["start"])+timedelta(seconds=900*i) and
             ref["site_id"]==site["site_id"] and float(ref["duration_s"])==900,"fixture clock")
        u=t+timedelta(seconds=900)
        cuts=sorted({t,u} | {c for c in (start,stop) if t<c<u})
        parts=[]
        for a,b in zip(cuts,cuts[1:]):
            dt=(b-a).total_seconds()
            if len(cuts)==2:
                power=float(ref["it_kW"])
            else:
                bg=math.fsum(float(ref[k+"_kW"]) for k in ("infer_gpu","infer_cpu","infer_residual","shared","nonrun_gpu"))
                terms=("train_gpu","train_cp","train_rp") if start<=a<stop else ("idle",)
                extra=math.fsum(float(ref[k+"_kWh"]) for k in terms)*3600/dt
                power=bg+extra
            parts.append(forcing(site,weather[i//4],a,dt,power))
        prepared.append((ref,parts))
    return site,summary,prepared


def long_run(spec,policy,fixture,out,restart=False,cold=False):
    site,summary,prepared=fixture
    c,state=bind(spec,policy,site,summary["start"],summary["end"])
    rows=[]
    checks=Compare()
    windows=[]
    origin=datetime.fromisoformat(summary["start"])
    first=None
    for i,(ref,parts) in enumerate(prepared):
        if restart and i in (96,192):
            checkpoint=out/f"day{i//96+1}_{policy}.json"
            save(checkpoint,state)
            state=parsed(checkpoint)
        electricity=[]
        for x in parts:
            t=datetime.fromisoformat(x["start"])
            if cold:
                x=dict(x,source="synthetic_low_load_minus10",T_out_C=-10.0,solar_W_m2=0.)
            y=step(state,x,{},x["duration_s"],c)
            state=y["next_state"]
            if first is None and y["first_out_s"] is not None:
                first=(t-origin).total_seconds()+y["first_out_s"]
            rows.append(dict(index=i,**x,**response(y)))
            if not y["complete"]:
                stop=(t-origin).total_seconds()+y["stop_s"]
                need(cold and y["reason"]=="room_outside" and not state and
                     first is not None and first<stop and y["P_cool_kW"] is None and y["E_cool_kWh"] is None,
                     "trusted prefix semantics")
                export(out/f"cold_{policy}.csv",rows)
                return dict(uid=c.uid,metrics=coverage(rows,259200),first_out_s=first,stop_s=stop,reason=y["reason"],last_C=y["T1_C"],
                        known_kWh=math.fsum(row["known_cool_kWh"] for row in rows),
                        valid_s=math.fsum(row["valid_s"] for row in rows),gap_s=259200-stop,
                        coverage=stop/259200,full_kWh=None)
            electricity.append(y["cooling_kWh"])
        row=dict(start=ref["start"],it_kWh=math.fsum(a["it_kW"]*a["duration_s"]/3600 for a in parts),
                 cooling_kWh=math.fsum(electricity),T_end_C=state["T_C"],Q_prev_end_kWth=state["Q_prev_kW"])
        for k in ("it_kWh","cooling_kWh","T_end_C","Q_prev_end_kWth"):
            checks.check(ref["start"],k,row[k],ref[k])
            row["reference_"+k]=float(ref[k])
        row["state_fingerprint"]=hashlib.sha256(json.dumps(state,sort_keys=True,allow_nan=False).encode()).hexdigest()
        windows.append(row)
    need(not cold and len(rows)==290 and len(windows)==288,"JP72 segmentation")
    if not restart:
        export(out/f"long_windows_{policy}.csv",windows)
        export(out/f"long_segments_{policy}.csv",rows)
    fingerprint=hashlib.sha256(json.dumps([windows,rows],sort_keys=True,allow_nan=False).encode()).hexdigest()
    return dict(uid=c.uid,metrics=coverage(rows,259200),segments=len(rows),windows=len(windows),all_segment_and_window_sha256=fingerprint,
            it_kWh=math.fsum(x["it_kWh"] for x in windows),
            E_cool_kWh=math.fsum(x["cooling_kWh"] for x in windows),
            **checks.values)


def actions_probe(spec,policy,out):
    """Split independently at physical inputs and then at extra reporting edges."""
    c=Config(spec,policy)
    batch_site=dict(site_id=c.site,thermal_id=c.case,timezone=c.offset,formal=False,
                    conditioned_zones=1,it_heat_fraction=1)
    def stamp(t):
        return (c.t0+timedelta(seconds=t)).isoformat()
    def x(a,b,it):
        return dict(start=stamp(a),duration_s=b-a,it_kW=it,site_id=c.site,
                    evidence="synthetic action replay",boundary="site_IT_AC_input")
    weather=[dict(start=stamp(0),duration_s=1110,T_out_C=14.99,solar_W_m2=0,source="pulse"),
             dict(start=stamp(1110),duration_s=690,T_out_C=16,solar_W_m2=0,source="pulse")]
    it=[x(0,777,150),x(777,1800,614)]
    actions=[dict(start=stamp(791),duration_s=114,control_mode="B",cap_kW=15,available_kW=750),
             dict(start=stamp(905),duration_s=65,control_mode="C",set_C=23,available_kW=650)]
    save(out/f"action_inputs_{policy}.json",dict(site=batch_site,weather=weather,it=it,actions=actions,
                                                 end=stamp(1800),extra_report_edges_s=[802,900,912,1121]))
    # Each shorter record is a physical copy of the corresponding IT interval.
    split_it=[x(0,777,150)]+[x(a,b,614) for a,b in zip([777,802,900,912,1121],[802,900,912,1121,1800])]
    coarse=list(batch(batch_site,weather,it,c,stamp(1800),actions=actions))
    fine=list(batch(batch_site,weather,split_it,c,stamp(1800),actions=actions))
    records=list(align(batch_site,weather,split_it,c,stamp(1800),actions=actions))
    need([z["start"] for z,s in fine]==[stamp(i) for i in (0,777,791,802,900,905,912,970,1110,1121)],"merged clock")
    check=Compare()
    state=None
    for (b,st),(inputs,act),s in zip(fine,records,simulate(records,c),strict=True):
        y=step(state,inputs,act,inputs["duration_s"],c)
        need(y==s and y["next_state"]==st and y["complete"],"step, simulate and batch state")
        state=st
        for k,v in response(y).items():
            if k not in ("Q_last_kW","psd_cooling_kW"):
                need(b[k]==v,"batch discrepancy "+k)
        if act.get("cap_kW") is not None:
            need(b["cap_kW"]==15 and b["action_available_kW"]==750 and
                 any(seg["cap_active"] for seg in y["segments"]),"electrical action not binding")
        if act.get("set_C") is not None:
            need(b["set_C"]==23 and b["action_available_kW"]==650,"setpoint action")
    for row,st in coarse:
        left=datetime.fromisoformat(row["start"])
        right=left+timedelta(seconds=row["duration_s"])
        part=[(a,s) for a,s in fine if left<=datetime.fromisoformat(a["start"])<right]
        for k in ("duration_s","valid_s","E_cool_kWh","Q_cool_kWh","shortfall_kWh","heat_deficit_kWh",
                  "out_band_s","unmet_s","fc_limited_s"):
            check.check(row["start"],k,row[k],math.fsum(v[k] for v,s in part))
        for k in ("switches","protections","fc_limited_entries","fc_limited_takeovers"):
            need(row[k]==sum(v[k] for v,s in part),"event count "+k)
        need(st==part[-1][1],"report cut changed end state")
    need(not check.values["failures"],"split mismatch")
    for label,sample in [("merged",coarse),("split",fine)]:
        export(out/f"actions_{label}_{policy}.csv", [dict(row,psd_cooling_kW=exchange(row),state_sha=s["checksum"]) for row,s in sample])
    gap_weather=[dict(weather[0],duration_s=903),weather[1]]
    gap=list(batch(batch_site,gap_weather,split_it,c,stamp(1800),actions=actions))
    lost=next(i for i,(q,s) in enumerate(gap) if not q["complete"])
    need(gap[lost][0]["reason"]=="missing_input" and gap[lost][0]["start"]==stamp(903),
         "weather gap not identified")
    need(all(s is None and exchange(v) is None and v["valid_s"]==0 for v,s in gap[lost:]),"false restart")
    export(out/f"gap_{policy}.csv",[dict(row,psd_cooling_kW=exchange(row)) for row,s in gap])
    return dict(uid=c.uid,merged=len(coarse),split=len(fine),batch_and_step_state_matches=len(fine),
                totals=coverage([y for y,s in fine],1800),gap=coverage([y for y,s in gap],1800),
                merged_kWh=math.fsum(v["E_cool_kWh"] for v,s in coarse),**check.values)


def current_inventory(root):
    manifest=root/"SHA256SUMS.txt"
    expected={line.split("  ",1)[1]:line.split("  ",1)[0] for line in read(manifest).splitlines()}
    checked={}
    for name in ("mixed","weather_gap","artifact"):
        for item in ("cases/{}/site/site.json","cases/{}/site/weather.csv","results/new_A/{}/segments.csv",
                     "results/new_B/{}/segments.csv","results/new_A/{}/summary.json","results/new_A/{}/integration.json"):
            key=item.format(name)
            checked[key]=sha(root/key)
            need(checked[key]==expected[key],"changed "+key)
        need(checked[f"results/new_A/{name}/segments.csv"]==checked[f"results/new_B/{name}/segments.csv"],"JP A/B discrepancy")
        meta=parsed(root/f"results/new_A/{name}/integration.json")
        need(meta["executed_rule"]=="JP-rho-2/planning_continuous_v1","unexpected JP rule")
    return dict(source="JointPower/step1/revision_1_1",manifest=sha(manifest),checked=checked,
                rule="JP-rho-2/planning_continuous_v1",matching_A_B=True)


def cell(args):
    tag,policy,spec,source,current,prepared,out=args
    dst=out/tag/policy
    dst.mkdir(parents=True)
    data={}
    for label,folder in [("archive",source),("JP_1_1",current)]:
        (dst/label).mkdir()
        group=data[label]={}
        for case in ("artifact","mixed","weather_gap"):
            group[case]=short(case,spec,policy,folder,dst/label,label=="JP_1_1",tag=="C_winter")
            need(not group[case]["failures"] and group[case]["metrics"]["complete"],"short discrepancy")
    need(data["archive"]["mixed"]["it_kWh"]!=data["JP_1_1"]["mixed"]["it_kWh"],"versions confounded")
    if tag!="C_winter":
        continuous=long_run(spec,policy,prepared,dst)
        restarted=long_run(spec,policy,prepared,dst,restart=True)
        need(continuous==restarted and not continuous["failures"],"JP72 comparison")
        data["JP72"]=dict(continuous,restarts=2,full_replay_match=True)
        data["cold_JP72"]=long_run(spec,policy,prepared,dst,cold=True)
        data["actions"]=actions_probe(spec,policy,dst)
        need(not data["actions"]["failures"],"action comparison")
    return tag,policy,data


def main(out):
    history=OLD/"history/01"
    source=history/"isolated"
    bundle=OLD/"kit/reference/JP72_fixture.zip"
    current=HERE.parents[3]/"JointPower/step1/revision_1_1"
    need(out.resolve().is_relative_to(HERE/"runs"),"choose a fresh folder in revision_3/runs")
    out.mkdir(parents=True)
    audit=parsed(history/"versions.json")["comparisons"]
    checked={}
    for key,entry in audit["JP"]["detail"].items():
        if entry.get("used_as_input"):
            checked[key]=sha(source/"JP"/key)
            need(checked[key]==entry["sha256"],"changed input "+key)
    results=dict(version=VERSION,python=sys.version,source_sha256=imports(),test_sha256=sha(Path(__file__)),
                 fixture_sha256=sha(bundle),archive_inventory_sha256=sha(history/"versions.json"),
                 archive_input_sha256=checked,current=current_inventory(current),
                 formal=False,abs_tol=1e-6,rel_tol=1e-9,passed=False)
    try:
        prepared=load_long(bundle)
        tasks=[]
        for tag in ("B","C","C_winter"):
            path=HERE/"configs"/(tag+".json")
            spec=parsed(path)
            block=results[tag]=dict(config_sha256=sha(path),config=path.relative_to(HERE).as_posix())
            for policy in ("fixed","capacity"):
                tasks.append((tag,policy,spec,source,current,prepared,out))
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(max_workers=3) as pool:
            for tag,policy,data in pool.map(cell,tasks):
                need(all(sha(HERE/p)==h for p,h in results["source_sha256"].items()),"source changed")
                results[tag][policy]=data
        results["passed"]=True
    finally:
        save(out/"summary.json",results)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("out",type=Path)
    main(parser.parse_args().out)
