"""Offline day simulation, or replay a single discrete flexibility key."""
import argparse
import json
from pathlib import Path

from cooling.batch import ROOT, load_case, solve_case
from cooling.engine import integrate, prepare, trace
from cooling.export import fresh, save, table
from cooling.flex import candidate, replay
from cooling.inputs import load_json
from cooling.physics import require


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    choice = cli.add_mutually_exclusive_group(required=True)
    choice.add_argument("--template",choices=("demo",))
    choice.add_argument("--case",type=Path,help="full case JSON or file-referenced case")
    cli.add_argument("--it",type=Path,help="site IT export overriding case file")
    cli.add_argument("--weather",type=Path)
    cli.add_argument("--out",type=Path,required=True,help="unused directory")
    cli.add_argument("--baseline",action="store_true",help="A only, works on short periods")
    cli.add_argument("--refine",action="store_true")
    cli.add_argument("--replay",nargs=4,metavar=("MASS","STRATEGY","REQUEST","MIN"))
    args = cli.parse_args()
    try:
        s,cfg,sched,info = load_case(template=args.template,path=args.case,
                                     it_path=args.it,weather_path=args.weather)
        if args.refine:
            cfg["control"]["dt_s"] = cfg["control"]["refine_dt_s"]
        if args.replay:
            require(not args.baseline and args.template=="demo","replay selects an explicit demo grid mass")
            mass,kind,amount,minutes = args.replay
            variants = {x["mode"]:x for x in load_json(ROOT/"examples/mass.json")}
            require(mass in variants,"unknown mass")
            cfg["mass"]=variants[mass]
            command = candidate(sched,kind,float(amount),float(minutes))
            grid = prepare(s,cfg,[command])
            base = integrate(grid)
            run,report = replay(base,command)
            dest = fresh(args.out)
            save(dest/"effective.json",info)
            save(dest/"result.json",report)
            for name,x in (("baseline",base),("response",run)):
                if x.points:
                    table(dest/(name+".csv.gz"),trace(x))
            print(json.dumps(report,ensure_ascii=False,allow_nan=False))
            return 0 if run.complete else 1
        runs=solve_case(args.out,s,cfg,sched,info,paired_day=not args.baseline)
        for k,run in runs.items():
            print(k,run.status,"covered seconds",run.end_us/1e6,run.reason)
        return 0 if all(r.complete for r in runs.values()) else 1
    except (KeyError,ValueError,OSError,TypeError,OverflowError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
