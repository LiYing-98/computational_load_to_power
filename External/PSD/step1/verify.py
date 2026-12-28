"""Read-only verification of the delivery, with fresh outputs in a temporary directory."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

STEP = Path(__file__).resolve().parent
REVIEW = STEP / "review"
RESULTS = STEP / "results"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(p):
    return json.loads(p.read_text(encoding="utf-8"))


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def execute(*args):
    p = subprocess.run([sys.executable, "-B", "-X", "utf8", *args], cwd=STEP,
                       capture_output=True, text=True, encoding="utf-8")
    if p.returncode:
        raise RuntimeError(p.stdout + "\n" + p.stderr)
    return p.stdout


def verify():
    lines = (REVIEW / "delivery.sha256").read_text(encoding="utf-8").splitlines()
    seen = set()
    for line in lines:
        expected, key = line.split("  ", 1)
        p = (STEP / key).resolve(strict=True)
        require(p.is_relative_to(STEP) and p not in seen and digest(p) == expected, key)
        seen.add(p)
    require({STEP / name for name in ("psd.py", "study.py", "report.md", "verify.py",
                                       "review/api_01.json", "review/study_01.json")} <= seen,
            "missing required files")
    print(len(seen), "delivery entries matched")
    with ZipFile(REVIEW / "External_PSD_step1_研究执行包.zip") as kit:
        for key in kit.namelist():
            require(kit.read(key) == (REVIEW / key).read_bytes(), "kit: " + key)
            if key.startswith("data/"):
                require(kit.read(key) == (STEP / "inputs" / Path(key).name).read_bytes(), key)
    require(json.loads(execute(REVIEW / "check_study.py"))["ok"], "kit self-check")
    with TemporaryDirectory(prefix="psd-") as folder:
        temp = Path(folder)
        execute("-m", "unittest", "discover", "-s", "tests")
        execute("anchors.py", "--out", temp / "anchors.json")
        anchors = read(temp / "anchors.json")
        require(anchors["ok"] and anchors == read(RESULTS / "anchors_01.json"), "anchors")
        execute(REVIEW / "accept.py", "--step", STEP, "--out", temp / "api.json")
        a = read(temp / "api.json")
        reference = read(REVIEW / "api_01.json")
        require(a["ok"] and a["passed"] == a["total"] == 93 and a["groups"] == reference["groups"],
                "API acceptance")
        for key, value in reference["source_sha256"].items():
            require(value == a["source_sha256"].get(key), "source: " + key)
        print("Unit tests, manual anchors, perturbations and 93 API cases passed")
        for n in ("01", "02"):
            name = "run_" + n
            execute("study.py", "--data", STEP / "inputs", "--out", temp / name)
            for file in ("day.csv", "partial.json", "sensitivity.csv"):
                require(digest(temp / name / file) == digest(RESULTS / name / file), name + "/" + file)
            balance = "balance_" + n + ".json"
            execute("audit.py", "--data", STEP / "inputs", "--run", temp / name, "--out", temp / balance)
            report = read(temp / balance)
            require(report["ok"] and report == read(REVIEW / balance), balance)
            print(name, "matched 3 exports and", report["comparison_count"], "rational checks")
        execute(REVIEW / "check_study.py", "--run", temp / "run_01", "--repeat", temp / "run_02",
                "--out", temp / "study.json")
        result = read(temp / "study.json")
        require(result["ok"] and result["phase"] == "review" and result == read(REVIEW / "study_01.json"),
                "study acceptance")
        print("Repeat exports identical. Technical verification only. Research review pending.")


if __name__ == "__main__":
    verify()
