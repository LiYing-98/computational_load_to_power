"""Fixed-day R1a tests. The original programs are never imported from the baseline."""
from pathlib import Path
from math import fsum
from unittest.mock import patch
import argparse
import csv
import json
import shutil

from replay import DATA, HERE, read, require, save, sha, table
import study

NAMES = "windows evidence daily coverage peaks pue differences deltas".split()
PARTS = "infer_gpu infer_cpu infer_residual infer train_gpu train_cp train_rp idle train server shared it cooling other_aux supply_loss center".split()


def near(a, b):
    require(abs(float(a)-float(b)) < 1e-9, f"{a} != {b}")


def compare_original(out, baseline):
    records=[]
    for batch in ("run_01", "run_02"):
        for stem in NAMES:
            name=Path(batch)/(stem+".csv")
            old,new=baseline/name,out/name
            require(old.resolve()!=new.resolve(),"baseline equals output")
            with old.open(encoding="utf-8-sig",newline="") as a,new.open(encoding="utf-8-sig",newline="") as b:
                x,y=list(csv.reader(a)),list(csv.reader(b))
            require(len(x)==len(y) and x[0]==y[0],f"{name}: dimensions or headers")
            columns=x[0]
            for i,(left,right) in enumerate(zip(x[1:],y[1:],strict=True)):
                require(len(left)==len(right)==len(columns),f"{name} {i} schema")
                for key,orig,value in zip(columns,left,right,strict=True):
                    require(orig==value,f"{name} {i} {key}: {orig!r} != {value!r}")
            records.append(dict(table=name.as_posix(),rows=len(x)-1,columns=len(columns),
                                cells=len(columns)*(len(x)-1),different_cells=0,
                                original_sha256=sha(old),actual_sha256=sha(new),same_bytes=sha(old)==sha(new)))
    table(out/"review"/"tables.csv",records)
    return sum(r["cells"] for r in records)


def compare_rp(out):
    sets=[("E3",0),("E6",200),("R250",250)]
    entries={}
    daily=[]
    fields=[p+"_kW" for p in PARTS]
    for name,rp in sets:
        folder=out/("rp250" if name=="R250" else "run_01")
        host=folder/"calls"/name/"train"
        req=json.loads((host/"request.json").read_bytes())
        base=json.loads((DATA/"train_base.json").read_bytes())
        for j in req["jobs"]:
            require(j["scenario"]["Rp_W"]==rp,"wrong Rp")
            j["scenario"].pop("basis")
            j["scenario"].pop("Rp_W")
        for j in base["jobs"]:
            j["scenario"].pop("basis")
            j["scenario"].pop("Rp_W")
        require(req==base, "training demand/schedule drift")
        pd=next(r for r in read(folder/"daily.csv") if r["case_id"]==name)
        daily.append(dict(Rp_W=rp,**pd))
        near(pd["active_host_h"],32)
        rows=[r for r in read(folder/"evidence.csv") if r["case_id"]==name]
        require(len(rows)==96,"coverage")
        fdir=folder/"calls"/name/"facility"
        trace=json.loads((fdir/"calls.json").read_bytes())
        require([x["module"] for x in trace["calls"]]==["IT","Cooling","Auxiliary","PSD"],"facility chain")
        for c in trace["calls"]:
            for field in ("inputs","outputs"):
                for file,digest in c[field].items():
                    require(sha(fdir/file)==digest,f"{name} {file} SHA-256")
        for w in rows:
            require(w["status"]=="scenario" and w["series"]==name and w["cooling_status"]=="scenario"
                    and w["in_band"]=="True" and w["substeps"]=="180", "thermal audit")
            near(w["train_rp_kW"],rp*int(w["active_train_hosts"])/1000)
            near(w["it_kW"],float(w["server_kW"])+float(w["shared_kW"]))
            expected=float(w["it_kW"])/.95+(float(w["cooling_kW"])+4)/.98
            near(w["center_kW"],expected)
        for k in fields:
            near(pd[k+"h"],fsum(float(w[k]) for w in rows)/4)
        entries[name]=rows
    table(out/"review"/"rp_daily.csv",daily)
    all_rows=[]
    summary=[]
    for (name,rp),(ref,prev) in [(sets[1],sets[0]),(sets[2],sets[0]),(sets[2],sets[1])]:
        rows=[]
        for a,b in zip(entries[name],entries[ref],strict=True):
            require(all(a[key]==b[key] for key in ("start","slot","duration_s","T_out_C","solar_W_m2",
                                                   "active_train_hosts","hosts","train_gpu_kW","train_cp_kW",
                                                   "infer_kW","other_aux_kW","shared_kW","idle_kW")),"other input changed")
            r=dict(case_id=name,baseline=ref,slot=a["slot"],start=a["start"],active=a["active_train_hosts"],
                   **{k:float(a[k])-float(b[k]) for k in fields})
            near(r["it_kW"],int(a["active_train_hosts"])*(rp-prev)/1000)
            near(r["center_kW"],r["it_kW"]+r["cooling_kW"]+r["supply_loss_kW"])
            rows.append(r)
        all_rows.extend(rows)
        da,db=(next(row for row in daily if row["case_id"]==c) for c in (name,ref))
        top=max(rows,key=lambda row:abs(row["center_kW"]))
        r=dict(case_id=name,baseline=ref,delta_Rp_W=rp-prev,
               **{k+"h":fsum(row[k] for row in rows)/4 for k in fields},
               peak_delta_kW=float(da["peak_kW"])-float(db["peak_kW"]),
               peak_start=da["peak_start"],baseline_peak_start=db["peak_start"],
               max_abs_kW=abs(top["center_kW"]),max_abs_start=top["start"])
        near(r["it_kWh"],32*(rp-prev)/1000)
        summary.append(r)
    table(out/"review"/"rp_deltas.csv",all_rows)
    table(out/"review"/"rp_delta_daily.csv",summary)
    return summary


def changes(root,out):
    results=[]
    examples=out/"counterexamples"
    examples.mkdir()
    base=[r for r in read(out/"run_01"/"windows.csv") if r["case_id"]=="E3"]
    for mode in ("missing","restored","idle","no_source","known_partial"):
        where=examples/mode
        data=where/"input"
        shutil.copytree(DATA,data)
        states=read(DATA/"train_states.csv")
        require(states[0]["host"]=="T01" and states[0]["end_s"]=="28800","T01 first interval")
        original=states.pop(0)
        if mode=="restored":
            states.insert(0,original)
        elif mode in ("idle","no_source","known_partial"):
            if mode!="known_partial":
                states.insert(0,original)
            for row in states:
                row.update(idle_kW="",source="")
            target="T02" if mode=="known_partial" else "T01"
            row=next(r for r in states if r["host"]==target and r["schedule"]=="base" and r["start_s"]=="0")
            row.update(state="idle",idle_kW="0.30",source="" if mode=="no_source" else "synthetic AC inlet")
        with (data/"train_states.csv").open("w",encoding="utf-8",newline="") as f:
            writer=csv.DictWriter(f,fieldnames=list(states[0]))
            writer.writeheader()
            writer.writerows(states)
        result=where/"calc"
        tables,_=study.run(root,data,result,only=["E3"])
        rows=read(result/"windows.csv")
        idle=next(r for r in tables["coverage"] if r["quantity"]=="idle")
        audit=read(result/"calls/E3/train/idle_audit.csv")
        daily=tables["daily"][0]
        require(len(rows)==len(audit)==96 and all(w["idle_kW"]=="0.0" for w in rows[32:]),"idle tail")
        if mode in ("missing","no_source","known_partial"):
            why="IDLE_POWER_OR_SOURCE_MISSING" if mode=="no_source" else "MISSING_INVENTORY_STATE"
            require(all(w["idle_kW"]==w["train_kW"]==w["server_kW"]=="" and why in w["train_reason"]
                        for w in rows[:32]),"unknown state propagated")
            require(all(w["train_kW"]!="" for w in rows[32:]),"independent IT coverage")
            require(idle["valid_s"]==57600 and idle["missing_s"]==28800 and idle["kWh"] is None and
                    daily["idle_kWh"] is None and daily["pue"] is None and daily["valid_s"]==0,"missing idle statistics")
            known=.30 if mode=="known_partial" else 0
            for w,r in zip(rows[:32],audit[:32],strict=True):
                near(w["known_train_kW"],known)
                near(r["known_idle_kW"],known)
            delta=None
        else:
            why=""
            require(idle["valid_s"]==86400 and idle["missing_s"]==0,"complete state hours")
            delta=fsum(float(a["server_kW"])-float(b["server_kW"]) for a,b in zip(rows,base,strict=True))/4
            near(delta,2.4 if mode=="idle" else 0)
            near(daily["idle_kWh"],delta)
            if mode=="restored":
                require(rows==base,"restoring the off record did not restore the full trace")
            else:
                require(all(w["idle_kW"]=="0.3" for w in rows[:32]),"idle source lost")
        results.append(dict(test=mode,status="pass",reason=why,idle_valid_s=idle["valid_s"],
                            idle_missing_s=idle["missing_s"],idle_kWh=idle["kWh"],added_server_kWh=delta,
                            known_idle_kW_first=audit[0]["known_idle_kW"],center_valid_s=daily["valid_s"]))
    for mode in ("infer_liquid","train_liquid","invalid_method","other_site","explicit_air","demo_assumption"):
        where=examples/mode
        data=where/"input"
        shutil.copytree(DATA,data)
        site=json.loads((data/"site.json").read_bytes())
        layout=json.loads((data/"layout.json").read_bytes())
        if mode=="infer_liquid":
            layout["groups"][0]["cooling"]="liquid_only"
        elif mode=="train_liquid":
            site["training_cooling"]={"T01":"liquid_only"}
        elif mode=="invalid_method":
            site["training_cooling"]={"T02":"unknown_method"}
        elif mode=="other_site":
            site["site"]="not_the_original_demo"
        elif mode=="explicit_air":
            for g in layout["groups"]:
                g["cooling"]="air"
            site["training_cooling"]={f"T{i:02d}":"air" for i in range(1,9)}
        for file,doc in (("site.json",site),("layout.json",layout)):
            (data/file).write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding="utf-8")
        if mode in ("explicit_air","demo_assumption"):
            # A compatibility declaration is not evidence of site validation.
            site,cases,_=study.preflight(root,data,["E3"])
            rows=study.compatibility.preflight(data,cases,site)
            table(where/"cooling_check.csv",rows)
            total=sum(bool(r["warning"]) for r in rows)
            require(len(rows)==13 and total==(0 if mode=="explicit_air" else 13) and
                    all(r["verified"] is False for r in rows), "compatibility flags")
            message=f"{total} ASSUMED_AIR_DEMO_ONLY"
        else:
            # Refusal must precede even the cluster preflight subprocess.
            with patch.object(study.inference,"preflight",side_effect=AssertionError("premature dispatch")):
                try:
                    study.preflight(root,data,["E3"])
                except ValueError as exc:
                    message=str(exc)
                else:
                    raise AssertionError(f"{mode} accepted")
            needles={"infer_liquid":["H1","liquid_only"],"train_liquid":["T01","liquid_only"],
                     "invalid_method":["T02","unknown_method"],"other_site":["H1","unspecified"]}[mode]
            require(all(k in message for k in needles+[site["site"],"cooling"]),"undocumented refusal")
            save(where/"refusal.json",dict(reason=message,model_calls=0))
        results.append(dict(test=mode,status="pass",reason=message))
    table(out/"review"/"changes.csv",results)
    return results


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    for name in ("out","root","baseline"):
        cli.add_argument("--"+name,type=Path,required=True)
    args=cli.parse_args()
    out=args.out.resolve()
    require(out.is_relative_to(HERE) and out!=HERE,"out must be inside r1a")
    cells=compare_original(out,args.baseline.resolve())
    print("Exact cells",cells,flush=True)
    rp=compare_rp(out)
    print("Rp sensitivity",rp,flush=True)
    checks=changes(args.root.resolve(),out)
    require(len(checks)==11,"changes incomplete")
    save(out/"review"/"extra.json",dict(ok=True,tables=16,exact_data_cells=cells,changes=checks,rp=rp))
    print("Additional checks",len(checks))

