"""Independent file-only R1b review. No project modules, model loading or writes into cases."""
from pathlib import Path
from decimal import Decimal
from datetime import datetime, timedelta
from collections import Counter
from math import fsum, isfinite
import csv
import json
import argparse
import hashlib
import traceback

ROOT = Path(__file__).resolve().parents[1]
CASES = "artifact borrowed empty_features equal_execution missing_key mixed no_job_idle no_job_off unloaded weather_gap within_day".split()
PARTS = "infer_gpu infer_cpu infer_residual train_gpu train_cp train_rp nonrun_gpu idle server shared it cooling other_aux supply_loss center".split()
METHODS = "direct reference low_proxy zero_proxy gap_interpolation high_interpolation missing".split()
MAX = {}
COUNT = Counter()
WHERE = ""


def check(ok, msg):
    if not ok:
        raise ValueError(f"{WHERE} {msg}")
    COUNT["assertions"] += 1


def expect(row, **want):
    for k, value in want.items():
        v = row[k]
        if type(value) in (int, float):
            delta = abs(float(v)-value)
            ok = type(v) is not bool and isfinite(delta) and delta <= 1e-9
            MAX[k] = max(delta, MAX.get(k, 0))
        elif value is None:
            ok = v in (None, "")
        elif type(value) is bool:
            ok = v is value or v == str(value)
        else:
            ok = v == value
        check(ok, f"{k}: {v!r} vs {value!r}")


def read(p):
    with p.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, strict=True))


def load(p):
    return json.loads(p.read_bytes())


def span(row):
    a = datetime.fromisoformat(row["start"])
    b = datetime.fromisoformat(row["end"]) if "end" in row else a + timedelta(seconds=int(row["duration_s"]))
    check(a.utcoffset()==b.utcoffset()==timedelta(hours=8) and b>a, "clock")
    return a,b


def active(rows,t):
    return [r for r in rows if span(r)[0] <= t < span(r)[1]]


def idx(rows,k):
    mapping = {r[k]:r for r in rows}
    check(len(mapping)==len(rows), f"duplicate {k}")
    return mapping


def gpu(src, out, groups, name):
    records = read(out/"inference_trace.csv")
    inputs = read(src/"inference_load.csv")
    native = out/"raw_inference"
    anchors = read(native/"support_intervals.csv")
    raw={}
    for line in (native/"node_calls.jsonl").read_text(encoding="utf-8-sig").splitlines():
        x=json.loads(line)
        key=hashlib.sha256(json.dumps(x["request"],sort_keys=True,ensure_ascii=False,
                                      separators=(",",":")).encode()).hexdigest()
        check(key==x["request_sha256"],"node request digest")
        raw[key]=x
    for r,original in zip(records,inputs,strict=True):
        expect(r,**original)
        g=groups[r["group_id"]]
        n=int(g["instances"])
        d=int(r["duration_s"])
        x=float(r["rho_exec"])
        check(abs(Decimal(r["rho_online_exec"])+Decimal(r["rho_batch_exec"])-Decimal(r["rho_exec"]))<=Decimal("1e-12"),
              "execution sum")
        expect(r,instances=n,model_path=g["model_path"],ref_id=g["ref_id"],cards_per_instance=g["cards_per_instance"],
               power_rule="JP-rho-1", remaining_fraction=1-x,capacity_instance_h=n*d/3600,
               executed_instance_h=x*n*d/3600,remaining_instance_h=(1-x)*n*d/3600)
        if name in ("missing_key","empty_features") and g["group_id"]=="A":
            expect(r,planning_method="missing",planning_group_W=None,original_group_W=None,
                   status="missing",group_gpu_kW=None,group_gpu_kWh=None)
            check(r["reason"],"failure reason")
            continue
        def power(tag,ratio):
            item=raw[r[tag+"_request_sha256"]]
            expect(item["request"]["anchor"],method=g["model_path"],rho=ratio)
            if g["model_path"]=="frozen":
                expect(item["request"]["anchor"],ref_id=g["ref_id"])
            return item["response"]["G_group_W"]
        ref=power("reference",1)
        expect(r,reference_W=ref)
        intervals = sorted((float(b["rho_min"]),float(b["rho_max"])) for b in anchors
                           if b["ref_id"]==g["ref_id"] and b["feature_sha256"]==r["feature_sha256"])
        check(intervals,"missing support")
        if x:
            orig=power("raw",x)
            expect(r,original_group_W=orig,original_status=raw[r["raw_request_sha256"]]["response"]["support_status"])
        else:
            orig=None
            expect(r,original_group_W=None,original_status="not_called_zero",
                   original_reason="zero_rho_requires_explicit_state",raw_request_sha256=None)
        if x==1:
            method,w="reference",ref
        elif any(a<=x<=b for a,b in intervals):
            method,w="direct",orig
        elif x<intervals[0][0]:
            method="low_proxy" if x else "zero_proxy"
            lo=intervals[0][0]
            w=power("left",lo)
            expect(r,rho_left=lo,left_group_W=w)
        else:
            lo=max(b for a,b in intervals if b<x)
            hi=min((a for a,b in intervals if a>x),default=1)
            left,right=power("left",lo),power("right",hi)
            expect(r,rho_left=lo,rho_right=hi,left_group_W=left,right_group_W=right)
            method="gap_interpolation" if hi<1 else "high_interpolation"
            w=(left*(hi-x)+right*(x-lo))/(hi-lo)
        check((orig is None)==(method not in ("reference","direct")), "proxy leakage")
        expect(r,planning_method=method,status="scenario",planning_group_W=w,group_gpu_kW=n*w/1000,
               group_gpu_kWh=n*w*d/3600000)
    counts=read(out/"method_coverage.csv")
    check(len(counts)==len(METHODS)*(len(groups)+1),"coverage row count")
    for group in list(groups)+["__all__"]:
        q=[r for r in records if group=="__all__" or group==r["group_id"]]
        stats=idx([r for r in counts if r["group_id"]==group],"planning_method")
        full=sum(int(r["duration_s"])*int(r["instances"]) for r in q)
        denom=fsum(float(r["group_gpu_kWh"]) for r in q if r["group_gpu_kWh"])
        for method in METHODS:
            selected=[r for r in q if r["planning_method"]==method]
            sec=sum(int(r["duration_s"]) for r in selected)
            total=sum(int(r["duration_s"])*int(r["instances"]) for r in selected)
            e=None if method=="missing" and selected else fsum(float(r["group_gpu_kWh"]) for r in selected)
            expect(stats[method],rows=len(selected),seconds=sec,instance_s=total,time_share=total/full,
                   gpu_kWh=e,known_gpu_kWh_denominator=denom,gpu_energy_share=None if e is None or not denom else e/denom)
    COUNT["inference_groups_intervals"]+=len(records)
    return records


def dx(t, previous, it, temp, sun, seconds):
    # Separate 5 s simulation, restricted to DX_DAY_V1 mode A and the archived fixture domain.
    qsum=[]
    psum=[]
    for _ in range(0,seconds,5):
        q=it+4+1.185*(temp-t)+.02*sun
        want=q+30150*(t-24)/180
        check(0<want<800 and abs(want-previous)<150 and 22<t<26,"thermal control outside review domain")
        cop=132*(261.15+t)/(285.15*(temp+22-t))
        qsum.append(q)
        psum.append(want/cop)
        previous=want
        t+=(q-want)*5/30150
    COUNT["thermal_5s_steps"]+=len(psum)
    return fsum(psum)*5/seconds, t, previous, fsum(qsum)*5/seconds


def ledger(events):
    totals={}
    total=sum(t for t,p in events)
    for k in PARTS:
        available=[(t,p[k]) for t,p in events if p[k] is not None]
        valid=sum(t for t,v in available)
        e=fsum(t*v for t,v in available)/3600 if available else None
        totals[k]=dict(valid_s=valid,missing_s=total-valid,known_kWh=e,
                       kWh=e if valid==total else None,kW=e*3600/total if valid==total else None)
    return totals


def review(name):
    global WHERE
    WHERE=name
    src=ROOT/"cases"/name
    out=ROOT/"results/batch_A"/name
    biz=src/"business"
    m=load(biz/"manifest.json")
    cat=load(src/"site/power_catalog.json")
    site=load(src/"site/site.json")
    met=read(src/"site/weather.csv")
    meta=load(out/"run_manifest.json")
    for file,digest in meta["input_sha256"].items():
        check(hashlib.sha256((src/file).read_bytes()).hexdigest()==digest,"input hash "+file)
    expect(meta,business=m,scope="single_day_chain",formal=False)
    expect(site,site_id=m["site_id"],shared_profile="demo32",thermal_id="DX_DAY_V1",control_mode="A")
    start,end=span(m)
    def get(k):
        return read(biz/(k+".csv"))
    hosts=idx(get("hosts"),"host_id")
    groups=idx(get("inference_groups"),"group_id")
    profiles={h:cat["profiles"][r["power_profile_id"]] for h,r in hosts.items()}
    trace=gpu(biz,out,groups,name)
    train=read(out/"training_trace.csv")
    raw_train=load(out/"raw_training.json")
    jobs=get("training_jobs")
    if jobs:
        expect(raw_train,status="scenario",exit_code=0)
        expect(raw_train["reply"],warning_codes=["UNASSIGNED_INVENTORY"])
        expect(raw_train["reply"]["summary"],scenario_inventory_kWh=None)
    else:
        expect(raw_train,status="not_called_empty")
        check(not train,"training rows on empty day")
    infslots=get("inference_slots")
    slots=get("training_slots")
    cards=get("card_states")
    states=get("host_states")
    edges={start+timedelta(seconds=i) for i in range(0,int((end-start).total_seconds())+1,900)}
    for r in [*states,*jobs,*slots,*cards,*trace,*groups.values(),*met]:
        edges.update(span(r))
    edges=sorted(edges)
    check(edges[0]==start and edges[-1]==end,"bounds")
    t,prev=site["initial"]["T_C"],site["initial"]["Q_prev_kW"]
    seg=[]
    train_rows=0
    for a,b,row,raw in zip(edges[:-1],edges[1:],read(out/"segments.csv"),load(out/"raw_site.json"),strict=True):
        WHERE=f"{name} {a.isoformat()}"
        dt=int((b-a).total_seconds())
        check(dt%5==0,"unaligned thermal substeps")
        expect(row,scenario_id=name,site_id=m["site_id"],start=a.isoformat(),end=b.isoformat(),duration_s=dt,
               installed_hosts=len(hosts))
        hs={h:v["state"] for h,v in idx(active(states,a),"host_id").items()}
        check(hs.keys()==hosts.keys(),"inventory coverage")
        ing={h for h,x in hs.items() if x=="inference"}
        trg={h for h,x in hs.items() if x=="training"}
        runs=active(trace,a)
        mapped={r["group_id"] for r in runs}
        needed=[r for r in infslots if r["group_id"] in mapped]
        check({r["host_id"] for r in needed}==ing,"inference inventory")
        for g in mapped:
            n=Counter(r["instance_id"] for r in needed if r["group_id"]==g)
            check(len(n)==int(groups[g]["instances"]) and set(n.values())=={int(groups[g]["cards_per_instance"])},
                  "inference assignment")
        training=active(slots,a)
        extras=active(cards,a)
        covered=Counter((r["host_id"],int(r["slot"])) for r in needed+training+extras)
        check(covered==Counter((h,j) for h in ing|trg for j in range(int(hosts[h]["installed_gpus"]))),"slot coverage")
        check({r["host_id"] for r in training}==trg,"training inventory")
        trained=idx(active(train,a),"host_id")
        check(trained.keys()==trg,"training records")
        train_rows+=len(trained)
        rp=0
        for h,r in trained.items():
            p=profiles[h]
            x=cat["profiles"][p["borrow_profile"]]["R_W"] if "borrow_profile" in p else p["Rp_W"]
            rp+=x
            # These 11 fixtures use only the SD-04 F+C1 reference.
            expect(r,start=a.isoformat(),end=b.isoformat(),duration_s=dt,allocated_gpus=16,active_gpus=4,
                   configuration="SD-04",G_W=2152.796690466136,Cp_W=241.561901349092,Rp_W=x,
                   N_W=2394.358591815228+x,host_kWh=(2394.358591815228+x)*dt/3600000)
        n=len(trg)
        known=fsum(float(r["group_gpu_kW"]) for r in runs if r["group_gpu_kW"])
        v=dict(infer_gpu=known if all(r["group_gpu_kW"] for r in runs) else None,
               infer_cpu=fsum(profiles[h]["C_W"] for h in ing)/1000,
               infer_residual=fsum(profiles[h]["R_W"] for h in ing)/1000,
               idle=fsum(profiles[h][s+"_kW"] for h,s in hs.items() if s in ("standby","idle")),
               nonrun_gpu=fsum(cat["card_profiles"][r["power_key"]]["W"] for r in extras)/1000,
               train_gpu=n*2.152796690466136,train_cp=n*.241561901349092,train_rp=rp/1000)
        v["server"]=None if None in v.values() else fsum(v.values())
        v["shared"]=((len(hosts)+31)//32)*2.85866
        v["it"]=None if v["server"] is None else v["server"]+v["shared"]
        v["other_aux"]=site["aux_kW"]
        expect(row,active_train_host_s=n*dt,active_train_gpu_s=n*dt*4,known_group_gpu_kW=known,
               inference_hosts=len(ing),nonrun_cards=len(extras),off_hosts=list(hs.values()).count("off"),
               T_start_C=t,Q_prev_start_kWth=prev)
        expect(raw["external_input"],hosts=len(hosts),server_kW=v["server"],boundary="AC_input")
        expect(raw["external"],it_kW=v["it"],shared_kW=v["shared"])
        w,=active(met,a)
        temp,sun=float(w["T_out_C"]),float(w["solar_W_m2"])
        expect(row,T_out_C=temp,solar_W_m2=sun)
        if t is None:
            status="THERMAL_STATE_UNKNOWN"
        elif not 15<=temp<=45:
            status="WEATHER_DOMAIN"
        elif v["it"] is None:
            status="IT_MISSING"
        else:
            status="within_domain"
        if status=="within_domain":
            cool,t,prev,q=dx(t,prev,v["it"],temp,sun,dt)
            center=v["it"]/site["eta_IT"]+(cool+v["other_aux"])/site["eta_nonIT"]
            loss=center-v["it"]-cool-v["other_aux"]
            expect(raw["cooling"],T1_C=t,P_cool_kW=cool,Q_load_kW=q,valid_s=dt,complete=True,in_band=True)
            expect(raw["cooling"]["next_state"],T_C=t,Q_prev_kW=prev)
        else:
            check(raw["cooling"] is None,"continued thermal simulation after interruption")
            cool=t=prev=center=loss=None
        v.update(cooling=cool,center=center,supply_loss=loss)
        expect(raw["psd"],center_kW=center,supply_loss_kW=loss)
        expect(row,T_end_C=t,Q_prev_end_kWth=prev,thermal_status=status,
               temperature_in_band=True if t is not None else None,
               **{k+"_kW":value for k,value in v.items()})
        for k in ("cooling","center","supply_loss"):
            expect(row,**{k+"_valid_s":dt if v[k] is not None else 0,
                          "known_"+k+"_kWh":v[k]*dt/3600 if v[k] is not None else None})
        seg.append((a,b,v,n,status))

    check(train_rows==len(train),"trace duplicates")
    COUNT["segments"]+=len(seg)
    COUNT["training_host_rows"]+=len(train)
    WHERE=name
    summary=load(out/"summary.json")
    def integrate(lo,hi):
        hits=[]
        host=0
        flags=[]
        for left,right,p,n,flag in seg:
            overlap=(min(hi,right)-max(lo,left)).total_seconds()
            if overlap<=0:
                continue
            hits.append((overlap,p))
            host+=overlap*n
            if flag not in flags:
                flags.append(flag)
        check(sum(w for w,p in hits)==(hi-lo).total_seconds(),"full time cover")
        return ledger(hits),host,"|".join(flags)
    full,host,_=integrate(start,end)
    for k,r in full.items():
        expect(summary["coverage"][k],**r)
        expect(summary,**{k+"_kWh":r["kWh"]})
    c=full["center"]
    complete=c["missing_s"]==0
    expect(summary,scenario_id=name,site_id=m["site_id"],duration_s=(end-start).total_seconds(),
           valid_s=c["valid_s"],missing_s=c["missing_s"],known_center_kWh=c["known_kWh"],
           status="scenario" if complete else "partial",formal=False,thermal_segments=len(seg),
           pue=c["kWh"]/full["it"]["kWh"] if complete else None,
           active_train_host_h=host/3600,active_train_gpu_h=host/900)
    if complete:
        expect(summary["next_state"],T_C=t,Q_prev_kW=prev)
    else:
        expect(summary,next_state=None)
    for width,file,suffix,ties in [(900,"windows_15min","15min","peak_starts"),
                                    (3600,"hourly","hour","hour_peak_starts")]:
        rows=read(out/(file+".csv"))
        COUNT[file]+=len(rows)
        check(len(rows)*width==(end-start).total_seconds(),"bucket count")
        series=[]
        for i,r in enumerate(rows):
            lo=start+timedelta(seconds=i*width)
            hi=lo+timedelta(seconds=width)
            expected,n,flags=integrate(lo,hi)
            x=expected["center"]
            expect(r,start=lo.isoformat(),bucket_start=lo.isoformat(),duration_s=width,
                   full_bucket=True,scenario_id=name,site_id=m["site_id"],active_train_host_s=n,
                   active_train_gpu_s=4*n,valid_s=x["valid_s"],missing_s=x["missing_s"],
                   thermal_status=flags,status="scenario" if x["kW"] is not None else "partial")
            for key,e in expected.items():
                expect(r,**{key+"_"+unit:e[unit] for unit in ["kW","kWh","valid_s","missing_s"]},
                       **{"known_"+key+"_kWh":e["known_kWh"]})
            if x["kW"] is not None:
                series.append((lo.isoformat(),x["kW"]))
        peak=max((v for _,v in series),default=None)
        times=[stamp for stamp,v in series if peak-v<=1e-8]
        k="max_"+suffix+"_kW"
        expect(summary,**{k:peak if complete else None,ties:times if complete else [],
                           "known_"+k:peak,"known_"+ties:times})
        if width==900:
            expect(summary,load_factor=c["kW"]/peak if complete else None)
    return {k:summary[k] for k in ("duration_s","thermal_segments","status","valid_s","missing_s",
             "active_train_host_h","it_kWh","known_center_kWh","center_kWh","pue","max_15min_kW",
             "peak_starts","max_hour_kW","hour_peak_starts")}


def audit():
    summary={name:review(name) for name in CASES}
    check(set(CASES)=={p.name for p in (ROOT/"cases").iterdir() if p.is_dir()},"case inventory changed")
    expect(summary["weather_gap"],valid_s=28800,missing_s=57600,center_kWh=None,pue=None)
    for name in ["empty_features","missing_key"]:
        expect(summary[name],valid_s=0,center_kWh=None,pue=None)
    for name in ["no_job_idle","no_job_off"]:
        expect(summary[name],active_train_host_h=0)
    expect(summary["no_job_idle"],it_kWh=summary["no_job_off"]["it_kWh"]+28.8)
    return dict(ok=True,source="cases + results/batch_A, 11 within-day cases",
                scope="独立核验归档数据、推理请求摘要与实例倍数、插值、物理主机及卡位、分项、热状态、供电和统计。"
                      "单区热过程在原演示控制域内按 5 秒复算。未重新运行权重，不作实测精度判断。",
                absolute_tolerance=1e-9,peak_tolerance_kW=1e-8,counts=dict(COUNT),
                largest_residuals=dict(sorted(MAX.items(),key=lambda x:-x[1])[:10]),cases=summary)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    try:
        receipt=audit()
    except Exception:
        receipt=dict(ok=False,where=WHERE,problem=traceback.format_exc())
    with args.out.open("x",encoding="utf-8") as f:
        json.dump(receipt,f,ensure_ascii=False,allow_nan=False,indent=2)
    print({k:v for k,v in receipt.items() if k in ("ok","counts","problem","where","largest_residuals")})
    raise SystemExit(0 if receipt["ok"] else 1)

