"""PSD 执行包与结果验收。无参只校验执行包。正式复核使用 --run --repeat --out。"""
from pathlib import Path
from decimal import Decimal as D, getcontext
from datetime import datetime, timedelta
import csv, sys, hashlib, argparse, json

getcontext().prec = 42
ROOT = Path(__file__).resolve().parent
FILES = ("day.csv", "sensitivity.csv", "partial.json")
LOADS = ("it_kW", "cooling_kW", "other_aux_kW")
LOSSES = ("it_supply_loss_kW", "cooling_supply_loss_kW", "aux_supply_loss_kW")

def require(test, msg):
    if not test:
        raise ValueError(msg)

def sha(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()

def manifest():
    seen = set()
    records = ROOT / "SHA256SUMS.txt"
    for line in records.read_text(encoding="utf-8").splitlines():
        h, name = line.split("  ", 1)
        f = (ROOT / name).resolve(strict=True)
        require(f.is_relative_to(ROOT) and name not in seen and sha(f) == h, "package: "+name)
        seen.add(name)
    require({"START_HERE.md","accept.py","check_study.py","data/day.csv","data/partial.csv",
             "data/scenarios.csv","docs/API.md","docs/ACCEPTANCE.md","docs/SOURCES.md"} <= seen,
            "incomplete manifest")
    return {"files_checked":len(seen), "manifest_sha256":sha(records)}

def read_table(p):
    with p.open(encoding="utf-8-sig",newline="") as f:
        rd = csv.DictReader(f,strict=True)
        cols = rd.fieldnames
        require(cols and len(set(cols)) == len(cols) and all(cols), "headers: "+p.name)
        data=list(rd)
        require(data and all(None not in r and None not in r.values() for r in data),"rows: "+p.name)
        return data

def val(x):
    require(type(x) in (str,D,int,float),"invalid numeric representation")
    n = D(str(x))
    require(n.is_finite(), "non-finite number")
    return n

def compare(x,y,tag):
    if isinstance(y,dict):
        require(isinstance(x,dict), tag+" expected map")
        for k,v in y.items():
            require(k in x,tag+" missing "+k)
            compare(x[k],v,tag+"."+k)
    elif isinstance(y,list):
        require(isinstance(x,list) and len(x)==len(y),tag+" count")
        for i,(a,b) in enumerate(zip(x,y)):
            compare(a,b,f"{tag}[{i}]")
    elif isinstance(y,(int,D)):
        v = val(x)
        require(abs(v-y)<=max(D("1e-8"),D("1e-10")*max(abs(v),abs(y))),f"{tag}: {x!r} expected {y}")
    else:
        require(x==y, f"{tag}: {x!r} expected {y!r}")

def read_inputs(name):
    rows=read_table(ROOT/"data"/name)
    t=datetime.fromisoformat("2026-01-01T00:00:00+08:00")
    for r in rows:
        require(r["start"]==t.isoformat() and r["duration_s"]=="900",name+" clock")
        r["duration_s"]=900
        for k in LOADS:
            r[k]=None if r[k]=="" else val(r[k])
            require(r[k] is None or r[k]>=0,name+" negative")
        t+=timedelta(minutes=15)
    return rows

def calc(r,u,v):
    known=[k for k in LOADS if r[k] is not None]
    missing=[k for k in LOADS if k not in known]
    vals={k:r[k] / (u if k==LOADS[0] else v) for k in known}
    gross=sum(vals.values(),D(0))
    end=sum((r[k] for k in known),D(0))
    loss=gross-end
    h=D(r["duration_s"])/3600
    z=dict(r,center_kW=None if missing else gross, supply_loss_kW=None if missing else loss,
           center_kWh=None if missing else gross*h, supply_loss_kWh=None if missing else loss*h,
           status="partial" if missing else "complete",
           supply_efficiency=end/gross if not missing and gross else None)
    z.update({l:vals[k]-r[k] if k in known else None for l,k in zip(LOSSES,LOADS)})
    return z,dict(z,known_center_kW=gross if known else None,
                  known_supply_loss_kW=loss if known else None,missing_fields=missing)

def expected():
    day=read_inputs("day.csv")
    part=read_inputs("partial.csv")
    require(len(day)==96 and len(part)==4 and all(None not in r.values() for r in day),"fixture shape")
    u,v=D(".95"),D(".98")
    detail=[calc(r,u,v)[0] for r in day]
    compare(detail[56],dict(center_kW=1200,supply_loss_kW=54,center_kWh=300),"anchor")
    parts=[calc(r,u,v)[1] for r in part]
    complete=[r for r in parts if r["status"]=="complete"]
    require(len(complete)==3 and parts[1]["missing_fields"]==["other_aux_kW"],"partial fixture")
    partial={"rows":parts,"summary":dict(status="partial",row_count=4,complete_windows=3,
        duration_s=3600,covered_duration_s=2700,center_kWh=None,supply_loss_kWh=None,
        supply_efficiency=None,complete_center_kWh=sum(r["center_kWh"] for r in complete),
        complete_supply_loss_kWh=sum(r["supply_loss_kWh"] for r in complete))}
    grid=read_table(ROOT/"data/scenarios.csv")
    require(len(grid)==10 and len({r["scenario"] for r in grid})==10,"grid count")
    totals=[sum(r[k]*r["duration_s"]/3600 for r in day) for k in LOADS]
    end=sum(totals)
    sens={}
    for g in grid:
        a,b=val(g["eta_IT"]),val(g["eta_nonIT"])
        # 先按分支积电量，再倒推全天入口电量，独立于逐窗积分。
        gross=totals[0]/a+(totals[1]+totals[2])/b
        trace=[r["it_kW"]/a+(r["cooling_kW"]+r["other_aux_kW"])/b for r in day]
        peak=max(trace)
        delta=[x-r["center_kW"] for x,r in zip(trace,detail)]
        sens[g["scenario"]]=dict(eta_IT=a,eta_nonIT=b,center_kWh=gross,
            supply_loss_kWh=gross-end,supply_efficiency=end/gross,peak_kW=peak,
            peak_start=day[trace.index(peak)]["start"],max_abs_delta_kW=max(map(abs,delta)))
    base=sens["base"]["center_kWh"]
    for r in sens.values():
        d=r["center_kWh"]-base
        r.update(delta_kWh=d,relative_delta=d/base)
    return detail,sens,partial

def unique(items):
    r=dict(items)
    require(len(r)==len(items),"duplicate JSON key")
    return r

def reject(s):
    raise ValueError("invalid JSON number "+s)

def verify(folder,ref):
    expected_day,expected_grid,expected_part=ref
    data=read_table(folder/FILES[0])
    compare(data,expected_day,"day")
    grid=read_table(folder/FILES[1])
    by_id={r["scenario"]:r for r in grid}
    require(len(by_id)==len(grid) and by_id.keys()==expected_grid.keys(),"scenario set")
    compare(by_id,expected_grid,"sensitivity")
    part=json.loads((folder/FILES[2]).read_text(encoding="utf-8-sig"),object_pairs_hook=unique,
                    parse_float=D,parse_constant=reject)
    # 数据接口的数值不得写成 JSON 字符串。
    for r in part["rows"]+[part["summary"]]:
        for k,x in r.items():
            if k in ("duration_s","row_count","complete_windows","covered_duration_s","supply_efficiency") or k.endswith(("_kW","_kWh")):
                require(x is None or type(x) in (D,int), "JSON type: "+k)
    compare(part,expected_part,"partial")
    return {f:sha(folder/f) for f in FILES}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("run","repeat","out"):
        p.add_argument("--"+key,type=Path)
    args=p.parse_args()
    if any(vars(args).values()) and not all(vars(args).values()):
        p.error("provide --run, --repeat and --out together")
    report={"ok":False,"phase":"review" if args.run else "kit_only",
            "field_accuracy_verified":False,"freeze_authorized":False}
    try:
        report.update(manifest())
        ref=expected()
        report.update(windows=len(ref[0]),scenarios=len(ref[1]),partial_windows=len(ref[2]["rows"]))
        if args.run:
            require(not args.run.samefile(args.repeat),"runs must be separate directories")
            for a in FILES:
                require(not (args.run/a).samefile(args.repeat/a),"same file: "+a)
            report["run_hashes"]=verify(args.run,ref)
            report["repeat_hashes"]=verify(args.repeat,ref)
            require(report["run_hashes"]==report["repeat_hashes"],"repeat differs from first export")
        report["ok"]=True
    except Exception as e:
        report["error"]=repr(e)
    s=json.dumps(report,ensure_ascii=False,indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True,exist_ok=True)
        with args.out.open("x",encoding="utf-8") as f:
            f.write(s+"\n")
    print(s)
    return 0 if report["ok"] else 1

if __name__=="__main__":
    sys.exit(main())

