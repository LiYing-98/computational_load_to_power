"""Verify an unpacked review copy offline without running upstream code."""
from pathlib import Path
import hashlib
import json
import csv
import math
import sys
from run import read, readrows, save, DATA

ROOT=Path(__file__).resolve().parent
RV=ROOT/"review"
MANIFEST=RV/"SHA256SUMS.txt"


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def check(ok,key):
    if not ok:
        raise ValueError(key)


def gate():
    out=dict(model="cooling2/2.0.0", formal=False, research_review="pending", program="pass",
             synthetic_annual="pass", independent_equipment="pending", site_applicability="pending",
             in_scope_independent_device_points=0, complete_years={}, restarts={}, rebuild_files={})
    original=read(RV/"legacy_01/summary.json")
    check(original["passed"] and original["upstream_unchanged"],"legacy")
    dx=read(RV/"dx_01/repeat_02/summary.json")
    check(dx["passed"],"DX")
    for name in ("settings2.py","cooling2.py"):
        check(sha(ROOT/name)==dx["sha256"]["step2/"+name],"DX source "+name)
    check(read(RV/"preservation.json")["exact"],"preservation")
    check(read(RV/"r1b.json")["within_tolerance"],"site")
    check(read(RV/"check_probes_run.json")["exit"]==0,"probe")
    check(read(RV/"probes_actual.json")==read(RV/"probes_final.json"),"probe output")
    out.update(probe_groups=len(read(RV/"probes_actual.json")),R1b=read(RV/"r1b.json"))
    check(out["probe_groups"]==9,"groups")
    tests=read(RV/"final_checks_02.json")
    check("Ran 23 tests" in tests["commands"][0]["stderr"],"unit tests")
    out["additional_tests"]=23
    for part in ("fixed","capacity","sensitivity","seasons","checks_02"):
        result=read(RV/f"final_{part}.json")
        check(result["ok"] and not result["failures"] and all(job["exit"]==0 for job in result["commands"]),part)
        out["rebuild_files"][part]=len(result["comparisons"])
    for name in ("fixed","capacity"):
        root=ROOT/"results"/name
        annual=read(root/"summary.json")
        a=read(RV/(name+"_audit.json"))
        check(a["ok"] and a["first_failure"] is None and a["counts"]["steps"]==6307200, name)
        check(annual["complete"] and annual["IT_kWh"]==3942000 and annual["valid_s"]==31536000,name)
        for period,n in (("quarter",35040),("hourly",8760),("monthly",12)):
            rows=readrows(root/(period+".csv"))
            check(len(rows)==n,period)
            for k in ["E_cool_kWh","E_DX_kWh","E_FC_kWh","Q_cool_kWh","FC_s","DX_s","switches","protections"]:
                check(abs(math.fsum(float(x[k]) for x in rows)-annual[k]) <= 1e-6,k)
        out["complete_years"][name]=dict(annual,independent_steps=a["counts"]["steps"],
             max_step_power_abs_kW=a["max_abs"]["steps"]["P_cool_kW"]["abs"],
             heat_residual_kWh=a["heat"]["independent_load_vs_reported_removal"]["residual_kWh"])
        out["restarts"][name]={}
        for how,n in (("daily",364),("monthly",11)):
            v=read(RV/"restarts"/name/how/"comparison.json")
            check(v["ok"] and v["restarts"]==n and v["matched"]==35040 and v["max_abs"]==0,how)
            out["restarts"][name][how]=n
    z=read(RV/"seasonal_audit.json")
    check(z["ok"] and z["steps"]==311040 and len(z["scenarios"])==6,"seasonal")
    out["seasonal_steps"]=z["steps"]
    sens=readrows(ROOT/"results/sensitivity/cases.csv")
    check(len(sens)==14 and all(int(x["hours"])==8760 for x in sens),"sensitivity")
    out["sensitivity_cases"]=len(sens)
    out["different_hours"]=len(readrows(RV/"different_hours.csv"))
    out["capacity_minus_fixed_kWh"]=out["complete_years"]["capacity"]["E_cool_kWh"]-out["complete_years"]["fixed"]["E_cool_kWh"]
    out["closed_development_mismatch"]=dict(before="review/final_checks.json",after="review/final_checks_02.json",
                                            reason="binding cap release inside a control interval")
    return out


if __name__=="__main__":
    report=gate()
    if sys.argv[1:]==["--record"]:
        save(RV/"acceptance.json",report)
        files=sorted(p for p in ROOT.rglob("*") if p.is_file() and "__pycache__" not in p.parts and
                     not p.name.startswith("External_Cooling_step2_review_"))
        with MANIFEST.open("x",encoding="utf8",newline="\n") as f:
            for p in files:
                f.write(sha(p)+"  "+p.relative_to(ROOT).as_posix()+"\n")
    check(report==read(RV/"acceptance.json"),"acceptance summary")
    lines=MANIFEST.read_text(encoding="utf8").splitlines()
    for line in lines:
        digest,rel=line.split("  ",1)
        check(sha(ROOT/rel)==digest,rel)
    print("PASS",len(lines),"file hashes, both annual audits, legacy, tests, restart, seasonal and rebuilt results")
