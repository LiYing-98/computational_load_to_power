"""A2–A4 / B 单组实调。仓库根执行，--out 必须为本轮目录内未曾使用的路径。

--audit 仅复核原始证据，不加载模型。每个工作进程只导入一种规划版本。
"""
import argparse
from copy import deepcopy
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import traceback

N = Path(__file__).resolve().parent
ROOT = N.parents[2]
J = N.parent / "revision"
G = ROOT / "step8_exp_1_2/revision"
STEP8 = ROOT / "step8"
FROZEN = J / "sources/kit/verification/frozen_points.csv"
RATIOS = ("0", "0.501", "0.9999", "1")
VERSIONS = ("old", "new")


def check(ok, context):
    if not ok:
        raise AssertionError(str(context))


def sha(path):
    with path.open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    with path.open("x", encoding="utf8", newline="\n") as fh:
        json.dump(value, fh, ensure_ascii=False, allow_nan=False, indent=2)
        fh.write("\n")


def table(path):
    with path.open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def output(path, items):
    with path.open("x", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, list(dict.fromkeys(k for row in items for k in row)))
        w.writeheader()
        w.writerows(items)


def reference_files():
    rec = STEP8 / "08_confirmatory/predictions_frozen_receipt.json"
    receipt = read(rec)
    check(receipt["status"] == "PASS" and receipt["actual_y_read"] is False, rec)
    candidate, = [r for r in receipt["records"] if r["role"] == "Candidate_L1"]
    check(candidate["n_rows"] == 116 and candidate["level"] == "L1" and candidate["algorithm"] == "CatBoost"
          and candidate["fit_id"] == "F_e3c4f0af9e06961f29af2899", candidate)
    pred = STEP8 / candidate["relative_path"]
    ck = pred.with_suffix(".receipt.json")
    man = STEP8 / "01_data/04_model_inputs/confirmatory/L1/data_manifest.json"
    m = read(man)
    x = STEP8 / m["x_path"]
    check(sha(ck) == candidate["checkpoint_sha256"] and read(ck)["actual_y_read"] is False, ck)
    check(sha(pred) == candidate["prediction_sha256"] == read(ck)["prediction_sha256"], pred)
    check(m["level"] == "L1" and m["n_rows"] == 116 and sha(x) == m["x_sha256"], x)
    files = {p.relative_to(ROOT).as_posix(): sha(p) for p in (rec, pred, ck, man, x)}
    return x, pred, dict(files=files, candidate=candidate, actual_y_read=False)


def reference_rows(compare=False):
    """实调前仅用键及卡型、卡数。参考预测列只由独立复核读入。"""
    import pyarrow.parquet as pq
    x, pred, metadata = reference_files()
    key = "paper_row_id"
    cols = [key, "x_hardware_gpu_model", "x_hardware_num_gpus"]
    xs = pq.read_table(x, columns=cols).to_pylist()
    ys = pq.read_table(pred, columns=[key] + (["y_pred_total"] if compare else [])).to_pylist()
    lookup = {r[key]: r for r in ys}
    check(len(xs) == len(ys) == len(lookup) == 116 and {r[key] for r in xs} == lookup.keys(), "L1 keys")
    ids = []
    for row in sorted(xs, key=lambda r: r[key]):
        ref, cards = row[key], row[cols[-1]]
        check(int(cards) == cards and cards > 0 and row[cols[1]], row)
        info = dict(ref_id=ref, gpu_model=row[cols[1]], cards_per_instance=int(cards), instances=1)
        if compare:
            watts = lookup[ref]["y_pred_total"]
            check(math.isfinite(watts) and watts > 0, (ref, watts))
            info["ground_reference_W"] = watts
        ids.append(info)
    return ids, metadata


def group116(item):
    ref = item["ref_id"]
    return dict(group_id="group-" + ref, service_id="service-" + ref, deployment_id="dep-" + ref,
                pool_mode="shared", model_path="frozen", features_key="", ref_id=ref,
                gpu_model=item["gpu_model"], cards_per_instance=item["cards_per_instance"],
                instances=item["instances"])


def standard(a, d, g, cat, alt):
    """按 G/check_joint.py 的 query/reject 顺序生成请求，不执行上游验收脚本。"""
    groups = {r["ref_id"]: r for r in (a, d)}
    for i, row in enumerate(table(FROZEN), 1):
        yield f"fixture_{i:02}", groups[row["ref_id"]], cat, row["rho"]
    for x in ("0.573", "0.9999"):
        yield "D_" + x, d, cat, x
    for x in ("0", "0.03", "0.473", "0.501", "0.99", "0.9999", "1"):
        yield "artifact_" + x, g, alt, x
    for x in ("0", "0.03", "0.473", "0.9999", "1"):
        yield "P0128_" + x, dict(d, ref_id="P0128"), cat, x
    for x in ("-1", "1.001", "NaN", "Inf", "0.9999999999999999999999"):
        yield "invalid " + x, a, cat, x
    yield "unknown frozen", dict(d, ref_id="P999999"), cat, "1"
    yield "wrong GPU", dict(a, gpu_model="H100"), cat, "0.473"
    yield "wrong card count", dict(a, cards_per_instance="2"), cat, "0.99"
    yield "absent features", g, cat, "1"
    for field, value in (("x_hardware_aggregate_rated_power_w", 999),
                         ("x_deployment_tensor_parallel", None), ("measured_reference_power_W", 1190)):
        c = deepcopy(alt)
        f = c["features"][g["features_key"]]
        if value is None:
            del f[field]
        else:
            f[field] = value
        yield field, dict(g, ref_id="bad-field-" + field), c, "0.473"


def scan(p, dst):
    """记录每次 Predictor 请求引发的 Node 调用区间 [begin,end)，下标自 0 开始。"""
    steps = []
    catalogs = {}

    def query(tag, group, cat, token):
        first = len(p.live.trace)
        identifier = digest(cat)
        catalogs.setdefault(identifier, cat)
        result = p.predict(group, cat, token)
        steps.append(dict(case=tag, begin=first, end=len(p.live.trace), catalog_sha256=identifier))
        return result

    def save():
        p.export(dst)
        output(dst / "calls.csv", steps)
        write(dst / "catalogs.json", catalogs)

    return query, save


def boundaries(p, query, a, d, cat, version):
    for group, gap in ((a, "0.473"), (d, "0.573")):
        # 本会话开始前两部署都没有任何缓存，先请求稀疏点与末段，再请求端点。
        query("cold_sparse", group, cat, gap)
        query("cold_high", group, cat, "0.9999")
        pr = p.profiles["frozen", group["ref_id"]]
        lo, hi = ((pr["observed"][0], pr["observed"][-1]) if version == "old"
                  else (pr["rho_min"], pr["rho_max"]))
        for key, bound in (("lower", lo), ("upper", hi)):
            for suffix, x in (("minus", math.nextafter(bound, 0.)), ("at", bound),
                              ("plus", math.nextafter(bound, 1.))):
                query(key + "_" + suffix, group, cat, repr(x))
        for tag, token in (("tiny", repr(math.nextafter(0., 1.))), ("near_one", repr(math.nextafter(1., 0.))),
                           ("underflow", "1e-400"), ("rounds_to_one", "0." + "9" * 23),
                           ("precise", "0.4832156789012345"), ("repeat", "0.4832156789012345"),
                           ("next_float", repr(math.nextafter(0.4832156789012345, 1.))),
                           ("more_digits", "0.48321567890123450"), ("same_float", "0.483215678901234501")):
            query(tag, group, cat, token)
        query("other_deployment", dict(group, deployment_id="alternate-" + group["deployment_id"]),
              cat, "0.4832156789012345")
        for token in ("0.1", "0.473", "0.9", "1"):
            query("diagnostic_" + token, group, cat, token)
    for token in ("0", "0.03", "0.473", "0.9999", "1"):
        query("diagnostic_" + token, dict(d, ref_id="P0128"), cat, token)


def curves(p, query, a, d, cat, version):
    for group in (a, d):
        query("seed", group, cat, "0.473")
        pr = p.profiles["frozen", group["ref_id"]]
        lo, hi = ((pr["observed"][0], pr["observed"][-1]) if version == "old"
                  else (pr["rho_min"], pr["rho_max"]))
        xs = {i/100 for i in range(101)} | {lo, hi, .473, .501, .573, .9999}
        for x in sorted(xs):
            query("curve", group, cat, repr(x))


def worker(version, folder):
    if version == "new":
        sys.path.insert(0, str(ROOT))
        from step8_exp_1_2.revision.joint_planning import Predictor
    else:
        sys.path.insert(0, str(J))
        import jp_rho
        check(Path(jp_rho.__file__).resolve() == J / "jp_rho.py", "wrong legacy import")
        jp_rho.REV = Path.cwd()
        Predictor = jp_rho.Predictor
    import jp_io
    check(Path(jp_io.__file__).resolve() == J / "jp_io.py", "wrong business module")
    frozen, cat, *_ = jp_io.read(J / "cases/within_day")
    artifact, alt, *_ = jp_io.read(J / "cases/artifact")
    a, d = frozen["inference_groups"]
    g = artifact["inference_groups"][0]
    errors = {}
    for label in ("standard", "boundary", "all_keys", "curves"):
        try:
            p = Predictor()
            if p.error:
                raise RuntimeError(p.error)
            check(p.root == ROOT and not p.live.trace and not p.cache, (p.root, label))
            query, save = scan(p, folder / label)
            try:
                if label == "standard":
                    for args in standard(a, d, g, cat, alt):
                        query(*args)
                elif label == "boundary":
                    boundaries(p, query, a, d, cat, version)
                elif label == "all_keys":
                    refs, metadata = reference_rows()
                    write(folder / "registry.json", metadata)
                    for item in refs:
                        for token in RATIOS:
                            query(item["ref_id"] + "_" + token, group116(item), cat, token)
                else:
                    curves(p, query, a, d, cat, version)
            finally:
                save()
            print(version, label, len(p.requests), len(p.live.trace), flush=True)
        except Exception:
            errors[label] = traceback.format_exc()
    write(folder / "worker.json", dict(status="BLOCKED" if errors else "PASS", pid=os.getpid(), errors=errors))
    return int(bool(errors))


def launch(dst):
    commands = []
    for version in VERSIONS:
        folder = dst / version
        folder.mkdir()
        cmd = [sys.executable, "-I", "-B", "-X", "utf8", str(Path(__file__).resolve()),
               "--worker", version, "--out", str(folder)]
        with TemporaryDirectory(dir=dst, prefix="session-") as wd:
            with (folder / "process.log").open("xb") as f:
                proc = subprocess.run(cmd, cwd=wd, stdout=f, stderr=subprocess.STDOUT)
        commands.append(dict(version=version, command=cmd, exit_code=proc.returncode, log=version+"/process.log"))
        print(version, proc.returncode, (folder / "process.log").read_text(encoding="utf8", errors="replace")[-600:],
              flush=True)
    write(dst / "commands.json", commands)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", required=True, type=Path)
    cli.add_argument("--audit", type=Path, help="只读原始请求回执目录，离线复核另写 --out")
    cli.add_argument("--worker", choices=VERSIONS, help=argparse.SUPPRESS)
    args = cli.parse_args()
    dst = args.out.resolve()
    check(dst.is_relative_to(N) and dst != N, dst)
    if args.worker:
        check(Path.cwd().parent == dst.parent and Path.cwd().name.startswith("session-")
              and dst.name == args.worker and dst.is_dir() and {p.name for p in dst.iterdir()} == {"process.log"}, dst)
        return worker(args.worker, dst)
    dst.mkdir(parents=True, exist_ok=False)
    raw = args.audit.resolve() if args.audit else dst
    try:
        if not args.audit:
            launch(dst)
        sys.path.insert(0, str(N))
        from probe_audit import review
        report = review(raw, dst)
    except Exception:
        report = dict(status="BLOCKED", reason=traceback.format_exc())
    write(dst / "summary.json", report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(report["status"] != "PASS")


if __name__ == "__main__":
    sys.exit(main())

