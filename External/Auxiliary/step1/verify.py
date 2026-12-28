"""Reproduce delivery in a temporary directory. --psd is required for a fresh real PSD check."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
REVIEW = ROOT / "review"
KIT = REVIEW / "kit"
RESULTS = ROOT / "results"


def require(ok, label):
    if not ok:
        raise ValueError(label)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(*args):
    ret = subprocess.run([sys.executable, "-B", "-X", "utf8", *map(str, args)], cwd=ROOT,
                         capture_output=True, encoding="utf-8")
    if ret.returncode:
        raise RuntimeError(ret.stdout + ret.stderr)
    return ret.stdout


def integrity():
    seen = set()
    for line in (REVIEW / "delivery.sha256").read_text(encoding="utf-8").splitlines():
        digest, name = line.split("  ", 1)
        p = (ROOT / name).resolve(strict=True)
        require(p.is_relative_to(ROOT) and p not in seen and sha(p) == digest, name)
        seen.add(p)
    require({ROOT / k for k in ("auxiliary.py", "study.py", "review/acceptance.json",
                                "data/evidence.csv", "report.md", "verify.py")} <= seen, "incomplete manifest")
    with ZipFile(REVIEW / "External_Auxiliary_step1_研究执行包.zip") as z:
        require(len(z.namelist()) == 16, "kit size")
        for member in z.namelist():
            prefix, name = member.split("/", 1)
            require(prefix == "External_Auxiliary_step1" and z.read(member) == (KIT / name).read_bytes(), name)
            if name.startswith("data/"):
                require(z.read(member) == (ROOT / "inputs" / Path(name).name).read_bytes(), name)
    print(len(seen), "manifest entries and original kit verified")


def verify(psd=None):
    integrity()
    with TemporaryDirectory(prefix="auxiliary-") as td:
        temp = Path(td)
        run(KIT/"check_study.py", "--out", temp/"kit.json")
        require(read(temp/"kit.json") == read(REVIEW/"kit_01.json"), "package")
        run("-m", "unittest", "discover", "-s", "tests")
        run(KIT/"accept_api.py", "--step", ".", "--out", temp/"api.json")
        api = read(temp/"api.json")
        require(api["ok"] and api["passed"] == api["total"] == 77 and
                api["counts"] == read(REVIEW/"api_01.json")["counts"], "API")
        print("Local tests and all 77 API checks passed")
        if psd is None:
            print("PSD not rerun. Archived compatibility receipt only. Use --psd for a new check.")
        else:
            run(KIT/"check_psd.py", "--step", ".", "--psd", psd, "--out", temp/"psd.json")
            check = read(temp/"psd.json")
            require(check["ok"] and check["status"] == "verified" and
                    check["checks"] == read(REVIEW/"psd_01.json")["checks"], "PSD")
            print("Pinned PSD v1.0.0 verified")
        for n in ("01", "02"):
            name = "run_" + n
            run("study.py", "--data", KIT/"data", "--out", temp/name)
            for f in ("windows.csv", "summary.csv", "load.csv"):
                require(sha(temp/name/f) == sha(RESULTS/name/f), name + "/" + f)
            file = "audit_" + n + ".json"
            run("audit.py", "--data", KIT/"data", "--run", temp/name, "--out", temp/file)
            audit = read(temp/file)
            require(audit["ok"] and audit == read(REVIEW/file), file)
            print(name, "byte-identical,", audit["comparisons"], "decimal checks")
        run(KIT/"check_study.py", "--run", temp/"run_01", "--repeat", temp/"run_02",
            "--out", temp/"study.json")
        result = read(temp/"study.json")
        require(result["ok"] and result["mode"] == "study" and
                result == read(REVIEW/"study_01.json"), "rational study")
        run("estimate.py", "--data", "data", "--out", temp/"engineering.json")
        result = read(temp/"engineering.json")
        require(result["ok"] and result == read(RESULTS/"engineering_01.json"), "engineering arithmetic")
        print("Rational study and engineering arithmetic passed. Field validation pending.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--psd", type=Path)
    options = parser.parse_args()
    verify(options.psd.resolve(strict=True) if options.psd else None)
