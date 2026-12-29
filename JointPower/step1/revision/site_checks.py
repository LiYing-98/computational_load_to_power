"""R1b focused checks. All event runs stay inside a single date; no cross-day calculations."""
from copy import deepcopy
from datetime import datetime, timedelta
import argparse
import csv
import json
import math
from pathlib import Path

import jp_site
import jp_train

REV = Path(__file__).resolve().parent
SOURCE = REV / "sources/kit/fixtures/mini_2h"


def _ok(test, label):
    if not test:
        raise ValueError(label)


def _json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _save(path, data):
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, allow_nan=False, indent=2)


def _csv(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def fixture():
    # Exercise these modules only, with a 12-hour shift of every timestamp and synthetic site forcing.
    biz = {p.stem:_csv(p) for p in (SOURCE/"business").glob("*.csv")}
    m = biz["manifest"] = _json(SOURCE/"business/manifest.json")
    m["scenario_id"] = "single_day_components"
    cfg = _json(SOURCE/"site/site.json")
    cat = _json(SOURCE/"site/power_catalog.json")
    met = _csv(SOURCE/"site/weather.csv")
    for row in [m, *met, *(r for v in biz.values() if isinstance(v,list) for r in v)]:
        for k in ("submit","start","end"):
            if k in row:
                row[k] = (datetime.fromisoformat(row[k]) - timedelta(hours=12)).isoformat()
    return biz,cat,cfg,met


def matched(catalog):
    cat = deepcopy(catalog)
    dst = cat["profiles"]["P_T"]
    dst.pop("Rp_W")
    dst.update(residual_mode="replace_Rp", borrow_profile="R_H100",
               rp_source="synthetic matched transfer, not a measured Residual",
               rp_grade="matched_scenario",rp_boundary="host_AC_minus_G_Cp",rp_state="active")
    cat["profiles"]["R_H100"] = dict(R_W=250.,basis="synthetic inference residual, sensitivity only",
                                      hardware_id="Kestrel",gpu_model="H100_SXM_80GB",installed_gpus=4,
                                      cpu_model="EPYC9554",sockets=2,cooling="air",
                                      boundary="host_AC_minus_G_Cp",state="active")
    return cat


def check(dest, root):
    dest.mkdir(parents=True,exist_ok=False)
    biz,cat,cfg,met = fixture()
    m = biz["manifest"]
    a,z = (datetime.fromisoformat(m[k]) for k in ("start","end"))
    evidence = []
    def passed(name,**actual):
        evidence.append(dict(test=name,passed=True,**actual))
    def rejected(name,fn):
        try:
            fn()
        except ValueError as exc:
            passed(name,response="rejected",reason=str(exc))
        else:
            raise ValueError(name+" accepted invalid input")
    def invoke(biz,cat):
        training = jp_train.prepare(biz,cat,root)
        points = sorted(training.edges | {a+timedelta(seconds=i*900) for i in range(9)})
        rows = []
        quantity = []
        for l,r in zip(points,points[1:]):
            p,tr,_ = training.step(l,r)
            rows += tr
            quantity.append(p)
        return training,rows,dict(host_s=sum(p["active_train_host_s"] for p in quantity),
                                  gpu_s=sum(p["active_train_gpu_s"] for p in quantity),
                                  energy=math.fsum(r["host_kWh"] for r in rows),
                                  gpu=math.fsum(r["train_gpu_kWh"] for r in rows),
                                  rp=math.fsum(r["train_rp_kWh"] for r in rows))
    direct,tr,qty = invoke(biz,cat)
    _ok(qty["host_s"] == 4800 and qty["gpu_s"] == 19200 and
        abs(qty["gpu"]-2.8703955872881814) < 1e-8 and abs(qty["rp"] - 1/3) < 1e-9, "time/gpu energy")
    _ok({r["age_s"] for r in tr} == {0,600} and
        "UNASSIGNED_INVENTORY" in direct.raw["reply"]["warning_codes"] and
        direct.raw["reply"]["summary"]["scenario_inventory_kWh"] is None, "warnings retained")
    passed("host and GPU integral", **qty, warnings=direct.issues)
    borrowed = matched(cat)
    bt,trace,eq = invoke(biz,borrowed)
    _ok(qty == eq and all(r["borrow_profile"] == "R_H100" for r in trace), "borrowed Rp duplicated")
    _save(dest/"borrow_catalog.json", borrowed)
    _save(dest/"borrow_raw.json", bt.raw)
    _save(dest/"borrow_trace.json", trace)
    passed("matched synthetic borrowed profile", **eq)
    concurrent = deepcopy(biz)
    pair = deepcopy(cat)
    l = (a+timedelta(minutes=56)).isoformat()
    u = (a+timedelta(minutes=64)).isoformat()
    pair["templates"]["SD-4-H100"] = dict(pair["templates"]["SD-16-H100"],configuration="SD-01",task_gpus=4)
    concurrent["hosts"].append(dict(biz["hosts"][-1],host_id="T5"))
    concurrent["training_jobs"].append(dict(biz["training_jobs"][0],job_id="J002",start=l,end=u,
                                           template_id="SD-4-H100",source_nodes="1",allocated_gpus="4",
                                           sampled_duration_s="480"))
    for k in range(4):
        concurrent["training_slots"].append(dict(job_id="J002",host_id="T5",slot=str(k),start=l,end=u))
    for left,right,state in [(m["start"],l,"off"),(l,u,"training"),(u,m["end"],"off")]:
        concurrent["host_states"].append(dict(host_id="T5",start=left,end=right,state=state,source="scenario"))
    _,events,pair_qty = invoke(concurrent,pair)
    _ok(pair_qty["host_s"] == 5280 and pair_qty["gpu_s"] == 21120 and
        abs(math.fsum(r["host_kWh"] for r in events if r["job_id"]=="J001")-qty["energy"])<1e-10,
        "other jobs must not double-count a subdivided event")
    passed("concurrent jobs on disjoint hosts", **pair_qty)
    mismatch = deepcopy(borrowed)
    mismatch["profiles"]["R_H100"]["sockets"] = 1
    rejected("incompatible borrowed profile",lambda: invoke(biz,mismatch))
    mismatch["profiles"]["P_T"]["rp_grade"] = "sensitivity"
    _,tr2,_ = invoke(biz,mismatch)
    _ok(all(r["mismatched_fields"] == "sockets" and r["rp_grade"]=="sensitivity" for r in tr2), "missing mismatch flag")
    passed("explicit mismatch sensitivity", scope="sockets")
    for name,delta in [("both old and borrowed",dict(Rp_W=250)),("idle residual",dict(rp_state="idle")),
                       ("wrong AC domain",dict(rp_boundary="GPU")),("no source",dict(rp_source=""))]:
        bad = deepcopy(borrowed)
        bad["profiles"]["P_T"].update(delta)
        rejected(name,lambda:invoke(biz,bad))
    for k,v in (("source_gpus_per_node","8"),("allocated_gpus","8")):
        bad = deepcopy(biz)
        bad["training_jobs"][0][k] = v
        rejected(k,lambda:invoke(bad,cat))
    for k,v in (("installed_gpus","8"),("gpu_model","B200"),("cooling","liquid_only")):
        bad = deepcopy(biz)
        bad["hosts"][-1][k] = v
        rejected(k,lambda:invoke(bad,cat))
    for i in (0,-1):
        bad = deepcopy(biz)
        bad["hosts"][i]["cooling"] = "liquid_only"
        rejected("facility cooling "+bad["hosts"][i]["host_id"],lambda:jp_site.Site(bad,cat,cfg,met,root))
    bad = deepcopy(biz)
    bad["training_slots"].pop()
    rejected("incomplete slots",lambda:invoke(bad,cat))
    empty = deepcopy(biz)
    empty["training_slots"] = []
    empty["training_jobs"] = []
    for st in empty["host_states"]:
        if st["state"] == "training":
            st["state"] = "off"
    off,tr0,zero = invoke(empty,cat)
    _ok(not tr0 and not any(zero.values()) and off.raw["status"] == "not_called_empty", "no-jobs error")
    passed("no jobs, off and idle remain in host inventory",hosts=len(empty["hosts"]),**zero)
    absent = deepcopy(empty)
    for table in ("hosts","host_states"):
        absent[table] = [r for r in absent[table] if r["host_id"] in ("I1","I2")]
    nt,trows,no_load = invoke(absent,cat)
    _ok(not trows and no_load == zero and nt.raw["status"] == "not_called_empty" and
        jp_site.Site(absent,cat,cfg,met,root).hosts == 2, "no training hosts")
    passed("no training installation",hosts=len(absent["hosts"]),**no_load)

    def path(weather, gap=None, site=cfg):
        S = jp_site.Site(biz,cat,site,weather,root)
        rows=[]
        for i in range(8):
            l = a+timedelta(seconds=i*900)
            r,warnings = S.step(l,l+timedelta(seconds=900),None if i == gap else 20.)
            rows.append(r)
        return S,rows
    site,baseline = path(met)
    _ok(all(r["thermal_status"]=="within_domain" and r["temperature_in_band"] for r in baseline)
        and all(r["Q_prev_end_kWth"]==n["Q_prev_start_kWth"] and r["T_end_C"]==n["T_start_C"]
                for r,n in zip(baseline,baseline[1:])), "state not continuous")
    _ok(all(abs(r["shared_kW"]-2.85866)<1e-9 and
            abs(r["center_kW"]-r["it_kW"]/.95-(r["cooling_kW"]+4)/.98)<1e-8 for r in baseline),
        "site totals wrong")
    passed("same day, eight windows, thermal continuation",state=site.state)
    for weather,expected in ((met[:1],"WEATHER_MISSING"),
                             ([met[0],dict(met[1],T_out_C="")],"WEATHER_MISSING"),
                             ([met[0],dict(met[1],T_out_C="45.01")],"WEATHER_DOMAIN"),
                             ([met[0],dict(met[1],T_out_C="14.99")],"WEATHER_DOMAIN")):
        _,rows = path(weather)
        _ok(rows[4]["thermal_status"] == expected and all(r["it_kW"] is not None and r["center_kW"] is None
            for r in rows[4:]) and rows[-1]["thermal_status"] == "THERMAL_STATE_UNKNOWN", "weather propagation")
        passed("outside or missing",source=weather[-1]["T_out_C"] if len(weather)>1 else None,observed=expected)
    _,rows = path([dict(met[0],solar_W_m2=""),met[1]])
    _ok(rows[-1]["center_kW"] is None and rows[-1]["it_kW"] is not None and
        rows[-1]["thermal_status"]=="THERMAL_STATE_UNKNOWN", "automatic restart after missing irradiation")
    passed("valid weather after gap cannot restart")
    _,rows = path(met,3)
    _ok(rows[3]["it_kW"] is None and rows[3]["shared_kW"]>0 and rows[-1]["it_kW"]>0
        and rows[-1]["center_kW"] is None, "IT gap crossed")
    passed("IT gap, continued metering upstream")
    _,rows = path(met,site=dict(cfg,aux_kW=None))
    _ok(all(r["center_kW"] is None and r["cooling_kW"] is not None for r in rows), "unknown auxiliary")
    passed("unknown auxiliary, no total")
    rejected("overlap", lambda: path([met[0],met[0]]))
    _,again = path(met)
    _ok(again == baseline, "thermal state leaked across scenarios")
    passed("independent thermal state after interrupted scenarios")
    for row in baseline:
        for k in ("center","supply_loss"):
            _ok(row[k+"_valid_s"] == 900 and
                abs(row["known_"+k+"_kWh"] - row[k+"_kW"] / 4) < 1e-9,
                "complete supply coverage")
    passed("full segment energy and duration")
    # A deliberately oversized synthetic input forces a real COP-domain exit within 900 s.
    site_hot = jp_site.Site(biz,cat,cfg,met,root)
    hot, alerts = site_hot.step(a, a+timedelta(seconds=900), 1500.)
    prefix = hot["cooling_valid_s"]
    _ok(0 < prefix < 900 and hot["thermal_status"] == "THERMAL_STOP" and
        hot["temperature_in_band"] is False and alerts[0]["valid_s"] == prefix and
        site_hot.raw[0]["psd_prefix"] is not None, "expected real thermal stop")
    it_e = hot["it_kW"] * prefix / 3600
    aux_e = hot["other_aux_kW"] * prefix / 3600
    cool_e = hot["known_cooling_kWh"]
    center_e = it_e / cfg["eta_IT"] + (cool_e + aux_e) / cfg["eta_nonIT"]
    loss_e = center_e - it_e - cool_e - aux_e
    for k,v in (("center",center_e), ("supply_loss",loss_e)):
        _ok(hot[k+"_kW"] is None and hot[k+"_valid_s"] == prefix and
            abs(hot["known_"+k+"_kWh"]-v) < 1e-9, "prefix supply closure "+k)
    passed("partial segment supply and loss", valid_s=prefix, known_center_kWh=hot["known_center_kWh"],
           known_supply_loss_kWh=hot["known_supply_loss_kWh"],known_cooling_kWh=cool_e)
    stopped,_ = site_hot.step(a+timedelta(seconds=900),a+timedelta(seconds=1800),20.)
    _ok(stopped["it_kW"] is not None and all(stopped[k+"_valid_s"] == 0 and
        stopped["known_"+k+"_kWh"] is None for k in ("center","supply_loss")), "post-gap energy")
    passed("post-gap zero valid seconds and unknown energy")
    hot_n = jp_site.Site(biz,cat,dict(cfg,aux_kW=None),met,root)
    xx,_ = hot_n.step(a,a+timedelta(seconds=900),1500.)
    _ok(xx["cooling_valid_s"] == prefix and all(xx[k+"_valid_s"] == 0 and
        xx["known_"+k+"_kWh"] is None for k in ("center","supply_loss")), "auxiliary absent on prefix")
    passed("unknown auxiliary prevents partial total")
    _save(dest/"thermal_stop.json",dict(initial=cfg["initial"],first=hot,after=stopped,issues=alerts,
                                      raw=site_hot.raw,independent_check=dict(center_kWh=center_e,
                                      supply_loss_kWh=loss_e)))
    _save(dest/"checks.json",dict(tests=evidence,count=len(evidence),passed=True,
                                 site_modules=site.metadata,scope="same-day component tests with synthetic loads"))
    print("passed",len(evidence),dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--root",type=Path,default=REV.parents[2])
    opt=parser.parse_args()
    check(opt.out.resolve(),opt.root.resolve())
