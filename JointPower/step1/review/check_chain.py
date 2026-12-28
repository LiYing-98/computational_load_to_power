"""Independent post-run review of the fixed JointPower day; standard library only.

No imports from prediction or acceptance code. Use the archived per-call files,
not the original machine's absolute paths. The receipt tests reproducible
numerical and documentary consistency, not field accuracy or authenticity.
"""
import argparse
from collections import Counter
import csv
from datetime import datetime, timedelta
import hashlib
import json
from math import fsum, isfinite
from pathlib import Path
import traceback

STEP = Path(__file__).resolve().parents[1]
DATA = STEP / "sources/execution/JointPower_step1/data"
TIME = [(datetime.fromisoformat("2026-01-01T00:00:00+08:00") +
         timedelta(minutes=15*i)).isoformat() for i in range(96)]
CASES = "E1 E2 E3 E4 E5L E5H E6".split()
PARTS = "infer_gpu infer_cpu infer_residual infer train_gpu train_cp train_rp idle train server shared it cooling other_aux supply_loss center".split()
LEAVES = [k for k in PARTS if k not in ("infer", "train", "server", "it", "center")]
WARN = ["UNASSIGNED_INVENTORY"]
COUNTS = Counter()
MAX_ERROR = {}
SOURCES = {}
WHERE = ""


def ensure(test, message):
    if not test:
        raise ValueError(f"{WHERE}: {message}")
    COUNTS["checks"] += 1


def verify(row, **want):
    for key, value in want.items():
        if key not in row:
            raise KeyError(f"{WHERE}: {key}")
        got = row[key]
        if type(value) in (int, float):
            delta = abs(float(got)-value)
            ok = isfinite(delta) and delta <= 1e-9 and type(got) is not bool
            MAX_ERROR[key] = max(MAX_ERROR.get(key, 0), delta)
        else:
            ok = got == value
        ensure(ok, f"{key}: {got!r} vs {value!r}")


def js(p):
    return json.loads(p.read_bytes())


def lines(p):
    return [json.loads(t) for t in p.read_text(encoding="utf-8-sig").splitlines()]


def table(p, n=None):
    with p.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f, strict=True))
    ensure(n is None or len(rows) == n, f"{p.name}: {len(rows)} rows")
    return rows


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def hashes(base, mapping):
    ensure(mapping, "empty manifest")
    for name, digest in mapping.items():
        path = (base / name).resolve()
        ensure(path.is_relative_to(base.resolve()) and sha(path) == digest, f"SHA-256 mismatch {name}")
        COUNTS["file_checks"] += 1


def source(mapping, prefix=""):
    for name, digest in mapping.items():
        key = prefix + name
        ensure(SOURCES.setdefault(key, digest) == digest, f"source digest drift: {key}")


def infer(base, name, ws, meta):
    global WHERE
    log = js(base/"call.json")
    verify(log, module="cluster/step1", exit_code=0, mode="grid_snapshot")
    ensure("45aa89f4" in log["version"], "cluster release")
    hashes(base, log["files_sha256"])
    hashes(DATA, log["input_sha256"])
    source(log["source_sha256"], "cluster/step1/src/")
    requests = lines(base/"requests.jsonl")
    results = lines(base/"responses.jsonl")
    out = js(base/"stdout.json")
    calls = table(base/"instances.csv", 13*96)
    grid = {(x["ref_id"], float(x["rho"])): x for x in table(DATA/"profile_grid.csv")}
    demand = table(DATA/"demand.csv", 96)
    layout = js(DATA/"layout.json")
    for i, (ask, got, proj, w, dem) in enumerate(zip(requests, results, out, ws, demand, strict=True)):
        WHERE = f"{name} infer {i}"
        for item in (ask, got):
            verify(item, site="planning_site", series=name, case_id=f"{name}_{i:02d}",
                   mode="grid_snapshot", boundary="AC_input", slot=i, start=TIME[i], duration_s=900)
        verify(got, status="scenario", formal=False, hosts=100, cards=800, instances=290,
               run_cards=620, bare_cards=40, resident_cards=110, inactive_cards=30,
               shared_kW=None, it_kW=None, missing=[], reason="")
        verify(ask, shared_W=None)
        verify(dem, slot=i, start=TIME[i], duration_s=900)
        groups = []
        idle = cpu = residual = 0
        service = Counter()
        for group, template in zip(ask["groups"], layout["groups"], strict=True):
            ensure({k:v for k,v in group.items() if k!="gpu"} ==
                   {k:v for k,v in template.items() if k!="gpu"}, "layout")
            n = group["n"]
            cpu += n * group["ng"]["C_W"]
            residual += n * group["ng"]["R_W"]
            for g, original in zip(group["gpu"], template["gpu"], strict=True):
                if g["kind"] == "run":
                    rho = float(dem[g["service"]])
                    ensure(g == dict(original, rho=rho), "rho or group mapping")
                    service[g["service"]] += n
                    groups.append((group["id"], n, g))
                else:
                    ensure(g == original, "nonrunning GPU")
                    idle += n*len(g["ids"])*g["per_card_W"]
        ensure(service == dict(A=80, B=30, C=60, D=120), "per-service instance counts")
        run = []
        for (gid, n, g), call, record in zip(groups, got["calls"], calls[13*i:13*(i+1)], strict=True):
            p = grid[g["ref_id"], g["rho"]]
            expected = dict(group_id=gid, service=g["service"], instances=n, ref_id=g["ref_id"],
                            rho=g["rho"], reference_W=float(p["reference_W"]), k=float(p["k"]),
                            G_group_W=float(p["G_group_W"]), support_status=p["support_status"],
                            prediction_key=p["prediction_key"], reason="")
            verify(call, **expected, ids=g["ids"], formal=False, measured_W_input=False,
                   source_sha256=meta["profile_grid.csv"], mode="grid_snapshot")
            verify(record, **expected, site="planning_site", slot=i, start=TIME[i], series=name)
            run.append(n * float(p["G_group_W"]))
        gpu = fsum(run)+idle
        verify(got, run_W=fsum(run), idle_W=idle, C_W=cpu, R_W=residual, G_W=gpu,
               B_W=cpu+residual, server_kW=(gpu+cpu+residual)/1000)
        for row in (proj,w):
            verify(row, slot=i, start=TIME[i], infer_run_kW=fsum(run)/1000,
                   infer_nonrun_kW=idle/1000, infer_gpu_kW=gpu/1000, infer_cpu_kW=cpu/1000,
                   infer_residual_kW=residual/1000, infer_kW=(gpu+cpu+residual)/1000)
    COUNTS["infer_group_calls"] += len(calls)


def train(base, case, ws, meta):
    global WHERE
    name = case["case_id"]
    req, ans, log, cov = [js(base/p) for p in ("request.json","stdout.json","call.json","coverage.json")]
    verify(log, case_id=name, exit_code=0, source_sha256=meta[case["train_json"]],
           states_sha256=meta["train_states.csv"], schedule=case["state_schedule"])
    ensure(sha(base/"request.json")==log["source_sha256"], "wrong job file")
    source(log["runtime_sha256"])
    hashes(base, log["outputs_sha256"])
    hashes(base, cov["files_sha256"])
    for r in (log,ans):
        verify(r, status="scenario", warning_codes=WARN, program_version="Step7/revision-1",
               parameter_version="Step7/eb61b7c2")
    verify(ans, approved=False, verified=False, normal_completion=None)
    verify(req, op="series", platform="Kestrel_EPYC9554x2_H100x4", start_s=0, end_s=86400,
           midnight_date="2026-01-01", utc_offset_min=480, grid_s=900,
           inventory=[f"T{x:02d}" for x in range(1,9)])
    schedules = {"S1":28800, "L1":32400, "S2":43200, "L2":45900}
    if name=="E4":
        schedules.update(S2=7200,L2=9900)
    rp = 200 if name=="E6" else 0
    # Historical F and C1 values, Training/step7/revision/results/configuration.csv.
    ref = {"SD-04":(4*538.199172616534, 241.561901349092),
           "LoRA-04":(4*578.391277794392, 260.29702855576187)}
    jobs = {j["job"]:j for j in req["jobs"]}
    ensure(jobs.keys()==schedules.keys() and len(ans["jobs"])==4, "job keys")
    for detail in ans["jobs"]:
        j = detail["input"]["job"]
        t = schedules[j]
        verify(jobs[j], configuration="SD-04" if j.startswith("S") else "LoRA-04",
               start_s=t,end_s=t+7200, gpu_mode="F",cpu_mode="C1")
        verify(jobs[j]["scenario"], model="M0", Rp_W=rp, cpu_domain="RAPL_top0+2_proxy")
        verify(detail, input=jobs[j], hosts_per_job=4, effective_gpu="F", effective_cpu="C1",
               known_job_s=7200, scenario_job_s=7200)
        verify(detail["gpu_limit"],mode="off",covered_s=7200,missing_s=0)
    def expand(rows):
        result = {}
        for row in rows:
            a,b = int(row["start_s"]),int(row["end_s"])
            ensure(0<=a<b<=86400 and a%900==b%900==0, "training event boundaries")
            for s in range(a//900,b//900):
                key = s,row["host"]
                ensure(key not in result, f"duplicate host {key}")
                result[key] = row
        return result
    dep = expand(req["deployments"])
    raw = expand(table(base/"raw/hosts.csv"))
    states = expand([r for r in table(DATA/"train_states.csv") if r["schedule"]==case["state_schedule"]])
    inventory = {(int(v["slot"]),v["host"]):v for v in table(base/"inventory.csv",768)}
    ensure(dep.keys()==raw.keys() and len(dep)==128 and len(states)==768, "training host time")
    energy = []
    for s,(w,q,proj) in enumerate(zip(ws,table(base/"raw/q15.csv",96),table(base/"windows.csv",96),strict=True)):
        WHERE = f"{name} train {s}"
        gpu = cp = n = 0
        for h in req["inventory"]:
            key = s,h
            st, node = states[key],inventory[key]
            item = dep.get(key)
            j = item["job"] if item else ""
            state = "active" if item else "off"
            verify(st, state=state, job=j)
            watts=0
            if item:
                t=schedules[j]
                ensure((int(h[1:])<=4)==j.startswith("S"), "machine set")
                verify(item, start_s=t,end_s=t+7200,state="active",exclusive=True,active=[0,1,2,3])
                cfg = jobs[j]["configuration"]
                g,c=ref[cfg]
                watts=g+c+rp
                verify(raw[key], case_id=name, job=j, configuration=cfg, active_slots="0|1|2|3",
                       exclusive="true", active_cards=4, gpu_branch="F", cpu_branch="C1",
                       G_W=g,Cp_W=c,K_W=g+c,Rp_W=rp,N_W=watts,reason="")
                gpu+=g
                cp+=c
                n+=1
            verify(node, case_id=name,site="planning_site",state=state,job=j,deployment=j,
                   duration_s=900,start=TIME[s],node_kW=watts/1000,reason="")
        power=(gpu+cp+n*rp)/1000
        energy.append(power/4)
        verify(q,case_id=name,local_start=TIME[s],expected_node_s=n*900,scenario_node_s=n*900,
               unknown_inventory_node_s=(8-n)*900, scenario_avg_W=power*1000,
               scenario_inventory_kWh=power/4 if n==8 else "", scenario_plan_kWh=power/4)
        for r in (proj,w):
            verify(r, slot=s, start=TIME[s], active_train_hosts=n, off_train_hosts=8-n,
                   train_gpu_kW=gpu/1000,train_cp_kW=cp/1000,train_rp_kW=n*rp/1000,
                   train_kW=power, idle_kW=0,train_inventory_coverage=1,train_reason="")
    verify(ans["summary"],scenario_inventory_kWh=None,scenario_plan_kWh=fsum(energy),
           unassigned_node_s=576000,scenario_node_s=115200,reason=WARN[0])
    verify(cov,warning_codes=WARN,raw_scenario_inventory_kWh=None,inventory_coverage=1,
           joint_host_hours=dict(active=32,off=160,idle=0,unknown=0),joint_inventory_kWh=fsum(energy))
    COUNTS["inventory_rows"] += len(inventory)
    COUNTS["train_active_host_quarters"] += len(dep)


def facility(base, case, ws, meta):
    global WHERE
    name=case["case_id"]
    proc, log, thermal, it_req, cool, aux, supply, psd, projection = [
        js(base/("auxiliary.json" if key=="aux" and (base/"auxiliary.json").is_file() else key+".json")) for key in ("process","calls","thermal","request","cooling","aux",
                                          "psd_input","psd","projection")]
    verify(proc,exit_code=0)
    verify(it_req,case=case,site=meta["site"],source_weather_sha256=meta["input_sha256"]["weather.csv"])
    verify(log,result_sha256=sha(base/"projection.json"))
    source(log["sources"])
    versions = [("IT","1.0.1",{"scenario":96}),("Cooling","1.0.2","ok"),
                ("Auxiliary","1.0.0","complete"),("PSD","1.0.0","complete")]
    for entry,(module,version,status) in zip(log["calls"],versions,strict=True):
        verify(entry,module=module,version=version,status=status,returned=True)
        hashes(base, entry["inputs"])
        hashes(base, entry["outputs"])
    verify(thermal["clock"],site="planning_site",series=name,start=TIME[0],duration_s=86400)
    verify(thermal,mode="A",formal=False)
    verify(thermal["config"]["control"],initial_C=24,normal_target_C=24,q_initial="balanced",
           dt_s=5,ramp_kWth_s=30)
    verify(thermal["config"]["plant"],available_cooling_kW=800,part_load_factor=1,auxiliary_included=True)
    verify(cool["summary"],status="ok",valid_s=86400,first_stop_s=None,complete=True,formal=False,
           first_ramp_limit_s=None,first_capacity_limit_s=None,first_out_of_band_s=None)
    verify(aux["summary"],other_aux_kWh=96,status="complete")
    verify(supply,eta_IT=.95,eta_nonIT=.98)
    hosts = int(case["infer_hosts"])+int(case["train_hosts"])
    blocks = (hosts+31)//32
    loads=[]
    end=24
    def column(k):
        return fsum(float(w[k]) for w in ws)/4
    for i,(w,server,it,met,wx,ch,a,loads_in,p,proj) in enumerate(zip(ws,
            table(base/"server.csv"),table(base/"it.csv"),table(DATA/"weather.csv"),
            table(base/"weather.csv"),cool["windows"],aux["rows"],supply["rows"],psd["rows"],
            projection, strict=True)):
        WHERE=f"{name} facility {i}"
        stamp=TIME[i]
        s=float(w["infer_kW"])+float(w["train_kW"])
        shared=blocks*2.85866
        I=s+shared
        for r in (server,it):
            verify(r,server_kW=s,slot=i,start=stamp,site="planning_site",scope_id="planning_site",
                   hosts=hosts,series=name,spatial_level="site",boundary="AC_input",server_status="scenario")
        trace=json.loads(it["external_trace"])
        verify(trace["profile"],id="demo32",hosts=hosts,hosts_per_block=32,blocks=blocks)
        for item,(key,n,unit) in zip(trace["items"],[("network",2,1063.73),("storage",1,662),
                                                          ("rack_it",2,34.6)],strict=True):
            kw=n*blocks*unit/1000
            verify(item,group=key,count=n*blocks,unit_W=unit,kW=kw,extra_optics_W=0)
            for row in (it,w):
                verify(row,**{key+"_kW":kw})
        verify(it,it_kW=I,shared_kW=shared,shared_status="scenario",combined_it_status="scenario",
               external_formal="false")
        tout=float(met["T_out_C"])+float(case["dT_C"])
        solar=float(met["solar_W_m2"])
        verify(wx,start=stamp,site="planning_site",series=name,T_out_C=tout,solar_W_m2=solar)
        heat=dict(it=I,env=.85*(tout-24),air=.335*(tout-24),solar=.02*solar,light=3,other=1)
        q=fsum(heat.values())
        ensure(0<q<800 and (not loads or abs(q-loads[-1])<150), "balance assumptions not met")
        loads.append(q)
        cop=132/(tout-2)
        C=q/cop
        heat.update(load=q,cool=q,short=0)
        verify(ch,mode="A",site="planning_site",series=name,slot=i,start=stamp,duration_s=900,
               T_start_C=end,T_min_C=24,T_max_C=24,T_end_C=24,substeps=180,in_band=True,
               heat_deficit=False,forced_jump=False,ramp_limited=False,capacity_limited=False,
               it_kW=I,P_cool_kW=C,E_cool_kWh=C/4,P_pair_kW=I+C,Q_last_kWth=q,cop=cop,
               **{"Q_"+k+"_kWhth":v/4 for k,v in heat.items()})
        end=ch["T_end_C"]
        verify(a,start=stamp,duration_s=900,status="complete",other_aux_kW=4,other_aux_kWh=1)
        center=I/.95+(C+4)/.98
        loss=center-I-C-4
        for r in (loads_in,p):
            verify(r,start=stamp,duration_s=900,it_kW=I,cooling_kW=C,other_aux_kW=4)
        verify(p,status="complete",missing_fields=[],center_kW=center,center_kWh=center/4,
               supply_loss_kW=loss,it_supply_loss_kW=I/19,cooling_supply_loss_kW=C/49,aux_supply_loss_kW=4/49)
        for r in (w,proj):
            verify(r,start=stamp,T_out_C=tout,solar_W_m2=solar,it_kW=I,shared_kW=shared,shared_blocks=blocks,
                   cooling_kW=C,other_aux_kW=4,center_kW=center,supply_loss_kW=loss,substeps=180,
                   cooling_valid_s=900,psd_status="complete",auxiliary_status="complete",cooling_status="scenario",
                   T_start_C=24,T_end_C=24,cop=cop,**{"Q_"+k+"_kWth":v for k,v in heat.items()})
        verify(w,status="scenario",valid_s=900,server_kW=s,hosts=hosts,center_kWh=center/4,
               reason="",in_band="True",ramp_limited="False",capacity_limited="False",heat_deficit="False",
               evidence="synthetic_scenario",series=name)
        verify(w,center_kW=fsum(float(w[k+"_kW"]) for k in LEAVES))
    verify(psd["summary"],status="complete",complete_windows=96,center_kWh=column("center_kW"),
           supply_loss_kWh=column("supply_loss_kW"))
    verify(cool["summary"],E_cool_kWh=column("cooling_kW"))
    COUNTS["thermal_joins"]+=95
    COUNTS["reported_5s_steps"]+=96*180
    return {"min_heat_kWth":min(loads),"max_heat_kWth":max(loads),
            "largest_jump_kWth":max(abs(a-b) for a,b in zip(loads,loads[1:])),"blocks":blocks}


def stats(v):
    high=max(v)
    peaks=[TIME[i] for i,x in enumerate(v) if abs(high-x)<=1e-8]
    mean=fsum(v)/96
    return dict(kWh=fsum(v)/4,known_kWh=fsum(v)/4,peak_kW=high,min_kW=min(v),mean_kW=mean,
                peak_count=len(peaks),peak_starts="|".join(peaks),peak_start=peaks[0],
                range_kW=high-min(v),load_factor=mean/high if high else "",valid_s=86400,missing_s=0)


def indicators(path, records, report):
    global WHERE
    coverage={(r["case_id"],r["quantity"]):r for r in table(path/"coverage.csv",112)}
    peaks=table(path/"peaks.csv")
    daily={r["case_id"]:r for r in table(path/"daily.csv",7)}
    curves={}
    for name,ws in records.items():
        WHERE=f"{name} daily"
        d=daily[name]
        curves[name]={k:[float(w[k+"_kW"]) for w in ws] for k in PARTS}
        for k,v in curves[name].items():
            a=stats(v)
            verify(coverage[name,k],**a)
            verify(d,**{k+"_kWh":a["kWh"]})
            if k=="center":
                verify(d,**{f:v for f,v in a.items() if f!="kWh"})
        pue=fsum(curves[name]["center"])/fsum(curves[name]["it"])
        verify(d,status="scenario",pue=pue,temperature_in_band_s=86400,temperature_known_s=86400,
               active_host_h=0 if name=="E1" else 32)
        group=[p for p in peaks if p["case_id"]==name]
        ensure([p["start"] for p in group]==d["peak_starts"].split("|"),"tied peaks")
        for peak in group:
            w=ws[int(peak["slot"])]
            verify(peak,**w,**{"frac_"+k:float(w[k+"_kW"])/float(w["center_kW"]) for k in LEAVES})
        report[name].update(center_kWh=float(d["center_kWh"]),peak_kW=float(d["peak_kW"]),
                            peak_start=d["peak_start"],pue=pue,train_kWh=float(d["train_kWh"]))
    ensure(len(peaks)==sum(int(v["peak_count"]) for v in daily.values()),"peak row count")
    base=curves["E3"]
    for tag,r in (("fixed",1.3),("matched",report["E3"]["pue"])):
        curves["E7_"+tag]={"it":base["it"],"center":[v*r for v in base["it"]]}
    for i,w in enumerate(table(path/"pue.csv",96)):
        verify(w,slot=i,start=TIME[i],it_kW=base["it"][i],center_kW=base["center"][i],
               fixed_kW=curves["E7_fixed"]["center"][i],matched_kW=curves["E7_matched"]["center"][i])
    delta=table(path/"deltas.csv",672)
    differences={r["comparison"]:r for r in table(path/"differences.csv",7)}
    comparisons={}
    for name in ["E3","E4","E5L","E5H","E6","E7_fixed","E7_matched"]:
        WHERE=f"{name} compare"
        ref="E1" if name=="E3" else "E3"
        a,b=curves[name],curves[ref]
        r=differences[name]
        new,old=stats(a["center"]),stats(b["center"])
        shifts={k:[x-y for x,y in zip(a[k],b[k])] for k in a}
        diff=shifts["center"]
        i=TIME.index(old["peak_start"])
        j=TIME.index(new["peak_start"])
        top=max(range(96),key=lambda t:abs(diff[t]))
        fields=dict(energy_kWh=new["kWh"],base_kWh=old["kWh"],peak_kW=new["peak_kW"],base_peak_kW=old["peak_kW"],
                    delta_kWh=fsum(diff)/4,delta_peak_kW=max(a["center"])-max(b["center"]),
                    relative_energy=fsum(diff)/fsum(b["center"]),relative_peak=max(a["center"])/max(b["center"])-1,
                    peak_starts=new["peak_starts"],base_peak_starts=old["peak_starts"],
                    peak_start=TIME[j],base_peak_start=TIME[i],shift_min=15*(j-i),
                    delta_at_base_peak_kW=diff[i],delta_at_new_peak_kW=diff[j],max_abs_kW=abs(diff[top]),
                    signed_at_max_abs_kW=diff[top],max_abs_start=TIME[top],mean_abs_kW=fsum(map(abs,diff))/96,
                    min_change_kW=min(diff),max_change_kW=max(diff))
        verify(r,baseline=ref,**fields,
               **{"delta_"+k+"_kWh":fsum(shifts[k])/4 if k in shifts else "" for k in PARTS[:-1]})
        rows=[z for z in delta if z["comparison"]==name]
        ensure(len(rows)==96,"delta count")
        for t,z in enumerate(rows):
            verify(z,slot=t,start=TIME[t],baseline=ref,case_kW=a["center"][t],base_kW=b["center"][t],
                   relative_center=diff[t]/b["center"][t],
                   **{"delta_"+k+"_kW":shifts[k][t] if k in shifts else "" for k in PARTS})
        comparisons[name]=fields
    return comparisons


def review(path):
    global WHERE
    WHERE=path.name
    cert=js(path/"completed.json")
    meta=js(path/"preflight.json")
    verify(cert,exit_code=0,rows=672)
    verify(meta,preflight="ok",site=js(DATA/"site.json"),cases=table(DATA/"cases.csv",7))
    hashes(DATA,meta["input_sha256"])
    hashes(STEP,meta["source"])
    files=cert["sha256"]
    ensure(set(files)=={p.relative_to(path).as_posix() for p in path.rglob("*") if p.is_file()
                        and p!=path/"completed.json"}, "batch contents")
    hashes(path,files)
    records={k:[] for k in CASES}
    report={}
    for w,e in zip(table(path/"windows.csv",672),table(path/"evidence.csv",672),strict=True):
        verify(e,**w)
        group=records[w["case_id"]]
        verify(e,slot=len(group),start=TIME[len(group)],duration_s=900)
        group.append(e)
    ensure([x["case_id"] for x in meta["cases"]]==CASES,"case order")
    for case in meta["cases"]:
        name=case["case_id"]
        WHERE=f"{path.name} {name}"
        ws=records[name]
        base=path/"calls"/name
        verify(case,infer_hosts=0 if name=="E2" else 100,train_hosts=0 if name=="E1" else 8,
               dT_C={"E5H":3,"E5L":-3}.get(name,0))
        if name!="E2":
            infer(base/"infer",name,ws,meta["input_sha256"])
        else:
            for w in ws:
                verify(w,infer_gpu_kW=0,infer_cpu_kW=0,infer_residual_kW=0,infer_kW=0)
        if name!="E1":
            train(base/"train",case,ws,meta["input_sha256"])
        else:
            for w in ws:
                verify(w,train_gpu_kW=0,train_cp_kW=0,train_rp_kW=0,train_kW=0,active_train_hosts=0)
        report[name]=facility(base/"facility",case,ws,meta)
    comparisons=indicators(path,records,report)
    return dict(cases=report,comparisons=comparisons,manifest_sha256=sha(path/"completed.json"),
                files=len(files),start=meta["started"],pid=meta["pid"])


def check(a,b):
    global WHERE
    ensure(a!=b and not a.samefile(b),"same run directory")
    one,two=review(a),review(b)
    WHERE="repeat"
    ensure(one["start"]!=two["start"] and one["pid"]!=two["pid"],"distinct execution evidence")
    ensure(one["cases"]==two["cases"] and one["comparisons"]==two["comparisons"],"summary drift")
    x,y=js(a/"completed.json")["sha256"],js(b/"completed.json")["sha256"]
    ensure(x.keys()==y.keys(),"different output manifests")
    diffs=[p for p in x if x[p]!=y[p]]
    # Paths, process identifiers, timestamps and their chained digests change by design.
    ensure(all(Path(p).name in ("call.json","calls.json","preflight.json","coverage.json","process.json")
               for p in diffs),"raw or tabulated output drift")
    local=STEP/"upstream"
    checked={k:v for k,v in SOURCES.items() if (local/k).is_file()}
    if checked:
        hashes(local,checked)
    return dict(ok=True,scope="固定合成日两批独立文件复算。非现场精度或文件来源真实性鉴定。",
                bounds="热状态按归档刻钟边界和每窗 180 个步数核对。未归档每个 5 秒状态，未独立重演控制器。",
                tolerance=1e-9,peak_tie_kW=1e-8,counts=dict(COUNTS),
                runs=[{k:v for k,v in r.items() if k not in ("cases","comparisons")} for r in (one,two)],
                identical_outputs=len(x)-len(diffs),varying_receipts=len(diffs),
                recorded_source_digests=len(SOURCES),optional_local_sources_verified=len(checked),
                max_numeric_residual=max(MAX_ERROR.values()),largest_residuals=dict(sorted(
                    MAX_ERROR.items(),key=lambda p:-p[1])[:10]),cases=one["cases"],comparisons=one["comparisons"],
                caveats=["E7 并列峰时差按最早窗计算，含 E3 的 13:15。",
                         "训练原始库存电量空。联合层补入明确断电后全覆盖。仍缺同站交流实测验证。"])


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    for k in ("first","repeat","out"):
        cli.add_argument("--"+k,required=True,type=Path)
    args=cli.parse_args()
    try:
        result=check(args.first.resolve(),args.repeat.resolve())
    except Exception:
        result=dict(ok=False,at=WHERE,counts=dict(COUNTS),problem=traceback.format_exc())
    with args.out.open("x",encoding="utf-8") as f:
        json.dump(result,f,allow_nan=False,ensure_ascii=False,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k in ("ok","counts","problem","max_numeric_residual")}))
    raise SystemExit(0 if result["ok"] else 1)

