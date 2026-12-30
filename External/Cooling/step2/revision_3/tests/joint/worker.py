"""Isolated process. An optional v2.1.1 import is exclusively for a negative control."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

root = Path(__file__).resolve().parents[2]
parser = argparse.ArgumentParser()
parser.add_argument("jobs", type=Path)
parser.add_argument("answers", type=Path)
parser.add_argument("--old", action="store_true")
args = parser.parse_args()
src = (root.parent / "revision_2" if args.old else root) / "src"
sys.path.insert(0, str(src))
import cooling21
import settings21

if any(Path(m.__file__).resolve().parent != src for m in (cooling21, settings21)):
    raise RuntimeError("foreign module")
version = "cooling21/2.1.1" if args.old else "cooling21/2.1.2"
if settings21.VERSION != version:
    raise RuntimeError("wrong source loaded")


def call(job):
    config = settings21.Config(job["config"], job["strategy"])
    records, state = job["records"], job["state"]
    try:
        outputs = list(cooling21.simulate(records, config, state))
    except ValueError as e:
        if not job.get("reject"):
            raise
        return {"rejection": str(e), "uid": config.uid}
    if job.get("reject"):
        raise RuntimeError("state accepted in spite of mismatch")
    return {"data": outputs, "uid": config.uid}


jobs = json.loads(args.jobs.read_text("utf8"))
results = dict(version=version, source={m.__name__: hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest()
                                      for m in (cooling21, settings21)},
               cases={label: call(job) for label, job in jobs.items()})
with args.answers.open("x", encoding="utf8", newline="\n") as f:
    json.dump(results, f, allow_nan=False, ensure_ascii=False)
    f.write("\n")
