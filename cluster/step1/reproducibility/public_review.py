"""Offline public-release check. Does not require the private execution package."""
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def table(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, strict=True))


def require(condition, label):
    if not condition:
        raise ValueError(label)


def main():
    manifest = table(ROOT / "reproducibility/manifest.csv")
    covered = set()
    for row in manifest:
        path = (ROOT / row["path"]).resolve()
        require(path.is_relative_to(ROOT) and path not in covered, row["path"])
        require(path.stat().st_size == int(row["bytes"]) and sha(path) == row["sha256"], row["path"])
        covered.add(path)
    local = ROOT / "reproducibility/local_manifest.csv"
    receipt = json.loads((ROOT / "audit/offline_review.json").read_bytes())
    require(sha(local) == receipt["manifest_sha256"] and receipt["exit"] == 0, "local receipt")
    for item in table(local):
        if item["path"].startswith(("results/", "src/", "examples/", "figures/", "tests/")):
            require(sha(ROOT / item["path"]) == item["sha256"], item["path"])
    tmp = ROOT / ".runtime"
    tmp.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=tmp) as name:
        out = Path(name)

        def call(*args):
            subprocess.run([sys.executable, "-B", "-S", "-X", "utf8", *args],
                           cwd=ROOT, check=True, stdout=subprocess.DEVNULL)

        call("-m", "src.study", "--out", out)
        call("src/history.py", "--snapshot-only", "--out", out)
        call("-m", "tests.random_check", "--out", out / "audit/random.json")
        suite = out / "audit/suite_03"
        for source, dest in (("reproducibility/cases.jsonl", "cases.jsonl"),
                             ("examples/day.jsonl", "day.csv"),
                             ("examples/transitions.jsonl", "transitions.jsonl"),
                             ("examples/gap.jsonl", "gap.jsonl")):
            call("run.py", "batch", "--input", source, "--grid", "examples/upstream/profile_grid.csv",
                 "--output", suite / dest, "--format", Path(dest).suffix[1:])
        check = json.loads((ROOT / "audit/rebuild.json").read_bytes())["comparison"]
        for row in check:
            require(sha(out / row["path"]) == sha(ROOT / row["path"]) == row["delivered"], row["path"])
        require(len(check) == 28, "replay coverage")
        cases = [json.loads(x) for x in (suite / "cases.jsonl").read_text("utf8").splitlines()]
        require(len(cases) == 63 and all(not x["formal"] for x in cases), "case coverage")
        statuses = {r["id"]: r["status"] for r in table(ROOT / "audit/acceptance.csv")}
        require(len(statuses) == 29 and statuses["D05"] == "BLOCKED" and
                list(statuses.values()).count("PASS") == 28, "acceptance")
        print(json.dumps(dict(public_replay="PASS", sha256_files=len(covered),
                              identical_rebuilt_files=len(check), cases=len(cases),
                              windows=len(table(suite / "day.csv")) + sum(
                                  len((suite / f).read_text("utf8").splitlines())
                                  for f in ["transitions.jsonl", "gap.jsonl"]),
                              formal=False, field_accuracy="BLOCKED")))


if __name__ == "__main__":
    main()
