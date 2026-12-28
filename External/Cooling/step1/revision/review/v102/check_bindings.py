"""In-memory negative controls. Actual files remain read only."""
from pathlib import Path
import importlib.util
import json
from unittest.mock import patch
import argparse

root=Path(__file__).resolve().parents[2]
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("--out",required=True,type=Path)
out=parser.parse_args().out
spec=importlib.util.spec_from_file_location("verify",root/"verify_v102.py")
audit=importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)
pre=audit.preflight()
correct=audit.batch("03","1.0.2",*pre)
results={}
doc=audit.doc
old=root/"review"/"v102_after_03"


def probe(name,fn,reason):
    try:
        fn()
    except ValueError as exc:
        if reason not in str(exc):
            raise
        results[name]=str(exc)
    else:
        raise ValueError("accepted changed data: "+name)


def changed(path):
    data=doc(path)
    if path==active:
        edit(data)
    return data


for key,active,edit,why in (
    ("prior metadata",root/"results/run_03/completed.json",lambda d:d.update(version="1.0.1"),"batch coverage"),
    ("modified input mapping",root/"results/run_03/completed.json",lambda d:d["inputs_sha256"].update({"data/it_day.csv":"different"}),"input mismatch"),
    ("other run receipt",old/"summary.json",lambda d:d.update(batch="run_04"),"after receipt"),
    ("other solver",old/"original_kit/model_files.json",lambda d:d.update({"cooling/model.py":"different"}),"source or export"),
    ("old audit",old/"independent.json",lambda d:d["manifest"].update(complete_manifest_sha256=audit.digest(root/"results/run_01/completed.json")),"independent reconstruction"),
    ("missing window filled",old/"link/connection.json",lambda d:d["sources"]["v02_gap_it"].update(calculated_windows=96),"IT input/output"),
    ("wrong upstream",old/"link/connection.json",lambda d:d.update(frozen_version="1.0.2"),"IT binding"),
):
    with patch.object(audit,"doc",changed):
        probe(key,lambda:audit.batch("03","1.0.2",*pre),why)

orig=audit.inventory
def inventory(p):
    rows=orig(p)
    rows["trace.csv"]="bad bytes"
    return rows

with patch.object(audit,"inventory",inventory):
    probe("modified exported bytes",lambda:audit.batch("03","1.0.2",*pre),"batch coverage")
with out.open("x",encoding="utf8",newline="\n") as stream:
    json.dump(dict(passed=True,method="In-memory fault injection into the verifier only, without editing the model or any file on disk.",
                   accepted_unchanged_files=len(correct),rejected=results),stream,indent=2)
    stream.write("\n")
print("Rejected",len(results),"simulated changes.")
