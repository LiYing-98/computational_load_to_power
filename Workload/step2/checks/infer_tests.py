"""Small deterministic boundary checks for hourly business demand and FIFO receipts."""
from datetime import datetime, timedelta
from fractions import Fraction as F
from decimal import Decimal as D
from copy import deepcopy
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from engine.inference import generate, batch_micro, batch_series, weeks, ratio, validate_group


def run():
    origin=datetime.fromisoformat("2040-01-01T00:00:00+08:00")
    step=timedelta(hours=1)
    passed=[]
    def check(name, condition):
        if not condition:
            raise AssertionError(name)
        passed.append(name)
    def invalid(name, action):
        try:
            action()
        except ValueError:
            passed.append(name)
        else:
            raise AssertionError("expected rejection: "+name)

    micro=batch_micro([1,.9,.6],.2,2)
    check("partial then expire", micro==dict(batch_served=[0,.1,.4],batch_expired=[0,0,.1],
                                            queue_at_end=[.2,.3,0],rho_exec=[1,1,1]))
    raw = [0,.03,.473,.501,1]
    rows,_,_=batch_series(raw,0,2,1,0,origin)
    check("continuous", [r["rho_exec"] for r in rows]==["0","0.03","0.473","0.501","1"])
    check("shared 3+20",batch_micro([.03],.2,2)["rho_exec"]==[.23])
    rows,pending,ledger=batch_series([1.4,.5,.6],.25,2,2,.2,origin)
    check("online excess",rows[0]["online_unserved"]=="0.8" and rows[0]["rho_exec"]=="1")
    check("reserve batch only",rows[1]["batch_capacity"]=="0.6" and rows[1]["rho_exec"]=="0.8")
    check("residual at end",len(pending)==1 and pending[0]["remaining_instance_h"]=="0.5")
    check("carry ledger",ledger[-1]["event"]=="carry" and ledger[-1]["age_h"]==1)
    initial=[dict(arrival=(origin-2*step).isoformat(),remaining_instance_h=.2),
             dict(arrival=(origin-1*step).isoformat(),remaining_instance_h=.3)]
    rows,pending,ledger=batch_series([.8,.1],0,2,1,0,origin,initial)
    check("opening and deadline",rows[0]["batch_expired"]=="0.2" and rows[0]["batch_served"]=="0.2"
          and rows[1]["batch_expired"]=="0.1" and not pending)
    check("zero-week ratio",ratio(0,0,F(7,10))==0)
    invalid("deadline bad",lambda:batch_series([0],.1,0,2,0,origin))
    invalid("negative reserve",lambda:batch_series([0],.1,1,2,-.2,origin))
    invalid("nonfinite online",lambda:batch_series([D("NaN")],.1,1,2,0,origin))
    invalid("missing arrival",lambda:batch_series([0],.1,1,2,0,origin,[dict(remaining_instance_h=1)]))
    invalid("late opening",lambda:batch_series([0],.1,1,2,0,origin,[dict(arrival=origin.isoformat(),remaining_instance_h=1)]))
    base=dict(group_id="Shared", instances=2,cards_per_instance=4, pool_mode="shared",alpha=.9,
              batch_enabled=True,beta=.83,batch_deadline_hours=11,reserve_fraction=.2,initial_batch_cohorts=[])
    a=dict(base,group_id="Online",batch_enabled=False,beta=0,pool_mode="online_only")
    b=dict(base,group_id="Batch",alpha=0,pool_mode="batch_only")
    c=dict(base,group_id="Closing",batch_enabled=False,beta=0,initial_batch_cohorts=initial)
    invalid("online dedicated",lambda:validate_group(dict(a,initial_batch_cohorts=initial),origin))
    invalid("batch dedicated",lambda:validate_group(dict(b,alpha=.1),origin))
    invalid("disabled conflict",lambda:validate_group(dict(c,beta=.2),origin))
    invalid("nonfinite beta",lambda:validate_group(dict(base,beta=D("Infinity")),origin))
    rows=[dict(source_week_start_day=day,week_hour_index=i,source_hour_index=day*24+i,
               source_day=day+i//24,source_hour=i%24,conversation_arrivals=(i%11 if day else 0))
          for day in (0,7) for i in range(168)]
    check("arbitrary week keys",weeks(rows[::-1])[0]==[0,7])
    invalid("missing hour",lambda:weeks(rows[1:]))
    invalid("duplicate hour",lambda:weeks(rows+rows[-1:]))
    invalid("invalid count",lambda:weeks([dict(rows[0],conversation_arrivals="NaN")]+rows[1:]))
    invalid("negative count",lambda:weeks([dict(rows[0],conversation_arrivals="-1")]+rows[1:]))
    cfg={"inference":dict(inference_seed=83,normalization="each_complete_source_week_before_crop",
                          month_factors=[2]+[1]*11,groups=[base,a,b,c])}
    tmp=Path(__file__).resolve().parents[1]/"scratch/infer"
    tmp.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=tmp) as root:
        root=Path(root)
        def fixture(name,source):
            p=root/name
            with p.open("w",encoding="utf-8",newline="") as f:
                w=csv.DictWriter(f,fieldnames=list(rows[0]))
                w.writeheader()
                w.writerows(source)
            return p
        source=fixture("week.csv",rows[168:])
        full,summary=generate(cfg,source,root/"all",origin,72)
        check("multi-group",set(full)=={"Shared","Online","Batch","Closing"})
        check("exclusive online",all(r["batch_served"]=="0" for r in full["Online"]))
        check("exclusive batch",all(r["online_arrivals"]=="0" for r in full["Batch"]))
        check("disabled opening backlog",summary["Closing"]["batch_arrivals_instance_h"]==0
              and summary["Closing"]["opening_instance_h"]==.5 and summary["Closing"]["expired_share"] is None)
        check("month excess",summary["Shared"]["online_unserved_instance_h"]>0)
        one=full["Shared"]
        check("nonempty two midnight balances",all(F(one[i]["queue_end_exact"])>0 for i in (23,47)))
        pending=[]
        for t in range(0,72,24):
            day,pending,_=batch_series(one[t:t+24],base["beta"],base["batch_deadline_hours"],2,
                                       base["reserve_fraction"],origin+t*step,pending)
            check(f"forward at {t}h",all(all(k=="hour_index" or row[k]==one[t+i][k] for k in row)
                                      for i,row in enumerate(day)))
        check("pending closure",sum(F(x["remaining_exact"]) for x in pending)==F(one[-1]["queue_end_exact"]))
        check("first crop",summary["Shared"]["cut_h"]==144 and summary["Shared"]["weeks"]==2)
        zero=fixture("zero.csv",rows[:168])
        _,zs=generate(cfg,zero,root/"zero",origin,72)
        check("all zero week",zs["Online"]["zero_demand_hours"]==72 and zs["Shared"]["zero_source_week_draws"]==2)
        both=fixture("two.csv",rows)
        g1,_=generate(cfg,both,root/"one",origin,400)
        g2,_=generate(cfg,both,root/"again",origin,400)
        check("repeat same seed",g1==g2)
        other=deepcopy(cfg)
        other["inference"]["inference_seed"]+=1
        g3,_=generate(other,both,root/"changed",origin,400)
        check("change seed",g1!=g3 and all(len(seq)==400 for seq in g3.values()))
        bad=deepcopy(cfg)
        bad["inference"]["month_factors"].pop()
        invalid("missing month",lambda:generate(bad,source,root/"invalid",origin,1))
        check("exact hourly receipts", all(F(r["rho_online_exec"])+F(r["rho_batch_exec"])==F(r["rho_exec"])
                                         and 0<=F(r["rho_exec"])<=1 for seq in g3.values() for r in seq))
    return dict(status="PASS", checks=len(passed), names=passed, micro=micro,
                at_midnight_instance_h=[one[t]["queue_end"] for t in (23,47,71)])


if __name__=="__main__":
    print(json.dumps(run(),ensure_ascii=False,indent=2))

