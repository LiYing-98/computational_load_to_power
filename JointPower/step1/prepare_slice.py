"""Build an authenticated, local-only upstream subset and test it in isolation."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

import facility

STEP = Path(__file__).resolve().parent
BASE = STEP / "upstream"
TRAIN = Path("Training/step7/revision")
ORIGINAL = STEP / "audit/upstream_before.csv"
DATA = STEP / "sources/execution/JointPower_step1/data"
TABLES = "coverage daily deltas differences evidence peaks pue windows".split()

README = """# 联合模型的本地复算依赖

在 JointPower/step1 中运行计算或测试时，可将此目录作为 --root 和 JOINTPOWER_ROOT。复算只需要 Python 3.12 标准库、联合程序以及任务包中的输入。例子见上一级 README。

## 来源及核对

各子目录保持研究仓库原有层级，文件均与 [清单](files.csv) 中的 SHA-256 对应。复核时同时检查本地初始登记和研究仓库 [3b94d5d0 快照](https://github.com/LiYing-98/computational_load_to_power/tree/3b94d5d093c862cdc8e8295f147050f0ae02b9fc) 的 Git 文件对象标识。本目录没有历史结果表驱动的服务器功率、训练权重或 Python 运行环境。原软件及数据适用各自的使用条件。

- cluster/step1 的五个模块用于构建逐服务输入并调用 Grid、solve。L1 发布点来自任务包 profile_grid.csv。此处未附 CatBoost、ExtraTrees 工件及其完整依赖，另行实调的条件见 [推理核查记录](../audit/inference.md)。
- Training/step7/revision 含原型、八个参数文件和运行登记。感谢 DOE / NLR / ALLIANCE 提供数据。[完整署名和声明](Training/step7/revision/audit/NOTICE.md)、[资料使用说明](Training/step7/revision/audit/rights.md) 与 [来源表](Training/step7/revision/audit/sources.csv) 随附。派生参数沿用原版，未包含原始遥测和调度文件。
- External/IT/step1 v1.0.1 含 [设备参数来源](External/IT/step1/data/sources.csv)。制冷使用 External/Cooling/step1/revision v1.0.2。随附的演示 IT、气象表由原版配置加载器读取，联合计算重新传入当前情景的完整 IT 和气象。其他辅助和供配电分别调用 External/Auxiliary/step1、External/PSD/step1 的 v1.0.0 模块。

该目录用于本次本地复核。请勿将情景参数视作其他工程默认值。
"""


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def readcsv(p):
    with p.open(encoding="utf-8-sig", newline="") as fp:
        return list(csv.DictReader(fp))


def create(root, dest):
    upstream = {r["path"]: r for r in readcsv(ORIGINAL)}
    cluster = [root / "cluster/step1/src" / f for f in
               ("__init__.py", "build.py", "io1.py", "clock1.py", "engine.py")]
    train = root / TRAIN
    prototype = sorted((train / "prototype").glob("*.py"))
    parameters = sorted(p for p in (train / "parameters").iterdir() if p.is_file())
    registry = train / "audit/runtime_files.csv"
    registered = {r["path"]: r["sha256"] for r in readcsv(registry)}
    actual = {p.relative_to(train).as_posix(): sha(p) for p in prototype + parameters}
    require(len(prototype) == len(parameters) == 8 and actual == registered, "训练参数或原型登记不一致")
    facilities = facility._sources(root)
    require(len(facilities) == 20, "设施适配器依赖数量变化")
    notices = [train / "audit" / n for n in
               ("NOTICE.md", "rights.md", "notice_check.csv", "sources.csv", "runtime_files.csv")]
    notices.append(root / "External/IT/step1/data/sources.csv")
    parts = {"cluster": cluster, "training": prototype + parameters, "facilities": facilities, "metadata": notices}
    files = []
    for group, paths in parts.items():
        for path in paths:
            name = path.relative_to(root).as_posix()
            entry = upstream[name]
            raw = path.read_bytes()
            git_blob = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
            require(path.resolve().is_relative_to(root) and not path.is_symlink(), name)
            require(entry["comparison"] == "exact" and entry["sha256"] == sha(path)
                    and entry["snapshot_git_blob"] == git_blob, "与上游初始登记不一致 " + name)
            files.append(dict(path=name, group=group, bytes=len(raw), sha256=entry["sha256"], git_blob=git_blob))
    require(len(set(r["path"] for r in files)) == len(files) == 47, "重复或意外文件")
    dest.mkdir(exist_ok=False)
    for row in files:
        target = dest / row["path"]
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / row["path"], target)
        require(sha(target) == row["sha256"], "拷贝核对失败 " + row["path"])
    with (dest / "files.csv").open("x", encoding="utf-8", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=list(files[0]))
        writer.writeheader()
        writer.writerows(files)
    (dest / "README.md").write_text(README, encoding="utf-8")
    print(f"{len(files)} 件上游文件与初始登记和参考快照一致", flush=True)


def check(dest, folder):
    folder.mkdir(exist_ok=False)
    app = folder / "isolated"
    app.mkdir()
    upstream = shutil.copytree(dest, app / "upstream")
    data = shutil.copytree(DATA, app / "data")
    for key in ("example", "facility", "inference", "training", "study", "metrics"):
        shutil.copyfile(STEP / (key + ".py"), app / (key + ".py"))
    (app / "tests").mkdir()
    for p in (STEP / "tests").glob("test_*.py"):
        shutil.copyfile(p, app / "tests" / p.name)
    files = readcsv(upstream / "files.csv")
    before = {r["path"]:r["sha256"] for r in readcsv(ORIGINAL)}
    def verify():
        expected = {r["path"] for r in files} | {"README.md", "files.csv"}
        seen = {p.relative_to(upstream).as_posix() for p in upstream.rglob("*") if p.is_file()}
        require(len(files) == 47 and seen == expected, "上游依赖清单不完整")
        for r in files:
            require(sha(upstream / r["path"]) == r["sha256"] == before[r["path"]], r["path"])
    verify()
    args = ["--root", str(upstream), "--data", str(data)]
    env = dict(os.environ, JOINTPOWER_DATA=str(data), JOINTPOWER_ROOT=str(upstream), PYTHONUTF8="1",
               PYTHONDONTWRITEBYTECODE="1", TMP=str(folder), TEMP=str(folder), TMPDIR=str(folder))
    env.pop("PYTHONPATH", None)
    commands = []
    for key, cmd in (
        ("example", ["example.py", *args, "--out", "../example"]),
        ("tests", ["-m", "unittest", "discover", "-s", "tests", "-v"]),
        ("run", ["study.py", *args, "--out", "../run"]),
    ):
        command = [sys.executable, "-B", "-X", "utf8", "-S", *cmd]
        t = time.monotonic()
        log = folder / (key + ".txt")
        with log.open("xb") as fp:
            proc = subprocess.run(command, cwd=app, env=env, stdout=fp, stderr=subprocess.STDOUT)
        commands.append(dict(command=command, cwd=str(app), exit_code=proc.returncode,
                             elapsed_s=time.monotonic()-t, log=log.name, sha256=sha(log)))
        print(key, proc.returncode, round(commands[-1]["elapsed_s"], 2), "s", flush=True)
        require(proc.returncode == 0, log.read_text("utf-8")[-2000:])
    testlog = (folder / "tests.txt").read_text("utf-8")
    n = int(re.search(r"Ran (\d+) tests", testlog).group(1))
    require(n >= 28 and "\nOK\n" in testlog, "测试数量或通过状态不符")
    verify()
    checks = []
    for stem in TABLES:
        name = stem + ".csv"
        old = STEP / "results/run_01" / name
        new = folder / "run" / name
        checks.append(dict(file=name, original_sha256=sha(old), recomputed_sha256=sha(new),
                           byte_identical=old.read_bytes() == new.read_bytes()))
    ok = all(r["byte_identical"] for r in checks)
    receipt = dict(ok=ok, runtime=sys.version, files=len(files), source_reference="audit/upstream_before.csv",
                   sources_unchanged=True, tests=n, commands=commands, tables=checks,
                   identical_tables=sum(r["byte_identical"] for r in checks))
    (folder / "check.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")
    require(ok, "结果字节不同，详查 check.json")
    print("isolated tests", n, "identical tables", len(checks))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=STEP.parents[1])
    parser.add_argument("--audit", default="slice_check")
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    require(re.fullmatch("slice_[A-Za-z0-9_]+", args.audit), "复跑请另取 slice_ 前缀的编号")
    if not args.check_only:
        create(args.root.resolve(), BASE)
    check(BASE, STEP / "audit" / args.audit)
