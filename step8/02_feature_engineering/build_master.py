"""Inspectable CLI entry: reconstruct/verify the canonical master."""
from pathlib import Path
import sys

if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(root))
    from step8.scripts.context import Context
    from step8.scripts.master import build_master
    frame = build_master(Context(root, root / 'step8'))
    print(f'Canonical master verified: {len(frame)} runs, {frame.diag_model_id.nunique()} models')
