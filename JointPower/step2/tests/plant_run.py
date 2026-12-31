"""J09 and J10. Run after assembly of the immutable planning configurations."""
from __future__ import annotations
import argparse
import csv
from copy import deepcopy
from datetime import datetime, timedelta
import gzip
from hashlib import sha256
import io
import json
from pathlib import Path
import sys
import time
NEW = Path(__file__).resolve().parents[1]
ROOT = NEW.parents[1]
sys.path.insert(0,str(ROOT))
from JointPower.step2.src import plant as p
from JointPower.step1.revision_1_3_2.src import facility as original


def check(ok, name):
    if not ok:
        raise ValueError(name)


def enc(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False,ensure_ascii=False).encode()


def save(path,obj):
    if path.suffix == ".gz":
        data = gzip.compress(enc(obj),compresslevel=6,mtime=0)
    else:
        data = (json.dumps(obj,indent=2,ensure_ascii=False,allow_nan=False)+"\n").encode()
    with path.open("xb") as f:
        f.write(data)


def save_table(path,rows):
    fp=io.StringIO(newline="")
    w=csv.DictWriter(fp,fieldnames=rows[0],lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    data=fp.getvalue().encode()
    with path.open("xb") as f:
        f.write(gzip.compress(data,mtime=0) if path.suffix==".gz" else data)


def plus(t,dt):
    return (datetime.fromisoformat(t)+timedelta(seconds=dt)).isoformat()


def calendar(out):
    with p.SOURCE.open(encoding="utf-8-sig",newline="") as h:
        source=list(csv.DictReader(h))
    meteo=dict(sha256=sha256(p.SOURCE.read_bytes()).hexdigest(),rows=len(source),
           path=p.SOURCE.relative_to(ROOT).as_posix(),header_line=1,
           evidence="synthetic_hourly_hold",zone="Asia/Shanghai",duration_s=3600,
           start=source[0]["start"],end=plus(source[-1]["start"],3600))
    for k in ("T_out_C","solar_W_m2"):
        values=[float(r[k]) for r in source]
        meteo[k]=dict(min=min(values),max=max(values))
    (out/"truncated-weather.csv").write_bytes(p.SOURCE.read_bytes().splitlines(keepends=True)[0])
    tally={}
    for code,folder in zip("ABCD",("A_baseline_2025","B_leap_2040","C_crossday","custom_example"),strict=True):
        meta=json.loads((ROOT/"Workload/step2/results"/folder/"business/manifest.json").read_bytes())
        s,lo,hi=p.site(code),meta["start"],meta["end"]
        rows=p.mapping(s,lo,hi)
        originals={item["start"]:(i,item) for i,item in enumerate(source,2)}
        for j,row in enumerate(rows):
            target=plus(lo,j*3600)
            check(row["start"]==target and row["end"]==plus(target,3600) and row["duration_s"]==3600,target)
            keys=[target.replace(target[:4],"2026",1)]
            if target[5:10]=="02-29":
                keys=["2026-02-28"+target[10:],"2026-03-01"+target[10:]]
            matched=[originals[key] for key in keys]
            check(row["source_start"]==keys[0] and row["source_line"]==matched[0][0],target)
            check(row["source_start2"]==(keys[-1] if len(keys)>1 else None),target)
            check(row["source_line2"]==(matched[-1][0] if len(keys)>1 else None),target)
            for key in ("T_out_C","solar_W_m2"):
                check(row[key]==sum(float(r[key]) for _,r in matched)/len(matched),target)
        check(rows[-1]["end"]==hi and all(v["source_sha256"]==meteo["sha256"] for v in rows),code)
        save_table(out/f"map_{code}.csv.gz",rows)
        config=original.validate(s,lo)
        worst=s["n_cards"]*1.+2*s["n_hosts"]
        # Capacity sanity test only, never an input to the annual IT time series.
        plant=original.point(s,lo,900,worst,dict(T_out_C=meteo["T_out_C"]["max"],
               solar_W_m2=meteo["solar_W_m2"]["max"],source="independent_heat_envelope"),
               {},original.initial(s,lo))
        heat=max(sub["Q_load_kW"] for sub in plant["thermal"]["segments"])
        check(plant["complete"] and plant["unmet_s"]==0 and heat <= config.shared,code+" design")
        save(out/f"design_{code}.json.gz",dict(site=s,reply=plant))
        tally[code]=dict(hours=len(rows),leap_hours=sum(v["source_start2"] is not None for v in rows),
              host_count=s["n_hosts"],gpu_count=s["n_cards"],layout_version=s["layout_version"],
              config_uid=config.uid,capacity_kWth=config.shared,thermal_mass_kJ_K=config.C,
              G_envelope_kW_K=config.Genv,G_air_kW_K=config.Gair,FC_kW_K=config.K,
              shared_kW=plant["shared_kW"],aux_kW=s["aux_kW"],server_envelope_kW=worst,
              heat_envelope_kWth=heat,reserve_kWth=config.shared-heat,
              example_inlet_at_envelope_kW=plant["center_kW"])
    return dict(source=meteo,calendars=tally)


def timing(out):
    cases={}
    for code,level in zip("ABCD",(10000,600,10,250),strict=True):
        s=p.site(code)
        t=s["spec"]["start"]
        weather=p.weather(s,t,plus(t,72*3600))
        a=time.perf_counter()
        bound=p.bind(s,t)
        init_s=time.perf_counter()-a
        before=original.initial(s,t)
        first=before
        check(bound.original_code,code+" code identity")
        sums=[0.,0.]
        rows=[]
        sample=[]
        i=0
        for w in weather:
            for d in [900,77,823,172,728,900]:
                # An isolated throughput and cache probe only. No annual workload is generated here.
                power=level*(1.+0.001*(i%4))
                args=(s,before["start"],d,power,w,{},before)
                y=[]
                for k in ((0,1) if i%2==0 else (1,0)):
                    call=(original.point,bound)[k]
                    start=time.perf_counter()
                    result=call(*args)
                    sums[k]+=time.perf_counter()-start
                    y.append(result)
                check(y[0]==y[1] and y[0]["complete"] and enc(y[0])==enc(y[1]),code+before["start"])
                if i in (0,1,2,430,431):
                    sample.append(dict(before=before,server_kW=power,weather=w,reply=y[0]))
                rows.append(dict(start=before["start"],duration_s=d,server_kW=power,
                            reference_sha256=sha256(enc(y[i%2])).hexdigest(),
                            cached_sha256=sha256(enc(y[1-i%2])).hexdigest()))
                before=y[0]["next_state"]
                i+=1
        check(before["start"]==plus(t,259200),code)
        bound.check_sources()
        save_table(out/f"timings_{code}.csv.gz",rows)
        save(out/f"sample_{code}.json.gz",sample)
        cases[code]=dict(segments=i,first_state=first,last_state=before,
              original_s=sums[0],bound_s=sums[1],setup_s=init_s,exact_equal=i,
              ratio=sums[0]/(init_s+sums[1]),counts=bound.counts,original_code=bound.original_code)
    return cases


def probes(out):
    records={}
    errors={}
    s=p.site("C")
    t=s["spec"]["start"]
    seed=original.initial(s,t)
    bound=p.bind(s,t)
    cold=dict(T_out_C=-5,solar_W_m2=0,source="synthetic_probe")
    hot=dict(cold,T_out_C=36)

    def probe(key, *, site=s, start=t, state=seed, d=60, server=10, w=hot, action=None):
        args=(site,start,d,server,w,action or {},state)
        ref=original.point(*args)
        run=(bound if site==s else p.bind(site,t))(*args)
        check(enc(run)==enc(ref),key+" cached and original")
        records[key]=dict(site=site,state=state,server_kW=server,weather=w,
                          action=action or {},reply=ref)
        return ref

    def rejection(name,fragment,fn,*args,**kwargs):
        try:
            fn(*args,**kwargs)
        except ValueError as e:
            check(fragment in str(e),name+" unexpected reason "+str(e))
            errors[name]=dict(expected=fragment,reason=str(e))
        else:
            raise ValueError("accepted "+name)

    good=probe("hot")
    check(good["complete"] and good["DX_s"]==60,"hot")
    winter=probe("cold",w=cold)
    check(winter["FC_s"]==60,"winter FC")
    dx=deepcopy(s)
    dx["spec"]["fc"]["enabled"]=False
    forced=probe("winter_dx",site=dx,state=original.initial(dx,t),w=cold)
    check(forced["DX_s"]==60 and forced["thermal"]["segments"][0]["T_out_eff_C"]==10,"COP min")
    check(probe("no_valid",w=dict(hot,T_out_C=50))["reason"]=="no_valid_mode","temperature domain")
    stage=probe("pre",w=cold,d=7)
    q=stage["next_state"]
    check(q["phase_us"]==2000000 and q["hold"] is not None and q["mode"]=="FC","phase")
    cross=probe("cross",start=q["start"],state=q,w=hot,d=893)
    check(cross["switches"]==1 and cross["mode_end"]=="DX","switch")
    check(probe("hysteresis",start=q["start"],state=q,w=dict(hot,T_out_C=13))["FC_s"]==60,"hold")
    check(probe("hysteresis_from_dx",w=dict(hot,T_out_C=13))["DX_s"]==60,"DX deadband")
    failed=probe("gap",start=q["start"],state=q,w=dict(hot,T_out_C=None),d=893)
    check(failed["reason"]=="missing_input" and failed["next_state"] is None,"missing")
    after=probe("postgap",start=plus(t,900),state=failed["next_state"],d=17)
    check(after["reason"]=="no_restart_state" and after["center_valid_s"]==0,"propagation")
    repaired=probe("repaired",start=q["start"],state=json.loads(enc(q)),w=hot,d=893)
    check(repaired==cross,"trusted restart")
    check(probe("no_initial",state=None)["reason"]=="no_restart_state","no initial")
    check(probe("missing_heat",action=dict(available_kW=None))["reason"]=="missing_input","null heat")
    check(probe("missing_heat_weather",w=dict(hot,available_kW=None))["reason"]=="missing_input","null heat wx")
    off=probe("shutdown",action=dict(available_kW=0))
    check(off["complete"] and off["cooling_kW"]==0 and off["unmet_s"]==60,"off")
    shortage=probe("supply_short",action=dict(available_kW=9),d=600)
    check(shortage["complete"] and shortage["unmet_s"]==600 and not shortage["in_band"],"capacity")
    stopped=probe("partial_prefix",action=dict(available_kW=2),d=900)
    check(stopped["reason"]=="room_outside" and 0<stopped["center_valid_s"]<900 and
          stopped["T1_C"]==30 and not stopped["complete"] and stopped["center_kW"] is None and
          stopped["next_state"] is None and stopped["known_center_kWh"]>0,"partial")
    blackout=probe("after_partial",start=plus(t,900),state=stopped["next_state"])
    check(blackout["reason"]=="no_restart_state","after partial")
    replay=probe("repair_partial",state=json.loads(enc(seed)),d=900)
    check(replay["complete"] and replay["center_valid_s"]==900,"capacity replay")
    thermal=probe("min_limit",w=dict(hot,available_kW=3),action=dict(available_kW=5))
    check(thermal["thermal"]["Q_cool_kW"]==3,"minimum heat limit")
    cap=probe("cap",action=dict(control_mode="B",cap_kW=.3))
    check(cap["capped_s"]==60 and abs(cap["cooling_kW"]-.3)<1e-9,"electrical limit")
    check(probe("cap_zero",action=dict(cap_kW=0))["cooling_kW"]==0,"zero cap")
    check(probe("cap_null",action=dict(cap_kW=None))["center_kW"]==good["center_kW"],"null cap")
    partial=probe("aux_missing",site=dict(s,aux_kW=None))
    check(partial["reason"]=="aux_missing" and partial["thermal_complete"] and
          partial["next_state"]==good["next_state"] and partial["center_valid_s"]==0,"aux")
    check(probe("after_aux",start=plus(t,60),state=partial["next_state"])["complete"],"aux continuation")
    check(probe("missing_server",server=None)["reason"]=="missing_input","partial server")
    check(probe("missing_shared",site=dict(s,plan={"groups":{"network":1}}))["it_kW"] is None,"partial IT")
    check(probe("zero_server",server=0)["it_kW"]==good["shared_kW"],"zero server")
    eta=probe("other_eta",site=dict(s,eta_IT=.97,eta_nonIT=.99))
    check(eta["loss_kW"]<good["loss_kW"] and eta["next_state"]==good["next_state"],"branch efficiency")
    trusted=bound(s,t,60,10,hot,{},seed)
    trusted["thermal"]["diagnostics"]["uid"]="modified"
    check(bound(s,t,60,10,hot,{},seed)==good,"cache isolation")
    rejection("wrong_thermal_version","corrupt state",probe,"bad",state=dict(seed,version="stale"))
    rejection("altered_start","corrupt state",probe,"bad",state=dict(seed,start=plus(t,1)))
    rejection("strategy","state clock/site/config mismatch",probe,"bad",site=dict(s,strategy="capacity"))
    rejection("clock_offset","site.clock",probe,"bad",start=t[:-6]+"+00:00")
    rejection("weather_identity","weather/action.site_id",probe,"bad",w=dict(hot,site_id="other"))
    rejection("control_units","weather/action fields",probe,"bad",action={"cap_W":3})
    rejection("control_negative","invalid number",probe,"bad",action={"available_kW":-1})
    rejection("heat_boundary","auxiliary heat exceeds AC input",probe,"bad",site=dict(s,aux_kW=0))
    rejection("repeated_network","external.estimate",probe,"bad",site=dict(s,plan=dict(s["plan"],total_kW=1)))
    rejection("cache_site","plant site or planning assumptions changed",bound,dict(s,eta_IT=.91),t,60,10,hot,{},seed)
    rejection("cache_origin","plant origin mismatch",bound,s,t,60,10,hot,{},dict(seed,_origin=plus(t,-1)))
    rejection("weather_corrupt","source SHA-256",p._source,out/"truncated-weather.csv")
    rejection("weather_gap_policy","invalid leap rule",p.weather,s,t,plus(t,3600),leap="forward_fill")
    save(out/"probes.json.gz",records)
    save(out/"rejections.json",errors)
    return dict(paired_calls=len(records),expected_rejections=len(errors),status="PASS",
                prefix_s=stopped["center_valid_s"],prefix_center_kWh=stopped["known_center_kWh"],
                shortage_out_s=shortage["out_band_s"],repair_identical=repaired==cross)


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--out",type=Path,required=True)
    out=ap.parse_args().out
    out.mkdir(parents=True,exist_ok=False)
    test=dict(source="synthetic",formal=False,role="isolated facility probes; no annual energy reported",
              versions=original.VERSIONS,dependencies=original.ENTRIES)
    test.update(calendar(out))
    test["probes"]=probes(out)
    test["timings"]=timing(out)
    test["status"]="PASS"
    save(out/"summary.json",test)
    print(test["status"],test["probes"],{k:v["ratio"] for k,v in test["timings"].items()})

