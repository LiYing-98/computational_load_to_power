"""Read-only checks on the CPU step 3 public bundle. Python 3.10+, standard library."""
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import statistics as stat
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parents[1]

def check(condition, label):
    if not condition:
        raise ValueError(label)

def load(path):
    return json.loads((ROOT/path).read_bytes())

def rows(path):
    with (ROOT/path).open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))

def index(path, key):
    data = rows(path)
    by_id = {r[key]: r for r in data}
    check(len(data) == len(by_id) and "" not in by_id, path)
    return by_id

def close(a, b, label):
    check(math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=1e-8), label)

def quantile(values, q):
    ordered = sorted(values)
    position = q*(len(values)-1)
    left = math.floor(position)
    return ordered[left]+(position-left)*(ordered[math.ceil(position)]-ordered[left])

def main():
    manifest = load("reproducibility/public_manifest.json")["files"]
    links = 0
    for name, digest in manifest.items():
        file = (ROOT/name).resolve()
        check(file.is_relative_to(ROOT) and sha256(file.read_bytes()).hexdigest() == digest, name)
        if file.suffix == ".md":
            for link in re.findall(r"\]\(([^)]+)\)", file.read_text(encoding="utf-8-sig")):
                u = urlparse(link)
                if u.scheme or not u.path:
                    continue
                dest = (file.parent/unquote(u.path)).resolve()
                check(dest.is_relative_to(ROOT) and dest.is_file(), (name, link))
                links += 1
    runs = index("02_data_audit/run_master.csv", "run_id")
    paper = index("02_data_audit/literature_summary_master.csv", "summary_id")
    sample = index("analysis_runs.csv", "run_id")
    norm = index("analysis_literature.csv", "summary_id")
    check(Counter(r["branch"] for r in runs.values()) == {"B":6077,"P-H":2433,"P-U":373}, "branches")
    check(all(r["is_primary_online"] == r["is_primary_offline"] == "False" for r in runs.values()), "primary")
    check({k for k,r in runs.items() if r["eligible_description"] == "True"} == sample.keys(), "sample IDs")
    check(Counter(r["source_id"] for r in sample.values()) == {"S01":9, "S03":274, "S09":2424}, "sample counts")
    check(all(not r["cpu_W"] for k,r in runs.items() if k not in sample), "excluded power")
    check(len(paper)==15 and len(norm)==10 and {k for k,r in paper.items() if r["branch"]=="V-S"} == norm.keys(), "version")
    check(rows("03_amplitude_analysis/normalized_power.csv")==list(norm.values()), "normalization copy")
    groups = defaultdict(dict)
    for k,r in sample.items():
        check(all(runs[k][field]==value for field,value in r.items()), k)
        check(r["label_status"]=="proxy_only" and float(r["cpu_W"])>0, k)
        groups[r["source_id"]+"_"+r["mode"]][k] = float(r["cpu_W"])
    for k,r in paper.items():
        groups["S02_"+r["version"]+"_"+r["model"]][k] = float(r["cpu_W"])
        if k in norm:
            t = norm[k]
            check(r["version"]=="v2" and t["training_eligible"]=="False" and t["branch"]=="V-S", k)
            check(t["model"] == r["model"] and t["req_s"] == r["req_s"] and r["socket_count"]=="2", k)
            cpu = float(r["cpu_W"])
            for field, expected in {"cpu_W":cpu,"T_sum_W":660,"K_sum":96,"alpha_TDP":cpu/660,
                                    "per_socket_W":cpu/2,"W_per_physical_core":cpu/96}.items():
                close(t[field], expected, (k,field))
    stats = index("03_amplitude_analysis/platform_summary.csv", "group")
    check(groups.keys()==stats.keys() and len(stats)==9, "groups")
    for g,obs in groups.items():
        v = list(obs.values())
        values = {"n":len(v),"min_W":min(v),"max_W":max(v),"mean_W":stat.mean(v),
                  "median_W":stat.median(v),"sd_W":stat.stdev(v)}
        for q in [10,25,75,90]:
            values[f"p{q}_W"] = quantile(v, q/100)
        for field, expected in values.items():
            close(stats[g][field], expected, (g,field))
    members = rows("05_reference/reference_members.csv")
    refs = index("05_reference/cpu_amplitude_reference.csv","reference_id")
    check(len(refs)==8 and len(members)==2717, "references")
    check({(r["reference_id"],r["record_id"]) for r in members} ==
          {(g,k) for g in refs for k in groups[g]}, "reference membership")
    for g,r in refs.items():
        close(r["value_W"],stats[g]["median_W"],g)
    for r in members:
        close(r["statistical_weight"], 1/len(groups[r["reference_id"]]), r["record_id"])
    gate = load("04_model_evaluation/model_feasibility.json")
    check(gate["level"]=="D0" and gate["online_VR"]==gate["offline_VR"]==gate["folds"]==0, "D0")
    check(not gate["trained"] and gate["holdout_metrics"] is None and not gate["engineering_approval"], "abstention")
    check(not rows("04_model_evaluation/split_manifest.csv"), "no folds")
    print(json.dumps(dict(status="passed", hashes=len(manifest), relative_links=links, runs=len(runs),
                          proxies=len(sample), paper_v2=len(norm), groups=len(stats), members=len(members),
                          evidence=gate["level"], trained=gate["trained"])))

if __name__=="__main__":
    main()
