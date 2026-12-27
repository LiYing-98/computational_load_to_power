"""Read-only comparison with the adjacent v1.0.0 exports, run only after computations."""
import argparse
import csv
import gzip
import hashlib
from itertools import zip_longest
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def cells(p):
    op = gzip.open if p.suffix==".gz" else open
    with op(p,"rt",encoding="utf8",newline="") as stream:
        yield from csv.DictReader(stream)


def compare(a,b):
    old,new = digest(a),digest(b)
    result = dict(file=a.relative_to(ROOT.parent/"results/run_01").as_posix(),v100_sha256=old,
                  v101_sha256=new,identical=old==new,shared_values=0,added_fields="",
                  different_strings=0,max_numeric_drift=0.,reason="")
    if old==new:
        result.update(reason="byte-identical")
        return result
    if a.name=="completed.json":
        result.update(reason="expanded output manifest, version and input digests")
        return result
    added=set()
    def visit(x,y,key):
        if isinstance(x,dict):
            if not isinstance(y,dict) or x.keys()-y.keys():
                raise ValueError("missing key "+key)
            added.update(y.keys()-x.keys())
            for k,v in x.items():
                visit(v,y[k],k)
        elif isinstance(x,list):
            if len(x)!=len(y):
                raise ValueError("length "+key)
            for u,v in zip(x,y):
                visit(u,v,key)
        elif key=="version" and x=="1.0.0" and y=="1.0.1":
            result["reason"]="module version"
        else:
            result["shared_values"]+=1
            if x!=y:
                result["different_strings"]+=1
                drift=abs(float(x)-float(y))
                if not math.isfinite(drift) or drift>1e-6:
                    raise ValueError(f"{a.name} {key} {x} vs {y}")
                result["max_numeric_drift"]=max(result["max_numeric_drift"],drift)
    if a.suffix==".json":
        visit(json.loads(a.read_text(encoding="utf8")),json.loads(b.read_text(encoding="utf8")),"root")
    else:
        for x,y in zip_longest(cells(a),cells(b)):
            if x is None or y is None:
                raise ValueError("row count "+a.name)
            visit(x,y,"row")
    result.update(added_fields="|".join(sorted(added)))
    if not result["reason"]:
        result["reason"]="existing values plus diagnostics"
    return result


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",required=True,type=Path)
    options=cli.parse_args()
    old=ROOT.parent/"results/run_01"
    results=[compare(p,ROOT/"results/run_01"/p.relative_to(old)) for p in sorted(old.rglob("*")) if p.is_file()]
    if len(results)!=45:
        raise ValueError("missing v1.0.0 delivery")
    with options.out.open("x",encoding="utf8",newline="") as fp:
        w=csv.DictWriter(fp,fieldnames=list(results[0]),lineterminator="\n")
        w.writeheader()
        w.writerows(results)
    print(len(results),"original exports",sum(r["identical"] for r in results),"byte-identical",
          sum(r["shared_values"] for r in results),"shared values in expanded tables",
          sum(r["different_strings"] for r in results),"format or value differences")
