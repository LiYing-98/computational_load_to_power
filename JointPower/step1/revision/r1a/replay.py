"""Rebuild strict R1a, without writing to original Step1 data, code or results."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ORIG = HERE.parents[1]
KIT = HERE/"sources/execution/JointPower_step1"
DATA = KIT/"data"


def require(value, label):
    if not value:
        raise ValueError(label)


def read(p):
    with p.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, strict=True))


def table(p, rows):
    with p.open("x", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def save(p, payload):
    with p.open("x", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, allow_nan=False, indent=2)


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def input250(path):
    path.mkdir()
    for name in ("demand.csv", "profile_grid.csv", "weather.csv", "layout.json", "train_states.csv"):
        shutil.copyfile(DATA/name, path/name)
    site=json.loads((DATA/"site.json").read_bytes())
    site["e7_reference"] = None
    save(path/"site.json",site)
    sample = next(r for r in read(DATA/"cases.csv") if r["case_id"]=="E3")
    req = json.loads((DATA/sample["train_json"]).read_bytes())
    for j in req["jobs"]:
        j["scenario"].update(Rp_W=250, basis="R1b-3 controlled sensitivity only, 250 W per active Kestrel host replaces M0 Rp; AC boundary, no site validation")
    save(path/"train_250.json",req)
    table(path/"cases.csv", [dict(sample, case_id="R250", train_json="train_250.json", Rp_W=250)])
    save(path/"source.json",dict(source="JointPower_step1 专项修订任务书 R1b-3，原 E3 人工日程",
        hardware="Kestrel_EPYC9554x2_H100x4", applies_to="active",
        boundary="单台全部交流进线减去 G 和 RAPL 双顶层 Cp，含适用机内损耗",
        evidence="敏感性，未实测，不使用混合推理组平均值", rule="替换 Rp 一次"))


def run(folder, root, baseline):
    require(folder.is_relative_to(HERE) and folder!=HERE, "select a fresh subdirectory under r1a")
    folder.mkdir(parents=True)
    review=folder/"review"
    review.mkdir()
    env=dict(os.environ, JOINTPOWER_ROOT=str(root), JOINTPOWER_DATA=str(DATA),
             PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1", TMP=str(folder), TEMP=str(folder))
    def execute(tag, *args):
        cmd=[sys.executable,"-B","-X","utf8",*map(str,args)]
        print(tag, flush=True)
        result=subprocess.run(cmd,cwd=HERE,env=env,capture_output=True)
        with (review/(tag+".log")).open("xb") as f:
            f.write(result.stdout+b"\n"+result.stderr)
        with (review/"commands.jsonl").open("a",encoding="utf-8") as f:
            print(json.dumps(dict(tag=tag,command=cmd,exit_code=result.returncode,
                                  sha256=sha(review/(tag+".log"))),ensure_ascii=False),file=f)
        require(result.returncode==0, f"{tag} failed; see {tag}.log")
        return result.stdout + result.stderr
    original=json.loads((HERE/"audit/original.json").read_bytes())
    for name,digest in original.items():
        if "/" in name:
            require(sha(HERE/name)==digest,f"original helpers/tests/input changed: {name}")
    info=dict(python=sys.version, platform=sys.platform,
              source={p.name:sha(p) for p in sorted(HERE.glob("*.py"))},
              tests={p.name:sha(p) for p in sorted((HERE/"tests").glob("*.py"))},
              baseline=str(baseline),root=str(root))
    save(review/"run.json",info)
    text=execute("original_tests","-m","unittest","discover","-s","tests","-v")
    require(b"Ran 28 tests" in text and b"OK" in text, "original suite incomplete")
    for name in ("run_01","run_02"):
        execute(name,"study.py","--root",root,"--data",DATA,"--out",folder/name)
    execute("original_accept",KIT/"accept_results.py","--run",folder/"run_01","--repeat",folder/"run_02",
            "--out",review/"accept.json")
    execute("original_chain","review/check_chain.py","--first",folder/"run_01","--repeat",folder/"run_02",
            "--out",review/"chain.json")
    input250(folder/"input250")
    execute("rp250","study.py","--root",root,"--data",folder/"input250","--out",folder/"rp250")
    execute("accept_extra","accept_extra.py","--out",folder,"--root",root,"--baseline",baseline)
    require(info["source"]=={p.name:sha(p) for p in sorted(HERE.glob("*.py"))},"code changed")
    print("R1a OK",folder)


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--out",required=True,type=Path)
    cli.add_argument("--root",type=Path,default=ORIG/"upstream")
    cli.add_argument("--baseline",type=Path,default=ORIG/"results")
    opt=cli.parse_args()
    run(opt.out.resolve(),opt.root.resolve(),opt.baseline.resolve())

