"""Re-run the revision checks without updating any prior research or baseline."""
import csv
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import platform
import subprocess
import sys

from audit import AFTER, BEFORE, EXPECTED, HERE, OUT, ROOT, save, sha, verify


def read(path):
    return json.loads(path.read_bytes())


def require(ok, label):
    if not ok:
        raise RuntimeError(label)


def check():
    require(sys.flags.optimize == 0, "run without -O")
    baseline = read(BEFORE)
    require(not baseline["live_pins_unavailable_or_changed"], "incomplete local upstream registry")
    require(verify() == len(baseline["files"]), "incomplete initial inventory")
    versions = {k:version(k) for k in ("numpy","pandas","pyarrow","scikit-learn","scipy","joblib","matplotlib")}
    require(versions["scikit-learn"] == "1.7.2", "requires scikit-learn 1.7.2")
    receipt = OUT / "acceptance.json"
    save(receipt, {"status":"running"})
    scripts = ("test_planning.py", "test_adapters.py", "check_scan.py", "evaluate_history.py",
               "plot_curves.py", "check_joint.py")
    log = []
    for script in scripts:
        print("Checking", script, flush=True)
        process = subprocess.run([sys.executable, "-B", "-X", "utf8", str(HERE / script)],
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=ROOT,
                                 encoding="utf8", errors="replace")
        log.append(script + "\n" + process.stdout.strip().replace(str(ROOT), "<repo>"))
        (OUT / "verification.log").write_text("\n\n".join(log)+"\n", encoding="utf8", newline="\n")
        if process.returncode:
            save(receipt, dict(status="FAIL", script=script))
            raise RuntimeError(log[-1])
    history = read(OUT/"history/summary.json")
    scan = read(OUT/"scan/summary.json")
    live = read(OUT/"joint/acceptance.json")
    curves = read(HERE/"figures/summary.json")
    pins = read(HERE/"adapter_pins.json")
    identity = hashlib.sha256(json.dumps(pins, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    require(history["result"] == scan["result"] == live["status"] == "PASS", "component failure")
    require(history["coverage_strict_direct_revised"] == [330,341,360] and history["strict_matched"] ==
            history["node_X_matched"] == history["W_optional_checked"] == history["pairs"] == 415, "history")
    require(scan["registered"] == 565 and scan["max_abs_k_error"] < 1e-14, "range sweep")
    require(live["no_joint_interpolation"] and live["model_version"] == identity and
            live["test_sha256"] == sha(HERE/"check_joint.py"), "joint identity")
    require(set(curves) == {"P0010", "P0123", "P0506"}, "figures")
    for ref in curves:
        require((HERE/"figures"/(ref+".png")).read_bytes().startswith(b"\x89PNG"), ref)
        with (HERE/"figures"/(ref+".csv")).open(encoding="utf-8-sig") as f:
            require(len(list(csv.DictReader(f))) > 1000, ref)
    n = verify()
    artifacts = {p.relative_to(HERE).as_posix():sha(p)
                 for p in sorted(HERE.rglob("*")) if p.is_file() and p != receipt
                 and not {".runtime","__pycache__",".pytest_cache"}.intersection(p.parts)
                 and (p.suffix in (".py",".patch") or p.is_relative_to(OUT)
                      or p.is_relative_to(HERE/"figures") or p.is_relative_to(HERE/"examples")
                      or p.name == "adapter_pins.json")}
    result = dict(status="PASS",policy_version=pins["policy_version"],model_version=identity,
                  transfer_validation_status="not_yet_validated", python=platform.python_version(),
                  packages=versions, scripts=scripts, original_local_head=baseline["local_head"],
                  published_gpu_base=baseline["published"], frozen_files_unchanged=n,
                  before_sha256=sha(BEFORE), after_sha256=sha(AFTER), b3_sha256=EXPECTED,
                  changes=read(AFTER)["changes"], history=history, scan=scan,
                  joint={k:live[k] for k in ("probes","methods","rejected_per_version","no_joint_interpolation")},
                  figures=sorted(curves), revision_sha256=artifacts)
    save(receipt, result)
    print("PASS", n, "unchanged files;", identity)


if __name__ == "__main__":
    check()
