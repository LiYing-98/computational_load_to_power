"""Reconstruct the exact 383-file v1.0.1 delivery in a NEW directory only."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil

REV = Path(__file__).resolve().parents[2]
REVIEW = REV/"review"
PRESERVED = REVIEW/"v102_preserved"


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def rebuild(destination):
    dst = destination.resolve()
    if dst.exists() or REV in dst.parents or dst == REV:
        raise ValueError("Choose a new directory outside the active revision")
    pre = REVIEW/"v102_before"
    if sha(pre/"snapshot.json") != read(pre/"summary.json")["snapshot_sha256"]:
        raise ValueError("Changed before snapshot")
    hashes = read(pre/"snapshot.json")["revision"]
    if len(hashes)!=383:
        raise ValueError("Wrong source snapshot")
    rows = []
    for name,h in hashes.items():
        old = PRESERVED/name
        source = old if old.is_file() else REV/name
        target = dst/name
        if (dst not in target.resolve().parents or REV not in source.resolve().parents or
                source.is_symlink() or sha(source)!=h):
            raise ValueError("Changed or unavailable original: "+name)
        rows.append((source,target,h))
    dst.mkdir(parents=True,exist_ok=False)
    for source,target,h in rows:
        target.parent.mkdir(parents=True,exist_ok=True)
        with source.open("rb") as ref, target.open("xb") as out:
            shutil.copyfileobj(ref,out,1024*1024)
        if sha(target)!=h:
            raise ValueError("Readback failed: "+target.name)
    print(len(rows),"v1.0.1 files reconstructed and verified without changing the active tree.")


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",required=True,type=Path)
    rebuild(parser.parse_args().out)
