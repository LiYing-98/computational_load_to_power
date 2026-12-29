"""Check the JointPower/Workload input boundary, then replay explicit event inputs.

No annual business-to-power conversion is performed. With no --data the
demonstration is synthetic. External datasets require explicit provenance.
"""
from datetime import datetime, timedelta
from pathlib import Path
from zipfile import ZipFile
from collections import Counter
import csv, json, io, argparse, math
from joint211 import (need, read, parsed, save, sha, export, table, coverage, imports, exchange,
                      Config, batch, initial, VERSION, HERE, OLD)

REPO=HERE.parents[3]
BOUNDARY="site_IT_AC_input"


def inspect_inputs(out):
    """Discover possible site series in local project material, without writing upstream."""
    stats={}
    candidates=[]
    manifests=[]
    for module in ("JointPower","Workload"):
        root=REPO/module
        counts=Counter()
        if not root.is_dir():
            stats[module]={"available":False}
            continue
        def inspect_csv(name,stream):
            d=csv.DictReader(stream)
            keys=d.fieldnames or []
            matches=[s for s in keys if s.lower() in ("it_kw","it_mw","p_it_kw","it_kwh","site_it_ac_input","t_out_c")]
            if not matches and not (module=="Workload" and name.endswith("/hourly.csv")):
                return
            n=0
            start=end=None
            dur=0
            for row in d:
                n+=1
                stamp=row.get("start") or row.get("time_beijing")
                if stamp:
                    start=min(start,stamp) if start else stamp
                    end=max(end,stamp) if end else stamp
                if row.get("duration_s"):
                    try:
                        dur+=float(row["duration_s"])
                    except ValueError:
                        pass
            candidates.append(dict(path=name,fields=",".join(matches),rows=n,first=start,last_start=end,
                                   duration_sum_h=dur/3600 if dur else None,declared_boundary_column="boundary" in keys,
                                   matches_2025=bool(start and start.startswith("2025"))))
        def inspect_json(name,b):
            if b"site_IT_AC_input" in b:
                counts["json_boundary_token_hits"]+=1
            if name.endswith("/manifest.json") or name.endswith("/site.json"):
                try:
                    v=json.loads(b)
                except ValueError:
                    counts["unparsed_metadata"]+=1
                    return
                if isinstance(v,dict) and ("business_version" in v or "thermal_id" in v):
                    manifests.append(dict(path=name,**{key:v.get(key) for key in
                         ("site_id","facility_id","business_version","layout_version","start","end","timezone",
                          "thermal_id","initial","control_mode","source","evidence")}))
        for p in sorted(root.rglob("*")):
            if not p.is_file():
                continue
            counts["all_files"]+=1
            name=p.relative_to(REPO).as_posix()
            suffix=p.suffix.lower()
            counts[suffix]+=1
            if suffix==".csv":
                with p.open(encoding="utf-8-sig",newline="") as f:
                    inspect_csv(name,f)
            elif suffix in (".json",".jsonl"):
                inspect_json(name,p.read_bytes())
            elif suffix==".zip":
                with ZipFile(p) as z:
                    for sub in z.namelist():
                        k=name+"!/"+sub
                        if sub.lower().endswith(".csv"):
                            with z.open(sub) as f:
                                inspect_csv(k,io.TextIOWrapper(f,encoding="utf-8-sig",newline=""))
                            counts["contained_csv"]+=1
                        elif sub.lower().endswith((".json",".jsonl")):
                            inspect_json(k,z.read(sub))
                            counts["contained_json"]+=1
        stats[module]=dict(available=True,**counts)
    refs=["Workload/step1/reports/interface.md","Workload/step1/audit/unresolved.md",
          "Workload/step1/results/reference/hourly.csv","JointPower/step1/revision/interface.md",
          "JointPower/step1/revision/README.md"]
    docs={name:sha(REPO/name) for name in refs if (REPO/name).is_file()}
    if candidates:
        export(out/"candidates.csv",candidates)
    save(out/"manifests.json",manifests)
    hits=[z["path"] for z in candidates if z["path"].startswith("JointPower/") and z["matches_2025"]
          and ("it_" in z["fields"].lower() or "site_it_ac_input" in z["fields"].lower())]
    summary=dict(scope=stats,documentation_sha256=docs,metadata_rows=len(manifests),
                 candidate_rows=len(candidates),jointpower_2025_candidates=hits,
                 status="manual_match_required" if hits else "awaiting_jointpower_segment_inputs",
                 note="Schema and date screening only. Duplicates and archives count separately. Validate provenance manually.")
    save(out/"inventory.json",summary)
    return summary


def example(d):
    d.mkdir(parents=True)
    spec=parsed(OLD/"data/C.json")
    t=datetime.fromisoformat(spec["start"])
    when=lambda s:(t+timedelta(seconds=s)).isoformat()
    spec["end_exclusive"]=when(1800)
    spec.pop("annual_it_kWh",None)
    save(d/"model.json",spec)
    m=dict(site_id=spec["site_id"],facility_id="zone1",business_version="demo_action_01",
           layout_version="single_zone_demo",start=when(0),end=when(1800),timezone=spec["timezone"],
           weather_source="synthetic_hold",it_source="synthetic_power_event",power_version="demo_1",
           initial_source="declared_example",actions="explicit",evidence="synthetic_demonstration",
           boundary=BOUNDARY)
    save(d/"manifest.json",m)
    site=dict(site_id=m["site_id"],facility_id=m["facility_id"],timezone=m["timezone"],formal=False,
              thermal_id=spec["case_id"],conditioned_zones=1,it_heat_fraction=1,weather_source=m["weather_source"],
              layout_version=m["layout_version"])
    save(d/"site.json",site)
    save(d/"initial.json",dict(site_id=m["site_id"],thermal_id=site["thermal_id"],start=m["start"],
                               T_C=24.,Q_prev_kW=143.32315,mode="FC",started=True))
    export(d/"it.csv",[dict(start=when(a),duration_s=b-a,it_kW=p,it_kWh=p*(b-a)/3600,site_id=m["site_id"],
                        business_version=m["business_version"],power_version=m["power_version"],
                        evidence=m["it_source"],boundary=m["boundary"])
                        for a,b,p in [(0,777,150),(777,1800,614)]])
    export(d/"weather.csv",[dict(start=when(a),duration_s=b-a,T_out_C=to,solar_W_m2=0,
                             source=m["weather_source"],site_id=m["site_id"])
                            for a,b,to in [(0,1110,14.99),(1110,1800,16)]])
    export(d/"actions.csv",[dict(start=when(791),duration_s=114,control_mode="B",cap_kW=15,
                                  available_kW=750,site_id=m["site_id"])])


def split_it(records, origin, interval_s=900):
    """Keep IT input edges. Extra 15-minute cuts are reporting edges only."""
    for row in records:
        left=datetime.fromisoformat(row["start"])
        right=left+timedelta(seconds=float(row["duration_s"]))
        need(left<right,"empty IT segment")
        p=float(row["it_kW"]) if row["it_kW"]!="" else None
        if row.get("it_kWh"):
            need(p is not None and abs(float(row["it_kWh"])-p*float(row["duration_s"])/3600)<=1e-6,
                 "input electrical integral")
        while left<right:
            following=origin+timedelta(seconds=interval_s*(int((left-origin).total_seconds()//interval_s)+1))
            end=min(right,following)
            span=(end-left).total_seconds()
            yield dict(row,start=left.isoformat(),duration_s=span,it_kWh=None if p is None else p*span/3600)
            left=end


def replay(d,policy,out):
    manifest=parsed(d/"manifest.json")
    spec=parsed(d/"model.json")
    site=parsed(d/"site.json")
    seed=parsed(d/"initial.json")
    c=Config(spec,policy)
    for k in ("site_id","facility_id","layout_version","business_version","power_version","weather_source",
              "it_source","initial_source","evidence","timezone","boundary"):
        need(isinstance(manifest[k],str) and manifest[k].strip(),"metadata "+k)
    for key in ("facility_id","layout_version","site_id","weather_source","timezone"):
        need(site[key]==manifest[key],"site "+key)
    need(manifest["boundary"]==BOUNDARY and manifest["timezone"]==c.offset and
         spec["start"]==manifest["start"]==seed["start"] and spec["end_exclusive"]==manifest["end"],
         "site/clock or input scope")
    need(seed["site_id"]==c.site and seed["thermal_id"]==c.case and "initial" not in site,"seed scope")
    need(set(seed)=={"start","thermal_id","site_id","T_C","Q_prev_kW","mode","started"},
         "initial state expected, not checkpoint")
    initial_state=initial(c,seed["start"],seed["T_C"],seed["Q_prev_kW"],seed["mode"],seed["started"])
    it=table(d/"it.csv")
    weather=table(d/"weather.csv")
    need(manifest["actions"] in ("explicit","none") and
         (d/"actions.csv").exists()==(manifest["actions"]=="explicit"),"missing or ignored actions")
    actions=table(d/"actions.csv") if manifest["actions"]=="explicit" else []
    need(it and weather and (actions or manifest["actions"]=="none"),"empty data source")
    for a in actions:
        need(set(a)<=set(("start","duration_s","site_id","control_mode","cap_kW","available_kW","set_C")),
             "unknown action field")
    for rows in (it,weather,actions):
        need(all(x["site_id"]==c.site for x in rows),"segment site mismatch")
    need(all(x["business_version"]==manifest["business_version"] and x["power_version"]==manifest["power_version"]
             and x["boundary"]==BOUNDARY and x["evidence"]==manifest["it_source"] for x in it),"IT provenance")
    need(all(x["source"]==manifest["weather_source"] for x in weather),"weather provenance")
    end=datetime.fromisoformat(manifest["end"])
    begin=c.t0
    need(begin.minute%15==0 and begin.second==begin.microsecond==0,"report origin must be on a quarter-hour")
    duration=(end-begin).total_seconds()
    need(duration>0,"time range")
    rows=[]
    with (out/("events_"+policy+".csv")).open("x",encoding="utf-8",newline="") as stream:
        for i,(y,s) in enumerate(batch(site,weather,list(split_it(it,begin)),c,manifest["end"],actions=actions,
                                      state=initial_state)):
            y=dict(y,psd_cooling_kW=exchange(y),state_sha=s["checksum"] if s else None)
            if not i:
                writer=csv.DictWriter(stream,fieldnames=list(y))
                writer.writeheader()
            writer.writerow(y)
            rows.append(y)
    need(abs(math.fsum(y["duration_s"] for y in rows)-duration)<1e-6,"clock coverage")
    summary=coverage(rows,duration)
    summary.update(config_uid=c.uid,case_id=c.case,strategy=policy,segments=len(rows),raw_IT=len(it),
                   raw_weather=len(weather),raw_actions=len(actions),
                   calendar_year=(begin.month,begin.day,begin.hour,begin.minute)==(1,1,0,0)
                       and end==begin.replace(year=begin.year+1),
                   need_source_review=True,manifest=manifest,initial=seed)
    return summary


def main(args):
    out=args.out.resolve()
    need(out.is_relative_to(HERE),"choose fresh output under revision_2")
    out.mkdir(parents=True)
    data=args.data.resolve() if args.data else out/"example"
    if not args.data:
        inventory=inspect_inputs(out)
        example(data)
    else:
        inventory=None
    inputs=["manifest.json","site.json","model.json","initial.json","it.csv","weather.csv"]
    if (data/"actions.csv").exists():
        inputs.append("actions.csv")
    summary=dict(version=VERSION,formal=False,import_sha256=imports(),test_sha256=sha(Path(__file__)),
                 supplied_input=bool(args.data),source_sha256={k:sha(data/k) for k in inputs},
                 inventory=inventory,validation_scope="numerical replay, provenance requires manual checking")
    for policy in ("fixed","capacity"):
        summary[policy]=replay(data,policy,out)
    save(out/"summary.json",summary)
    print("local input scan",inventory and inventory["status"],"requested_s",summary["fixed"]["requested_s"],
          "valid_s",summary["fixed"]["valid_s"],"first gap",summary["fixed"]["first_gap"])


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--data",type=Path,help="directory of matched event records; omit for synthetic demonstration")
    p.add_argument("--out",type=Path,required=True)
    main(p.parse_args())
