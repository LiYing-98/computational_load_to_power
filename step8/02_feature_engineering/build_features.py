"""Inspectable CLI entry: construct/verify the frozen feature contract."""
from pathlib import Path
import sys

if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(root))
    from step8.scripts.context import Context
    from step8.scripts.contract import freeze_contract
    contract = freeze_contract(Context(root, root / 'step8'))
    print('Contract verified: ' + contract['content_sha256'])
