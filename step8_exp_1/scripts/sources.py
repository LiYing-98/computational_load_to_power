"""Fingerprint the canonical inputs before work, or compare them after a run."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
RECEIPT = ROOT / "reproducibility/history_before.json"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inventory():
    paths = [
        "step1/data/runs/llm.parquet", "step1/analysis/source_manifest.json", "step1/analysis/full_parquet_audit.json",
        "step2/analysis/result_metadata_manifest.json", "step2/data/official_source/*.py",
        "step8/01_data/01_source_snapshot/step3/analysis/master_feature_table.parquet",
        "step8/01_data/02_master/paper_master_all_features.parquet","step8/02_feature_engineering/feature_contract.json",
        "step8/03_splits/*.csv", "step8/03_splits/outer_folds/*.csv","step8/00_protocol/*",
        "step8/06_candidate_lock/*.json","step8/07_final_fit/final_fit_registry.json",
        "step8/07_final_fit/unique_fits/*/full_fit/*","step8/07_final_fit/unique_fits/*/final_fit_manifest.json",
        "step8/05_development/catboost/L1/**/*oof*.parquet","step8/08_confirmatory/evaluated_predictions/Candidate_L*.parquet",
        "step8/13_diagnostics/development_training_fit/*.parquet","step8/01_data/06_manifests/*.json",
        "step8/01_data/01_source_snapshot/method_evidence/*.yaml",
        "step8/09_final_evaluation/final_research_report.md","step8/reports/completion_handoff.md",
        "step8/10_paper_outputs/tables/*.csv"
    ]
    files = sorted({f for pattern in paths for f in REPO.glob(pattern) if f.is_file()})
    return {f.relative_to(REPO).as_posix():digest(f) for f in files}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    state = inventory()
    RECEIPT.parent.mkdir(exist_ok=True)
    if RECEIPT.exists():
        orig = json.loads(RECEIPT.read_text(encoding="utf-8"))
        changes = [k for k in sorted(state.keys() | orig.keys()) if state.get(k) != orig.get(k)]
        if changes:
            raise RuntimeError(f"Historical input drift: {changes}")
    elif args.check:
        raise FileNotFoundError(RECEIPT)
    else:
        RECEIPT.write_text(json.dumps(state, indent=2), encoding="utf-8")
    print(f"{len(state)} historical key files fingerprinted and matched")

