"""Detached 1.1 mixed replay and matched 1.2 group decomposition. Python standard library only."""
import argparse
import csv
from datetime import datetime,timedelta
from hashlib import sha256
import io
import json
import math
from pathlib import Path

N = Path(__file__).resolve().parents[1]
OLD = N.parent/"revision_1_1"
SOURCE = "results/new_A/mixed/"
FILES = (SOURCE+"segments.csv", SOURCE+"inference_trace.csv", SOURCE+"summary.json",
         "cases/mixed/business/inference_slots.csv","cases/mixed/site/site.json")
COMPONENTS = ("infer_gpu","infer_cpu","infer_residual","train_gpu","train_cp","train_rp","nonrun_gpu","idle")
BRANCH = ("server","shared","it","cooling","other_aux","supply_loss","center")
ALIAS = dict(train_cp="train_cpu",train_rp="train_residual",nonrun_gpu="bare",idle="whole",
             other_aux="aux",supply_loss="loss")
METHODS = dict(zero="zero_proxy",low="low_proxy",interior="direct",
               high="high_endpoint_interpolation",full="reference_anchor")


def read(path):
    return json.loads(path.read_text("utf-8-sig"))


def table(path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))


def encode(rows):
    if isinstance(rows,dict):
        return (json.dumps(rows,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode()
    text = io.StringIO(newline="")
    w = csv.DictWriter(text,fieldnames=list(rows[0]),lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return text.getvalue().encode()


def advance(t, duration):
    return (datetime.fromisoformat(t)+timedelta(seconds=duration)).isoformat()


def ensure(condition, label):
    if not condition:
        raise ValueError(label)


def freeze(out):
    pins = {}
    root = out/"source"
    root.mkdir(parents=True)
    manifest = (OLD/"SHA256SUMS.txt").read_text("utf-8-sig").splitlines()
    records = {line.split("  ",1)[1]:line.split("  ",1)[0] for line in manifest}
    for file in FILES:
        data = (OLD/file).read_bytes()
        ensure(sha256(data).hexdigest()==records[file],"old baseline drift: "+file)
        pins[file] = records[file]
        (root/Path(file).name).write_bytes(data)
    (out/"source.json").write_bytes(encode(dict(label="JointPower/step1/revision_1_1",
        files=pins,baseline_manifest=sha256((OLD/"SHA256SUMS.txt").read_bytes()).hexdigest())))


class Auditor:
    def __init__(self):
        self.count = 0
        self.diff = {}

    def check(self,cond,label):
        self.count += 1
        ensure(cond,label)

    def compare(self,a,b,key):
        self.check(math.isfinite(a) and math.isfinite(b) and math.isclose(a,b,abs_tol=1e-6,rel_tol=1e-9),
                   f"{key}: {a} vs {b}")
        self.diff[key] = max(abs(a-b),self.diff.get(key,0))

    def summarize(self,rows,site):
        def energy(block,k):
            return math.fsum(x[k]*x["seconds"] for x in block)/3600
        for row in rows:
            self.compare(row["server"],math.fsum(row[k] for k in COMPONENTS),"server")
            self.compare(row["it"],row["server"]+row["shared"],"IT boundary")
            self.compare(row["center"],row["it"]/site["eta_IT"]+
                         (row["cooling"]+row["other_aux"])/site["eta_nonIT"],"upstream")
            self.compare(row["center"],row["it"]+row["cooling"]+row["other_aux"]+row["supply_loss"],"balance")
        seconds = sum(x["seconds"] for x in rows)
        summary = dict(duration_s=seconds,valid_s=seconds,missing_s=0,thermal_segments=len(rows),formal=False)
        summary.update({k+"_kWh":energy(rows,k) for k in COMPONENTS+BRANCH})
        summary["known_center_kWh"] = summary["center_kWh"]
        summary["pue"] = summary["center_kWh"]/summary["it_kWh"]
        windows = []
        for period,name,col,starts in [(900,"15min","window_count","peak_starts"),
                                        (3600,"hour","hour_count","hour_peak_starts")]:
            cursor = rows[0]["start"]
            means = {}
            for i in range(0,seconds,period):
                end = advance(cursor,period)
                block = [r for r in rows if cursor<=r["start"]<end]
                self.check(sum(z["seconds"] for z in block)==period and block[-1]["end"]==end,"window continuity")
                means[cursor]=energy(block,"center")*3600/period
                windows.append(dict(window=name,start=cursor,center_kWh=energy(block,"center"),
                                    center_kW=means[cursor],it_kWh=energy(block,"it")))
                cursor=end
            self.compare(sum(means.values())*period/3600,summary["center_kWh"],"window energy")
            peak = summary["max_"+name+"_kW"] = summary["known_max_"+name+"_kW"] = max(means.values())
            summary[starts] = [key for key,p in means.items() if p==peak]
            summary[col] = len(means)
        summary["load_factor"] = summary["center_kWh"]*3600/seconds/summary["max_15min_kW"]
        return summary,windows

    def inference(self,trace,slots,old,new):
        ownership = {}
        for row in slots:
            ownership.setdefault(row["group_id"],{}).setdefault(row["instance_id"],[]).append(
                [row["host_id"],int(row["slot"])])
        by_key = {(r["group_id"],r["start"]):r for r in trace}
        self.check(len(by_key)==len(trace)==48,"1.1 group/time keys")
        checks = {}
        joined = {}
        for previous,now in zip(old,new,strict=True):
            old_power = []
            new_power = []
            for group,instances in ownership.items():
                calls = [z for z in now["inference"] if z["group"]==group]
                self.check(len(calls)==len(instances) and {z["instance_id"] for z in calls}==set(instances),
                           "instance count and labels")
                first = calls[0]
                key = group,first["inputs"]["start"]
                r = by_key[key]
                self.check(r["power_rule"]=="JP-rho-2/planning_continuous_v1" and
                           r["start"]<=now["start"]<now["end"]<=advance(r["start"],int(r["duration_s"])),
                           "matched interval")
                rho = float(r["rho_exec"])
                self.check(len(calls)==int(r["instances"]),"source instances")
                old_power.append(float(r["group_gpu_kW"]))
                for z in calls:
                    self.check(sorted(instances[z["instance_id"]])==sorted(z["slots"]),"slots")
                    self.check(z["rho"]==rho and all(float(z["inputs"][k])==float(r[k])
                        for k in ("rho_exec","rho_batch_exec","rho_online_exec")),"execution ratio")
                    self.check(z["L"]=="L1" and z["B"]=="B3" and z["reference_version"]=="S8R2.1" and
                        z["policy_version"]=="raw_ratio_v2" and z["candidate_id"]==r["candidate_id"] and
                        z["reference_input_sha256"]==r["feature_sha256"] and z["sha256"]==r["model_sha256"],
                        "matched L1+B3 inputs and B artifact")
                    self.check(z["endpoint_override"]==(rho==1) and z["k_used"]==(1 if rho==1 else z["k_raw"]),
                               "endpoint rule")
                    self.compare(z["ref_W"],float(r["reference_W"]),"matched L1 W")
                    self.compare(z["used_W"],min(z["ref_W"]*z["k_used"],z["limit_W"]),"adopted W")
                    self.check(all(z[k]==first[k] for k in ("ref_W","k_raw","precap_W","used_W","limit_W")),
                               "homogeneous group")
                    new_power.append(z["used_W"]/1000)
                meter = tuple(first[k] for k in ("ref_W","k_raw","precap_W","used_W","limit_W"))
                self.check(checks.setdefault(key,meter)==meter,"same-time group stationarity")
                joined[key] = joined.get(key,0)+now["duration_s"]
            self.compare(math.fsum(old_power),float(previous["infer_gpu_kW"]),"old GPU by group")
            self.compare(math.fsum(new_power),now["power_kW"]["infer_gpu"],"new GPU by group")
        self.check(set(joined)==set(by_key),"matched trace domain")
        details = []
        for key,r in by_key.items():
            ref,k,pre,used,limit = checks[key]
            rho,lower,upper = (float(r[p]) for p in ("rho_exec","rho_min","rho_max"))
            band = "zero" if rho==0 else "full" if rho==1 else "low" if rho<lower else "high" if rho>upper else "interior"
            self.check(joined[key]==int(r["duration_s"]) and r["planning_method"]==METHODS[band],"1.1 routing")
            h = joined[key]*int(r["instances"])/3600
            p = float(r["planning_group_W"])
            self.compare(h*p/1000,float(r["group_gpu_kWh"]),"old groups")
            anchor = float(r["reference_W"])
            details.append(dict(group=key[0],start=key[1],ref_id=r["ref_id"],rho=rho,band=band,
                old_method=METHODS[band],old_diagnostic=r["original_support_status"],
                instance_h=h,old_ref_W=anchor,new_ref_W=ref,old_group_W_per_instance=p,
                new_k_raw=k,new_used_W=used,limit_W=limit,old_kWh=h*p/1000,new_kWh=h*used/1000,
                reference_effect_kWh=h*(ref-anchor)*(p/anchor)/1000,
                raw_effect_kWh=h*ref*(k-p/anchor)/1000,endpoint_effect_kWh=h*(pre-ref*k)/1000,
                limit_effect_kWh=h*(used-pre)/1000,delta_kWh=h*(used-p)/1000))
        return details


def collapse(rows,dimension):
    result = {}
    for key in sorted({r[dimension] for r in rows}):
        subset = [r for r in rows if r[dimension]==key]
        result[key]=dict(rows=len(subset),**{k:math.fsum(r[k] for r in subset) for k in rows[0]
                            if k.endswith("_kWh") or k=="instance_h"})
    return result


def calculate(batch):
    base = Path(batch)
    d = base/"evidence/legacy"
    src = d/"source"
    a = Auditor()
    pins = read(d/"source.json")
    for path in FILES:
        a.check(sha256((src/Path(path).name).read_bytes()).hexdigest()==pins["files"][path],"source hash")
    site = read(src/"site.json")
    original = read(src/"summary.json")
    expected = read(N/"task12/acceptance/facility_expected.json")["baseline_JP11_mixed"]
    previous = table(src/"segments.csv")
    current = read(base/"results/old_mixed/segments.json")
    trace = table(src/"inference_trace.csv")
    slots = table(src/"inference_slots.csv")
    a.check(len(previous)==len(current)==98 and site["formal"] is False,"mixed record count")
    left,right = [],[]
    t=original["start"]
    for prev,now in zip(previous,current,strict=True):
        a.check(t==prev["start"]==now["start"] and int(prev["duration_s"])==now["duration_s"] and
                float(prev["center_valid_s"])==now["duration_s"] and now["facility"]["complete"] and
                site["site_id"]==prev["site_id"]==now["facility"]["window"]["site"],"matched clocks")
        t = advance(t,now["duration_s"])
        a.check(t==prev["end"]==now["end"],"end clock")
        for k in ("T_out_C","solar_W_m2"):
            a.compare(float(prev[k]),now["facility"]["cooling_input"][k],"matched weather")
        common = dict(start=prev["start"],end=t,seconds=now["duration_s"])
        left.append(dict(common,**{k:float(prev[k+"_kW"]) for k in COMPONENTS+BRANCH}))
        right.append(dict(common,**{k:now["power_kW"][ALIAS.get(k,k)] for k in COMPONENTS+BRANCH}))
        for k in COMPONENTS[1:]+("shared","other_aux"):
            a.compare(left[-1][k],right[-1][k],"unchanged "+k)
    a.check(t==original["end"],"period coverage")
    old,before = a.summarize(left,site)
    new,after = a.summarize(right,site)
    detail = a.inference(trace,slots,previous,current)
    grouped = collapse(detail,"band")
    a.check(set(grouped)==set(METHODS),"five demand ranges")
    for k in ("active_train_host","active_train_gpu"):
        old[k+"_h"] = math.fsum(float(row[k+"_s"]) for row in previous)/3600
    for k in ("zero","low"):
        old[k+"_proxy_kWh"] = grouped[k]["old_kWh"]
    old["estimated_run_gpu_kWh"] = math.fsum(grouped[k]["old_kWh"] for k in ("zero","low","high"))
    old["estimated_share_known_run_gpu"] = old["estimated_run_gpu_kWh"]/old["infer_gpu_kWh"]
    a.check(set(expected)<=set(old),"missing 1.1 metrics")
    for target in (expected,original):
        for k,v in old.items():
            if k not in target:
                continue
            if isinstance(v,float) and not k.endswith("_s"):
                a.compare(v,target[k],"archived "+k)
            else:
                a.check(v==target[k],"archived "+k)
    delta = {k:new[k]-old[k] for k in new if k.endswith("_kWh") or k in
             ("pue","max_15min_kW","max_hour_kW","load_factor")}
    a.compare(delta["infer_gpu_kWh"],math.fsum(r["delta_kWh"] for r in detail),"GPU delta")
    for r in detail:
        a.compare(r["delta_kWh"],math.fsum(v for k,v in r.items() if k.endswith("effect_kWh")),"GPU effects")
    a.compare(delta["center_kWh"],math.fsum(delta[k+"_kWh"] for k in
              ("infer_gpu","cooling","supply_loss")),"inlet delta")
    windows = [dict(r,new_center_kWh=q["center_kWh"],new_center_kW=q["center_kW"],
                    new_it_kWh=q["it_kWh"]) for r,q in zip(before,after,strict=True)]
    n = len(previous)+len(windows)+len(detail)
    report = dict(status="PASS",tested=n,passed=n,not_run=0,expected_rejections=0,
        assertions=a.count,max_abs_diff=max(a.diff.values()),by_field=a.diff,
        scope="98 matched segments + 96 quarters + 24 hours + 48 group-hours, synthetic JP1.1 vs JP1.2",
        old=old,new=new,delta=delta,by_band=grouped,by_old_method=collapse(detail,"old_method"),
        by_old_support=collapse(detail,"old_diagnostic"),by_group=collapse(detail,"group"))
    return {"check.json":report,"windows.csv":windows,"inference.csv":detail,
            "bands.csv":[dict(band=k,**v) for k,v in grouped.items()]}


def verify(batch):
    outputs = calculate(batch)
    for name,rows in outputs.items():
        ensure((Path(batch)/"evidence/legacy"/name).read_bytes()==encode(rows),"legacy offline "+name)
    return outputs["check.json"]


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out",required=True,type=Path)
    parser.add_argument("--offline",action="store_true")
    opts = parser.parse_args()
    out = opts.out.resolve()/"evidence/legacy"
    if not opts.offline:
        ensure(out.is_relative_to(N),"output path")
        freeze(out)
        for name,data in calculate(opts.out).items():
            (out/name).write_bytes(encode(data))
    receipt = verify(opts.out)
    print(json.dumps({k:receipt[k] for k in ("status","tested","max_abs_diff","assertions","delta","by_band")}))
