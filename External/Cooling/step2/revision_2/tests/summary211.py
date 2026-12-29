"""Collect results only after validating source paths, the solver identity and completed checks."""
from pathlib import Path
import json, sys, hashlib, csv, gzip, math
here=Path(__file__).resolve().parents[1]
base=here.parent/"revision"
out=Path(sys.argv[1]).resolve()
kit=next((here/"kit").glob("*/checks"))
def read(p):return json.loads((out/p).read_text(encoding="utf-8-sig"))
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def put(p,v):
    with (out/p).open("x",encoding="utf8")as f:json.dump(v,f,indent=2,ensure_ascii=False,allow_nan=False)
def check(cond,reason):
    if not cond:raise ValueError(reason)
def table(p):
    with (out/p).open(encoding="utf-8-sig",newline="")as f:return list(csv.DictReader(f))
def validate():
    for k in ["old","new","baseline_hashes","package","native_checked_new","native_checked_old","arithmetic",
              "edges","joint","example","business","regression","year","independent"]:
        check(read(f"commands/{k}.json")["exit"]==0,k)
    for f in (out/"year_logs").glob("*.json"):check(not read(f)["exit"],f)
    for p,h in read("environment.json")["source"].items():check(sha(here/p)==h,p)
    for stage,n,folder in (("new",36,here/"src"),("old",24,base)):
        a=read(stage+"/checks.json")
        native=read(f"native_checked/{stage}/metadata.json")
        check(a["all_passed"] and a["passed"]==n and a["count"]==n,stage)
        check(a["entry_sha256"]==sha(folder/"cooling21.py")==native["sha256"],stage+" entry")
        check(a["C_sha256"]==sha(base/"data/C.json"),stage+" parameters")
    edges=read("edges/summary.json")
    check(edges["ok"] and edges["exact_states"] and edges["passed"]==22 and edges["rejections"]==54,"edges")
    for item in edges["results"].values():
        check(item["passed"] and item["trace_sha256"]==hashlib.sha256(gzip.decompress((out/"edges"/item["trace"]).read_bytes())).hexdigest(),"edges trace")
    ar=read("arithmetic/summary.json")
    check(ar["ok"] and ar["candidate"]==36 and ar["baseline_match"],"arithmetic")
    old=read("regression/unit.log.json")
    check(old["exit"]==0 and "Ran 23 tests" in old["stderr"],"legacy unit")
    for key in ["physics","switching","interfaces"]:
        check(read("regression/"+key+".log.json")["exit"]==0,key)
    check(len(read("regression/physics_actual.json")["results"])==18,"physics cases")
    check(len(read("regression/switch_actual.json"))==17,"switch cases")
    check(len(read("regression/interfaces_actual.json"))==16,"interface cases")
    comparison=read("year_compare.json")
    check(comparison["matched"]==12,"annual tables")
    fields=comparison["results"].values()
    check(all(v["ok"] and v["differences"]==0 and v["max_absolute_by_cell"] is None for v in fields),"baseline cells")
    audit=read("audit/summary.json")
    check(audit["ok"] and audit["annual"] and audit["steps"]==25539840 and not any(audit["branches"].values()),"annual + seasonal")
    errs=table("audit/errors.csv")
    clocks=read("joint/summary.json")
    inventory=read("business/summary.json")
    check(clocks["passed"] and not clocks["formal"],"joint")
    for folder in (edges["source"],clocks["source_sha256"],inventory["import_sha256"]):
        for p,h in folder.items():check(sha(here/p)==h,"source: "+p)
    years=[]
    for g in "BC":
        for s in ("fixed","capacity"):
            y=read(f"year/{g}/{s}/summary.json")
            check(y["hours"]==8760 and y["quarters"]==35040 and y["valid_s"]==31536000 and y["complete"],(g,s))
            check(y["actions"]=="empty" and y["cap_reentry_fraction"]==0.005,(g,s,"defaults"))
            check(all(y[k]==0 for k in ("fc_lock_sets","fc_lock_clears","fc_limited_s","fc_limited_entries","unmet_s")),(g,s,"branches"))
            for how,n in (("daily",364),("monthly",11)):
                rec=read(f"year/{g}/restarts/{s}/{how}/comparison.json")
                check(rec["ok"] and rec["restarts"]==n and rec["matched"]==35040 and rec["full_output_including_substeps_and_state"],(g,s,how))
            a=clocks[g][s]
            check(sum(a[k]["batch_state_matches"]for k in ("artifact","mixed","weather_gap"))==206,(g,s,"batch"))
            check(a["JP72"]["full_replay_match"] and a["JP72"]["windows"]==288 and a["cold_JP72"]["full_kWh"] is None,s)
            check(a["actions"]["gap"]["valid_s"]==903 and a["actions"]["gap"]["E_cool_kWh"] is None,s)
            years.append(dict(group=g,**{k:y[k] for k in ("strategy","config_hash","hours","quarters","E_cool_kWh","Q_cool_kWh",
                     "switches","protections","peak_hour_kW","out_band_s","unmet_s","fc_lock_sets","fc_limited_s")}))
    return dict(version="cooling21/2.1.1",formal=False,program=True,baseline=24,candidate=36,edges=edges["passed"],
        edge_checks=edges["checks"],expected_rejections=edges["rejections"],migrated=[23,18,17,16],
        arithmetic=ar,synthetic_year=True,annual_no_actions=True,years=years,table_rows=sum(v["rows"] for v in fields),
        numeric_cells=sum(v["numeric_cells"]for v in fields),old_fields_changed=0,annual_steps=25228800,seasonal_steps=311040,
        maximum_year_power_error=max(float(row["max_abs_P_kW"])for row in errs if row["case"].startswith(("B_","C_"))),
        business_status=inventory["inventory"]["status"],site_validation="unverified",device_validation="unverified",
        scope="candidate for offline replay only")

if __name__=="__main__":
    v=validate()
    put("summary.json",v)
    with (out/"annual.csv").open("x",newline="",encoding="utf-8-sig")as f:
        w=csv.DictWriter(f,fieldnames=list(v["years"][0]))
        w.writeheader();w.writerows(v["years"])
    names=[p for p in (out/"year").rglob("*") if p.is_file()]
    for sub in ("old","new","native_checked","arithmetic","joint","example","edges"):
        names.extend(p for p in (out/sub).rglob("*") if p.is_file() and p.suffix in (".json",".csv",".gz"))
    for sub in ("audit/errors.csv","annual.csv","summary.json","year_compare.json","regression/switch_actual.json",
                "regression/interfaces_actual.json","regression/physics_actual.json","business/events_fixed.csv","business/events_capacity.csv"):
        names.append(out/sub)
    def logical_hash(p):
        with (gzip.open if p.suffix==".gz" else open)(p,"rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
    put("tables_sha256.json",{p.relative_to(out).as_posix():logical_hash(p) for p in sorted(names)})
    print("validated",v["version"],len(names),"data files",v["business_status"])
