"""Inspectable CLI entry: construct/verify all twelve typed X datasets."""
from pathlib import Path
import sys

if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(root))
    from step8.scripts.context import Context
    from step8.scripts.levels import build_inputs
    receipt = build_inputs(Context(root, root / 'step8'))
    print(f'Canonical level inputs verified: {len(receipt["datasets"])} datasets')
