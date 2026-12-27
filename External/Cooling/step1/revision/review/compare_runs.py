"""Compare complete result folders including GZip byte streams, without regeneration."""
import hashlib
import json
import argparse
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def inventory(root):
    def sha(f):
        with f.open("rb") as fp:
            h=hashlib.sha256()
            while block:=fp.read(1048576):
                h.update(block)
            return h.hexdigest()
    return {p.relative_to(root).as_posix():dict(bytes=p.stat().st_size,sha256=sha(p))
            for p in sorted(root.rglob("*")) if p.is_file()}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--left",type=Path,default=ROOT/"results/run_01")
    p.add_argument("--right",type=Path,default=ROOT/"results/run_02")
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    a,b=inventory(args.left),inventory(args.right)
    changed=sorted(k for k in set(a)|set(b) if a.get(k)!=b.get(k))
    passed=not changed and "completed.json" in a
    info=dict(passed=passed,left=args.left.name,right=args.right.name,left_count=len(a),right_count=len(b),
              total_bytes=sum(x["bytes"] for x in a.values()),compared="all raw bytes including gzip and manifest",
              differences={k:[a.get(k),b.get(k)] for k in changed},identical_files={k:a[k] for k in a if k not in changed})
    with args.out.open("x",encoding="utf8",newline="\n") as f:
        json.dump(info,f,ensure_ascii=False,indent=2)
        f.write("\n")
    print(len(a),len(b),"exports compared.",len(changed),"differences.")
    if not passed:
        raise SystemExit(1)


if __name__=="__main__":
    main()
