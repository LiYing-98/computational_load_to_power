"""Re-run the supplied black-box checker, independent batch export and local tests."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parent
KIT_SHA = "690d24c04a3b25caf5e3ec921fbb6c208629564a952ab129963883b5e73d5613"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True, help="new output folder")
    p.add_argument("--repo", type=Path, help="optional: use local original V0.2 exports")
    a = p.parse_args()
    base = a.out.resolve()
    out = base/"results"
    audit = base/"audit"
    if out.exists() and any(out.iterdir()) or (audit/"checks").exists() or (audit/"验收记录.json").exists():
        p.error("请指定新输出目录")
    audit.mkdir(exist_ok=True, parents=True)
    archive = ROOT/"review/input_kit.zip"
    if hashlib.sha256(archive.read_bytes()).hexdigest() != KIT_SHA:
        p.error("执行包与原始交付摘要不符")
    log = {"python":platform.python_version(), "kit_sha256":KIT_SHA, "steps":[], "status":"RUNNING"}
    with tempfile.TemporaryDirectory() as temp:
        with zipfile.ZipFile(archive) as z:
            z.extractall(temp)
        kit = Path(temp)/"External/IT/step1"
        checker = kit/"checks/check.py"
        def execute(label, *args):
            cmd = [sys.executable, "-B", "-X", "utf8", *map(str,args)]
            r = subprocess.run(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               env=dict(os.environ, PYTHONIOENCODING="utf-8"), encoding="utf8")
            def short(s):
                mappings = [(kit,"$KIT"), (ROOT,"$MODULE"), (base,"$OUT")]
                if a.repo:
                    mappings.append((a.repo.resolve(),"$REPO"))
                for path, replacement in sorted(mappings, key=lambda x:-len(str(x[0]))):
                    token = str(path)
                    s = s.replace(token.replace("\\", "\\\\"), replacement).replace(token, replacement)
                return s
            log["steps"].append(dict(name=label, command=["python"]+[short(v) for v in cmd[1:]],
                                     returncode=r.returncode, output=short(r.stdout)))
            print(label, r.returncode, short(r.stdout)[:360])
            if r.returncode:
                log["status"]="FAIL"
                (audit/"验收记录.json").write_text(json.dumps(log,ensure_ascii=False,indent=2),encoding="utf8")
                raise SystemExit(r.returncode)

        execute("preflight",checker)
        execute("single",ROOT/"external.py")
        execute("study",ROOT/"study.py","--out",out,*(["--repo",a.repo.resolve()] if a.repo else []))
        execute("forecast_csv",ROOT/"batch.py","--input",kit/"data/server_day.csv",
                "--profile","demo32","--out",out/"export.csv")
        execute("model",checker,"--module",ROOT/"external.py","--out",audit/"checks")
        execute("export",checker,"--export",out/"export.csv")
        execute("unittest","-m","unittest","discover","-s","tests","-v")
        execute("figure",ROOT/"tools/figure.py",out)
        if (out/"export.csv").read_bytes() != (out/"demo.csv").read_bytes():
            raise ValueError("独立 CLI 导出与正式程序 demo 结果不一致")
        with (audit/"checks/rows.csv").open(encoding="utf-8-sig",newline="") as f:
            checks = list(csv.DictReader(f))
        with (audit/"checks/daily.csv").open(encoding="utf-8-sig",newline="") as f:
            daily = {r["case"]:r for r in csv.DictReader(f)}
        with (out/"scenarios.csv").open(encoding="utf-8-sig",newline="") as f:
            scenarios = list(csv.DictReader(f))
        for row in scenarios:
            control = daily[row["case"]]
            for key, field in (("it_day_kWh","day_it_kWh"),("mean_it_kW","mean_it_kW"),
                               ("peak_15min_it_kW","peak_15min_it_kW"),("valid_it_s","valid_it_seconds")):
                x,y=row[key],control[field]
                if not (x==y or x and y and abs(float(x)-float(y)) <= 1e-6):
                    raise ValueError(f"{row['case']}: {key} differs from checker")
        if len(checks)!=714 or any(t["check"]!="PASS" for t in checks) or len(scenarios)!=7:
            raise ValueError("核对数量不符")
        log.update(status="PASS", passed_calls=len(checks), boundary_cases=sum(
            t["case"].startswith("edge_") for t in checks), scenarios_crosschecked=len(scenarios),
            cli_matches_demo=True, used_local_repo=bool(a.repo))
        with (audit/"验收记录.json").open("x",encoding="utf8") as f:
            json.dump(log,f,ensure_ascii=False,indent=2)
        print("PASS: complete verification including exported file and all seven daily summaries.")

if __name__=="__main__":
    main()
