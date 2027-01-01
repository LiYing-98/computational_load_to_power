"""Read-only independent check for the two C first-event CPU receipts.
Usage: python -I -S -B -X utf8 check_cpu.py NEW
Checks source values and a case-level exit code if present. It cannot verify
process exits that are only in logs, provenance, or the release decision.
"""
import argparse, copy, json, math, sys, hashlib
from pathlib import Path

def need(condition, msg):
    if not condition:
        raise ValueError(msg)

def unique(pairs):
    obj = dict(pairs)
    need(len(obj) == len(pairs), "duplicate key")
    return obj

def bad(s):
    raise ValueError("non-finite JSON number " + s)

def load(p):
    return json.loads(p.read_text(encoding="utf-8-sig"), object_pairs_hook=unique,
                      parse_constant=bad)

def number(x, field):
    need(type(x) in (int,float) and math.isfinite(x), "missing or invalid " + field)
    return x

def close(a,b,field):
    need(math.isclose(number(a,field),number(b,field),abs_tol=1e-6,rel_tol=1e-9),
         field + " mismatched " + repr(a) + " vs " + repr(b))

def validate(data,cases):
    need(type(data)==dict and type(cases)==list, "source formats")
    result={}
    for name,w in (("reference",200),("CPU",240)):
        key="user."+name
        entries=[r for r in cases if isinstance(r,dict) and r.get("id")==key]
        need(len(entries)==1, key+" missing or duplicate")
        r=entries[0]
        need(r.get("status")=="PASS" and r.get("negative") is False, key+" status/type")
        for k in ("exit","process_exit","target_exit","runner_exit"):
            if k in r:
                need(type(r[k]) is int and r[k]==0, key+" "+k+" not zero")
        a,b=data.get(name),r.get("actual")
        need(type(a)==dict and type(b)==dict,key+" missing observation")
        for f in ("infer_cpu","server","center","it","shared","train_cpu","train","infer","infer_R","train_R","whole","unused","limit","hits"):
            close(a.get(f),b.get(f),key+" "+f)
        close(a["infer_cpu"],2*w/1000,key+" per-host calculation")
        close(a["server"],math.fsum(a[k] for k in ("infer_cpu","train_cpu","train","infer","infer_R","train_R","whole","unused")),key+" host balance")
        close(a["it"],a["server"]+a["shared"],key+" IT balance")
        close(a["limit"],750,key+" cap W")
        close(a["hits"],13,key+" affected cards")
        result[name]=a["server"]
    for f in ("train_cpu","train","infer","infer_R","train_R","whole","unused","shared"):
        close(data["reference"][f],data["CPU"][f],"unchanged "+f)
    for f in ("infer_cpu","server","it"):
        close(data["CPU"][f]-data["reference"][f],2*(240-200)/1000,"change "+f)
    close(result["reference"],11.600229788408623,"C first event, fixed reference")
    return result

def run():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("stage",type=Path)
    ap.add_argument("--self-test",action="store_true",help="test reader with isolated in-memory variations")
    args=ap.parse_args()
    root=args.stage/"audit/core"
    paths=[root/f for f in ("user.json","user_cases.json")]
    src,obs=map(load,paths)
    data=validate(src,obs)
    stats=dict(status="PASS",mode="C_compat750_observations",server_kW=data,
               sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in paths})
    if args.self_test:
        bads=("first","second","both","exit","null","duplicate","bool")
        for flag in bads:
            source,items=copy.deepcopy((src,obs))
            x=next(r for r in items if r["id"]=="user.CPU")
            if flag in ("first","both"):
                source["CPU"]=copy.deepcopy(src["reference"])
            if flag in ("second","both"):
                x["actual"]=copy.deepcopy(src["reference"])
            if flag=="exit": x["exit"]=1
            if flag=="null": x["actual"]=None
            if flag=="duplicate": items.append(x)
            if flag=="bool": x["actual"]["infer_cpu"]=False
            try:validate(source,items)
            except ValueError:continue
            raise ValueError("observer did not reject "+flag)
        stats.update(mode="reader_selftest_only",rejected=list(bads))
    print(json.dumps(stats,ensure_ascii=False))
if __name__=="__main__":
    try:run()
    except Exception as e:
        print(json.dumps(dict(status="FAIL",error=str(e)),ensure_ascii=False),file=sys.stderr)
        sys.exit(1)

