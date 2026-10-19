"""Canonical staged entry: no hidden Notebook computation or automatic visual PASS."""
from pathlib import Path
import sys
PACKAGE_REPO=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(PACKAGE_REPO))
from step8.scripts.reproduce import main

if __name__=='__main__':
    main(PACKAGE_REPO)
