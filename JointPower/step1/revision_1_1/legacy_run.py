"""Isolated copies of J's read-only strict replay and facility tests.

The parent imports run_all.  Child processes never load a planning GPU runtime.
The archived results are not inputs to prediction.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import timedelta
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import traceback

N = Path(__file__).resolve().parent
J = N.with_name("revision")
ROOT = N.parents[2]
STRICT = J / "r1a"
UPSTREAM = J.parent / "upstream"
BASELINE = J.parent / "results"
FIXTURE = Path("sources/kit/fixtures/mini_2h")
SITE_ARCHIVE = J / "site_evidence/verify_03"
SITE_FILES = ("site_checks.py", "jp_train.py", "jp_site.py", "jp_io.py", "jp_metrics.py",
              "sources/kit/checks/check_business.py")
SITE_PARTS = ("server", "shared", "it", "cooling", "other_aux", "supply_loss", "center")


def read(p):
    return json.loads(p.read_bytes())


def rows(p):
    with p.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, strict=True))


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def dump(p, data):
    with p.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")


def require(test, context):
    if not test:
        raise AssertionError(context)


def stage(src, work, sources):
    """Only files used by the legacy subprocesses are staged."""
    index = {}
    for name in sorted(sources):
        path = (src/name).resolve(strict=True)
        require(path.is_relative_to(src) and not Path(name).is_absolute(), name)
        token = sha(path)
        copy = work/name
        copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, copy)
        require(sha(copy) == token, name)
        index[name] = token
    return index


def execute(out, tag, work, *args):
    cmd = [sys.executable, "-B", "-X", "utf8", *map(str, args)]
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1",
               TMP=str(work), TEMP=str(work), TMPDIR=str(work))
    env.pop("PYTHONPATH", None)
    with (out/(tag+".log")).open("xb") as stream:
        p = subprocess.run(cmd, env=env, cwd=work, stdout=stream, stderr=subprocess.STDOUT)
    dump(out/(tag+".json"), dict(cwd=str(work), command=cmd, exit_code=p.returncode,
                                 log_sha256=sha(out/(tag+".log"))))
    p.check_returncode()


def strict_probe(out):
    """Repeat the original T02 mutation and preserve both sides of its first call."""
    work = Path.cwd()
    os.environ.update(JOINTPOWER_ROOT=str(UPSTREAM),
                      JOINTPOWER_DATA=str(work/"sources/execution/JointPower_step1/data"))
    sys.path[:0] = [str(work), str(work/"tests")]
    import test_inference
    require(Path(test_inference.inference.__file__).resolve() == work/"inference.py", work)
    test = test_inference.InferenceTests("test_T02_unsupported_and_preserved")
    try:
        test.setUp()
        test.demand[0]["A"] = "0.10"
        test.replace_demand(test.demand)
        day = test.calculate("unsupported")
        raw = test.temp/"unsupported"

        def first(table):
            with (raw/table).open(encoding="utf-8") as f:
                return json.loads(next(f))

        dump(out/"strict_010.json", dict(input=test.demand[0], first=day[0], windows=len(day),
             missing_slots=[x["slot"] for x in day if x["infer_kW"] is None],
             request=first("requests.jsonl"), response=first("responses.jsonl"), call=read(raw/"call.json")))
    finally:
        test.doCleanups()


def thermal_probe(out):
    """Observe J's unmodified site.step and ledger, including the following window."""
    work = Path.cwd()
    sys.path.insert(0, str(work))
    import site_checks
    import jp_metrics
    for module in (site_checks, site_checks.jp_site, jp_metrics):
        require(Path(module.__file__).resolve().parent == work, module.__file__)
    biz, catalog, site, weather = site_checks.fixture()
    dump(out/"fixture.json", dict(manifest=biz["manifest"], hosts=biz["hosts"],
         host_states=biz["host_states"], profiles=catalog["profiles"], site=site, weather=weather))
    for tag, power in (("inside", 1500.), ("near_end", 976.5), ("end", 976.)):
        model = site_checks.jp_site.Site(biz, catalog, site, weather, ROOT)
        readings = []
        for server in (power, 20.):
            start = model.cursor
            stop = start + timedelta(seconds=900)
            row, issues = model.step(start, stop, server)
            # No fabricated decompositions of the imposed server demand.
            segment = {k+"_kW": None for k in jp_metrics.PARTS}
            segment.update(row, server_kW=server, duration_s=900)
            ledger = jp_metrics.ledger([segment])
            readings.append(dict(start=start.isoformat(), end=stop.isoformat(),
                                 row=row, issues=issues, next_state=model.state,
                                 ledger={k:ledger[k] for k in SITE_PARTS}))
        dump(out/(tag+".json"), dict(readings=readings, raw=model.raw, first_failure=model.failure))


def run_strict(out, work):
    audit = read(STRICT/"audit/original.json")
    names = {p.name for p in STRICT.glob("*.py")} | {"audit/original.json"}
    names.update(name for name in audit if "/" in name)
    staged = stage(STRICT, work, names)
    dump(out/"sources.json", staged)
    registered = rows(UPSTREAM/"files.csv")
    require(registered and all(sha(UPSTREAM/r["path"]) == r["sha256"] for r in registered),
            "strict upstream manifest mismatch")
    dump(out/"upstream.json", dict(manifest="JointPower/step1/upstream/files.csv",
                                   sha256=sha(UPSTREAM/"files.csv"), verified=len(registered)))
    execute(out, "probe", work, __file__, "strict", out)
    batch = work/"o"
    try:
        execute(out, "replay", work, work/"replay.py", "--root", UPSTREAM,
                "--baseline", BASELINE, "--out", batch)
    finally:
        if (batch/"review").is_dir():
            shutil.copytree(batch/"review", out/"review")
    digests = {r["table"]:sha(batch/r["table"]) for r in rows(batch/"review/tables.csv")}
    dump(out/"rebuilt_sha256.json", digests)
    records = []
    for name in ("run_01", "run_02"):
        windows = [r for r in rows(batch/name/"windows.csv") if r["case_id"] == "E3"]
        daily = [r for r in rows(batch/name/"daily.csv") if r["case_id"] == "E3"]
        records.append(dict(batch=name, daily=daily, windows=[
            {k:r[k] for k in ("slot", "start", "duration_s", "center_kW", "center_kWh", "valid_s")}
            for r in windows]))
    dump(out/"E3.json", records)


def run_site(out, work):
    names = set(SITE_FILES)
    for folder in ("business", "site"):
        names.update(p.relative_to(J).as_posix() for p in (J/FIXTURE/folder).glob("*") if p.is_file())
    staged = stage(J, work, names)
    dump(out/"sources.json", staged)
    pins = read(ROOT/"step8_exp_1_2/revision/adapter_pins.json")
    for name in SITE_FILES[1:]:
        p = (J/name).relative_to(ROOT).as_posix()
        expected = (pins["bindings"]["metrics_v1.py"]["original"]
                    if name == "jp_metrics.py" else pins["files"][p])
        require(staged[name] == expected, name)
    archive = read(SITE_ARCHIVE/"checks.json")
    for p, digest in archive["site_modules"]["sources"].items():
        require(sha(ROOT/p) == digest, p)
    try:
        execute(out, "suite", work, work/"site_checks.py", "--root", ROOT, "--out", work/"o")
    finally:
        if (work/"o").is_dir():
            shutil.copytree(work/"o", out/"verify_33")
        execute(out, "probe", work, __file__, "thermal", out)


def run_all(out):
    require(out.is_relative_to(N) and out != N and not out.exists(), str(out))
    out.mkdir(parents=True)
    scratch = N/"_work"
    scratch.mkdir(exist_ok=True)
    require(scratch.resolve().is_relative_to(N), scratch)

    def job(tag, runner):
        target = out/tag
        target.mkdir()
        try:
            with TemporaryDirectory(dir=scratch, prefix="legacy_") as tmp:
                runner(target, Path(tmp).resolve())
        except Exception:
            (target/"error.log").write_text(traceback.format_exc(), encoding="utf-8")

    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(job, tag, runner) for tag, runner in
                (("r1a", run_strict), ("site", run_site))]
        for task in jobs:
            task.result()


if __name__ == "__main__":
    mode, folder = sys.argv[1:]
    output = Path(folder).resolve()
    require(output.is_relative_to(N) and Path.cwd().is_relative_to(N/"_work"), output)
    {"strict":strict_probe, "thermal":thermal_probe}[mode](output)
