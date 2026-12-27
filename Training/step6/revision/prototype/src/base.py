"""Read-only helpers for the standalone prototype. Official QA stages historical base.py."""
from pathlib import Path
import csv
import hashlib
import json
import os


ROOT = Path(__file__).resolve().parents[1]
F = Path(os.environ.get("REVR_FIXED", ROOT.parent / ".runtime/fixed")).resolve()
T = F / "Training"
if "REVR_FIXED" not in os.environ and not (T / "step4").is_dir():
    # The original isolated QA layout puts the two reference tables on separate roots.
    F, T = ROOT / ".runtime/fixed", ROOT.parent


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def load(path):
    return json.loads(Path(path).read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
