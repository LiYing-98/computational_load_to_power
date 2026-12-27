"""Read established receipts, compare cases by key and assemble the review index."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import sys

REV = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(REV))
from verify import counts, doc, digest, require, export_hashes, receipts


def comparison(review):
    result=[]
    for label,n,id_field,detail in [("clocks",26,"id","detail"),("contracts",53,"case","observed")]:
        tables=[]
        for name in ["before_01","after_01","after_02"]:
            raw=doc(review/name/(label+".json"))
            table={r[id_field]:r for r in raw["cases"]}
            require(len(raw["cases"])==len(table)==n,label+" duplicates")
            tables.append(table)
        prior,one,two=tables
        require(prior.keys()==one.keys()==two.keys() and one==two,label+" inconsistent")
        for k,p in prior.items():
            def encode(d):
                result=d[detail] if detail in d else {"unexpected_error":d["unexpected_error"]}
                return json.dumps(result,ensure_ascii=False,separators=(",",":"),allow_nan=False)
            result.append(dict(group=label,case=k,before=str(p["passed"]).lower(),
                          after_01=str(one[k]["passed"]).lower(),after_02=str(two[k]["passed"]).lower(),
                          before_details=encode(p),after_details=encode(one[k])))
    return result


def build():
    review=REV/"review"
    before=doc(review/"before_01/summary.json")
    require(before["phase"]=="before" and before["revision_checks_passed"] is None,"before status")
    case_rows=comparison(review)
    runs={}
    for no in ("01","02"):
        work=REV/"results"/("run_"+no)
        h=export_hashes(work)
        counts(work)
        receipts(no,h)
        current=review/("after_"+no)
        s=doc(current/"summary.json")
        require(s["kit"]==before["kit"] and s["prior_checks_ok"],"kit provenance")
        require(doc(current/"snapshot.json")==doc(review/"before_01/snapshot.json"),"original snapshot")
        day=doc(current/"legacy/day.json")
        probe=doc(current/"legacy/probe.json")
        flex=doc(current/"legacy/flex.json")
        unit_log=(current/"unit.log").read_text(encoding="utf8")
        runs_count=int(re.search(r"Ran (\d+) tests?",unit_log)[1])
        faults=doc(current/"faults/faults.json")["cases"]
        require(runs_count==51 and len(faults)==29 and all(x["passed"] for x in faults),"unit checks")
        require(probe["total"]==probe["passed"]==50 and flex["passed"] and flex["rows"]==273 and
                day["passed"] and day["trace_rows"]==69120 and day["window_rows"]==384,"legacy")
        audits=doc(review/("independent_"+no+".json"))
        special=audits["direct_reconstruction"]
        g=doc(current/"grids.json")
        require(g["passed_count"]==546 and g["issue_count"]==0,"grid checks")
        link=doc(review/("link_"+no)/"connection.json")
        require(link["projection_cells"]==1344 and link["sources"]["v02_gap_it"]["summary"]["E_pair_kWh"] is None,
                "IT gap or projection")
        runs[no]=dict(passed=True,version=doc(work/"completed.json")["version"],python=s["python"],
             outputs=len(h),export_manifest=h["completed.json"],source_manifest=s["model_manifest_sha256"],
             unit=runs_count,faults=len(faults),components=probe["passed"],day_rows=day["trace_rows"],
             windows=day["window_rows"],day_checks=day["checks"],primary_modes=len(day["metrics"]),
             original_flex=flex["rows"],special_checks={k:s["runs"][k]["matched"] for k in
                       ["contracts","clocks","grids","response","scenarios"]},
             grid_classifications=g["counts"],independent_receipt=digest(review/("independent_"+no+".json")),
             independent_grid_fields=sum(audits[x]["fields_compared"] for x in ("main","refined")),
             fixed_steps=special["fixed"]["fixed_steps"]["rows"],control_cycles=special["fixed"]["fixed_cycles"]["rows"],
             scenario_steps=special["shifted"]["steps"]["rows"],IT_coverage={k:v["calculated_windows"]
                                for k,v in link["sources"].items()},IT_audit=digest(review/("link_"+no)/"connection.json"))
    require(runs["01"]==runs["02"],"receipts differ")
    require(runs["01"]["IT_audit"]==digest(review/"link_default/connection.json"),"default IT path")
    protection=doc(review/"protection.json")
    portable=doc(review/"portable_01.json")
    repeat=doc(review/"repeat.json")
    require(protection["passed"] and portable["passed"] and repeat["passed"],"protection or replication")
    require(portable["independent_same"] and portable["recomputed_files"]==repeat["left_count"]==100,"isolation")
    require(all(digest(REV/k)==v for k,v in portable["inputs"].items()),"isolation source mismatch")
    with (review/"legacy_comparison.csv").open(encoding="utf8") as f:
        history=list(csv.DictReader(f))
    require(len(history)==45 and all(r["different_strings"]=="0" for r in history),"old values changed")
    report=doc(review/"report_numbers_01.json")
    require(report["passed"] and all(r["status"]=="ok" for r in doc(review/"api_examples_01.json")),"examples")
    info=dict(acceptance="PASS",revision_checks_passed=True,version="1.0.1",formal=False,
         program_checks="passed",scenario_reproduction="passed",review="待独立科研复审",
         field_accuracy_verified=False,firm_capacity_verified=False,freeze_authorized=False,
         published=False,baseline_commit=doc(review/"before_01/snapshot.json")["source"],
         source_difference="195/196 exact, remote placeholder test.txt absent locally, no changed public files",
         baseline_diagnostics={k:before["runs"][k]["matched"] for k in ("contracts","clocks")},
         checks_restored=sum(r["before"]=="false" and r["after_01"]=="true" for r in case_rows),
         runs=runs,all_exports_equal=True,isolated_full_repeat=portable["recomputed_files"],
         baseline_outputs_reconciled=len(history),byte_identical=sum(r["identical"]=="True" for r in history),
         common_values_checked=sum(int(r["shared_values"]) for r in history),
         old_files_verified=protection["original_count"],upstream_files_verified=protection["read_only_files"],
         IT_files_verified=protection["it_files"],report_table_values=report["numeric_cells"],
         incomplete_real_world_evidence=["No field accuracy measurement","No contractual response validation"])
    return info,case_rows


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--summary",type=Path,required=True)
    cli.add_argument("--cases",type=Path,required=True)
    args=cli.parse_args()
    if args.summary.exists() or args.cases.exists():
        raise ValueError("new files required")
    info,cases=build()
    with args.summary.open("x",encoding="utf8",newline="\n") as f:
        json.dump(info,f,indent=2,ensure_ascii=False,allow_nan=False)
        f.write("\n")
    with args.cases.open("x",encoding="utf8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(cases[0]),lineterminator="\n")
        w.writeheader()
        w.writerows(cases)
    print("Acceptance collected",info["acceptance"],len(cases),"paired diagnostic records")
