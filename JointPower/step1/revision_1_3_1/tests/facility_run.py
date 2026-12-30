"""A10 production side. Read JP1.1's IT forcing only for the designated replay."""
import argparse
import csv
from datetime import datetime, timedelta
import gzip
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from ..src import facility as f

N = Path(__file__).resolve().parents[1]
TIME = "2026-01-31T23:59:53+08:00"


def save(path, data):
    text = json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
    path.write_text(text, encoding="utf8", newline="\n")


def add(stamp, seconds):
    return (datetime.fromisoformat(stamp)+timedelta(seconds=seconds)).isoformat()


def encode(x):
    return json.dumps(x, ensure_ascii=False, allow_nan=False, separators=(",",":")).encode("utf8")


def compressed(path,obj):
    with gzip.GzipFile(filename=path,mode="wb",mtime=0,compresslevel=5) as stream:
        stream.write(encode(obj))


def fingerprint(path):
    return sha256(path.read_bytes()).hexdigest()


def add_files(index,*paths):
    for p in paths:
        index[p.relative_to(f.ROOT).as_posix()] = fingerprint(p)


def historical(index, name):
    base = f.J/"cases"/name/"site"
    site, weather = base/"site.json",base/"weather.csv"
    seg = f.J/"results/new_A"/name/"segments.csv"
    parallel = f.J/"results/new_B"/name/"segments.csv"
    add_files(index,site,weather,seg,parallel)
    f.need(fingerprint(seg)==fingerprint(parallel), "JP11 duplicate mismatch")
    meta = f.read(site)
    weather = list(csv.DictReader(weather.read_text("utf-8-sig").splitlines()))
    inputs = []
    for row in csv.DictReader(seg.read_text("utf-8-sig").splitlines()):
        t, s = row["start"], int(row["duration_s"])
        f.need(add(t,s)==row["end"] and meta["site_id"]==row["site_id"], "archive binding")
        w, = [a for a in weather if a["start"]<=t and add(t,s)<=add(a["start"],int(a["duration_s"]))]
        x = dict(start=t,duration_s=s,site_id=meta["site_id"],boundary="site_IT_AC_input",
                 it_kW=float(row["it_kW"]), T_out_C=float(w["T_out_C"]),
                 solar_W_m2=float(w["solar_W_m2"]),source=w["source"])
        inputs.append(dict(inputs=x,server_kW=float(row["server_kW"]),shared_kW=float(row["shared_kW"])))
    spec = dict(f.read(f.TEMPLATE),site_id=meta["site_id"],start=inputs[0]["inputs"]["start"],
                end_exclusive=add(inputs[-1]["inputs"]["start"],inputs[-1]["inputs"]["duration_s"]))
    return meta,spec,inputs


def replay(out,index):
    results = {}
    for name in ("artifact","mixed","weather_gap"):
        meta, spec, inputs = historical(index,name)
        save(out/(name+".json"),dict(label="JP_1_1",site=meta,spec=spec,records=inputs))
        for policy in ("fixed","capacity"):
            c = f.cooling.Config(spec,policy)
            state = f.bridge.map_initial(c,meta)
            seed = state
            windows = []
            for row in inputs:
                x = row["inputs"]
                y = f.cooling.step(state,x,{},x["duration_s"],c)
                windows.append(y)
                state = y["next_state"]
            key = name+"_"+policy
            compressed(out/(key+".json.gz"),dict(initial=seed,windows=windows))
            results[key]=dict(calls=len(windows),uid=c.uid,strategy=policy)
            del windows
    return results


def midnight(out):
    # Run the unmodified handoff/example.py, then repair only the synthetic missing interval.
    demo = out/"example"
    entry = f.C/"handoff/example.py"
    cmd = [sys.executable,"-B","-X","utf8",str(entry),str(demo)]
    proc = subprocess.run(cmd,check=True,text=True,capture_output=True,encoding="utf8")
    spec = f.read(demo/"spec.json")
    c = f.cooling.Config(spec,"fixed")
    rows = f.read(demo/"drivers.json")
    state = f.read(demo/"last_valid_state.json")
    original = list(f.cooling.simulate(rows,c))
    rows[3][0]["T_out_C"] = -5
    repaired = list(f.cooling.simulate(rows[3:],c,state))
    reference = list(f.cooling.simulate(rows,c))
    compressed(out/"repair.json.gz",dict(original=original,fixed_drivers=rows,
                                        resumed=repaired,continuous=reference))
    return dict(stdout=proc.stdout.strip(),returncode=proc.returncode,
                script=entry.relative_to(f.ROOT).as_posix(),args=["-B","-X","utf8"],
                fresh_windows=len(original),restored_windows=len(repaired),control_windows=len(reference))


def probe(out):
    records = {}
    errors = {}
    site = f.make_site(1,4)
    seed = f.initial(site,TIME)

    def run(name,*,sec=60,T=36,server=3,act=None,config=site,state=seed,weather=None):
        w = dict(T_out_C=T,solar_W_m2=0,source="synthetic") if weather is None else weather
        r = f.point(config,TIME,sec,server,w,act or {},state)
        records[name] = dict(site=config,state=state,reply=r)
    run("warm")
    run("winter",T=-5)
    run("zero_server",server=0)
    run("electrical",sec=40,act=dict(control_mode="B",cap_kW=.2))
    run("setpoint",sec=200,act=dict(control_mode="C",set_C=23))
    run("thermal_zero",sec=200,act=dict(available_kW=0))
    run("thermal_stop",sec=900,act=dict(available_kW=0))
    run("thermal_partial",sec=900,act=dict(available_kW=1))
    run("driver_limit",weather=dict(T_out_C=36,solar_W_m2=0,source="synthetic",available_kW=1),
        act=dict(available_kW=3))
    run("no_mode",T=50)
    run("missing_weather",T=None)
    run("missing_server",server=None)
    run("missing_heat_limit",act=dict(available_kW=None))
    run("missing_aux",config=dict(site,aux_kW=None))
    run("missing_state",state=None)
    run("missing_shared",config=dict(site,plan=dict(groups=dict(network=1))))
    custom = f.make_site(1,4,"capacity")
    custom["spec"]["fc"]["enabled"] = False
    custom["spec"]["dx"].update(cop_min_outdoor_C=11.75, outside_domain_C=[-12,42])
    run("winter_dx",T=-11,config=custom,state=f.initial(custom,TIME))
    for name, kwargs, fragment in [
            ("clock",dict(state=dict(seed,start=add(TIME,1))),"corrupt state"),
            ("phase",dict(state=dict(seed,_origin=add(TIME,-1))),"state clock/site/config"),
            ("wrong_site",dict(config=dict(site,site_id="other")),"site.registration"),
            ("unregistered",dict(config=dict(site,thermal_id="other")),"site.registration"),
            ("duplicate_heat",dict(config=dict(site,aux_kW=.01)),"auxiliary heat"),
            ("weather_unit",dict(weather=dict(solar_kW_m2=4)),"weather/action fields"),
            ("stale_strategy",dict(config=dict(site,strategy="capacity")),"state clock/site/config"),
            ("cap_negative",dict(act=dict(cap_kW=-1)),"invalid number"),
            ("setpoint_invalid",dict(act=dict(set_C=0)),"invalid number"),
            ("conflicting_plan",dict(config=dict(site,plan=dict(site["plan"],total_kW=4))),"external.estimate")]:
        try:
            run(name,**kwargs)
        except ValueError as e:
            f.need(fragment in str(e),name+": "+str(e))
            errors[name]=dict(inputs=kwargs,expected=fragment,reason=str(e))
        else:
            raise ValueError("negative unexpectedly accepted " + name)
    compressed(out/"probes.json.gz",records)
    save(out/"rejections.json",errors)
    return dict(cases=len(records),expected_rejections=len(errors),
                completed_point_calls=len(records),solver_calls=sum(v["state"] is not None for v in records.values()),
                psd_calls=sum(1+(v["reply"]["psd_prefix"] is not None) for v in records.values()),
                scope="successful point calls only, no cache, excludes rejected attempts")


def main(batch):
    out = batch.resolve()/"evidence/facility"
    f.need(out.is_relative_to(N),"out must remain under revision_1_3_1")
    out.mkdir(parents=True,exist_ok=False)
    index = dict(f.ENTRIES)
    add_files(index,f.TEMPLATE,f.C/"handoff/example.py",f.ROOT/"External/IT/step1/data/catalog.csv",
              f.C/"src/data/compatibility.json",f.C/"src/data/profiles.json",Path(f.__file__).resolve())
    trials = probe(out)
    data = dict(versions=f.VERSIONS,files=index,probes=trials,archive=replay(out,index),midnight=midnight(out),
                formal=False,scope="JP_1_1 fixed IT replay plus synthetic control and meter checks")
    save(out/"run.json",data)
    print(json.dumps(dict(archive=len(data["archive"]),probes=trials,midnight=data["midnight"])))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out",required=True,type=Path)
    main(parser.parse_args().out)
