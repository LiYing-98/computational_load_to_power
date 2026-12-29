"""Explicit v1 planning entry. Old and new planning sessions run in separate processes."""
import argparse
import atexit
import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
JP = ROOT / "JointPower/step1/revision"
REGISTRY_SHA = "bf19015fa1ef2dbb11c8e3bbd3232f10942733f4cca9cca87fc611f9887102cc"


def _check(data, expected, name):
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("unverified adapter input or output: " + str(name))
    return data


def _assemble(name, binding):
    """Apply a pinned unified diff only to the exact pinned source in memory."""
    source = ROOT / binding["source"]
    patch = HERE / "adapters" / Path(name).with_suffix(".patch")
    base = _check(source.read_bytes(), binding["original"], source).decode().splitlines(True)
    diff = _check(patch.read_bytes(), binding["patch"], patch).decode().splitlines(True)
    base = [line.replace("\r\n", "\n") for line in base]
    cursor, out = 0, []
    for line in diff[2:]:
        if line.startswith("@@ "):
            at = int(re.match(r"@@ -(\d+)", line)[1]) - 1
            if at < cursor:
                raise ValueError("invalid patch offset")
            out.extend(base[cursor:at])
            cursor = at
        else:
            if line[0] not in " +-":
                raise ValueError("invalid patch content")
            if line[0] != "+":
                if base[cursor] != line[1:]:
                    raise ValueError("upstream context differs: " + name)
                cursor += 1
            if line[0] != "-":
                out.append(line[1:])
    return _check("".join(out + base[cursor:]).encode(), binding["result"], name)


def _prepare():
    # Keep the frozen modules' import names and bytecode out of the original tree.
    sys.dont_write_bytecode = True
    registry = HERE / "adapter_pins.json"
    pins = json.loads(_check(registry.read_bytes(), REGISTRY_SHA, registry))
    for rel, sha in pins["files"].items():
        _check((ROOT / rel).read_bytes(), sha, rel)
    for name in ("jp_io", "jp_train", "jp_site", "live_v1", "jp_rho_v1", "metrics_v1", "planner_v1",
                 "anchor6", "engine6", "base6", "step8", "ratio_methods", "predict_power_ratio", "sources"):
        if name in sys.modules:
            raise ValueError("use a fresh Python process: " + name)
    for name in ("planning", "bridge"):
        if name in sys.modules and Path(sys.modules[name].__file__).resolve() != HERE / (name + ".py"):
            raise ValueError("conflicting import: " + name)
    scratch = HERE / ".runtime"
    scratch.mkdir(exist_ok=True)
    work = tempfile.TemporaryDirectory(prefix="planning-", dir=scratch)
    atexit.register(work.cleanup)
    dest = Path(work.name)
    for name, binding in pins["bindings"].items():
        (dest / name).write_bytes(_assemble(name, binding))
    # Node imports only after Cluster has independently verified and staged its
    # original dependencies. Its staged modules take precedence over this temporary directory.
    sys.path[:0] = [str(HERE), str(dest), str(JP)]
    import bridge
    import jp_rho_v1
    if bridge.PINS != pins or bridge.ROOT != ROOT or bridge.POLICY != pins["policy_version"]:
        raise ValueError("planning identity mismatch")
    return work, jp_rho_v1


_work, _joint = _prepare()
Predictor = _joint.Predictor
RULE = _joint.RULE
MODEL_VERSION = _joint.bridge.VERSION


def run_case(folder, out, branch=False):
    """Use a fresh output folder. branch=True runs inference only."""
    import jp_train
    import planner_v1
    jp_train.REV = Path(_work.name)
    return planner_v1.run(Path(folder), Path(out), branch=branch, root=ROOT)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--inference-only", action="store_true")
    cfg = cli.parse_args()
    result = run_case(cfg.folder, cfg.out, cfg.inference_only)
    print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))
