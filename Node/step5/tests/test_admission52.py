"""5.2. Re-sign every business mutation. All on-disk writes go to a private copy."""
import contextlib, io, shutil, tempfile, unittest
from unittest.mock import patch
from pathlib import Path
from test_admission5 import ask, batch, as_csv, query, fixed, project, demand_fields, record, fixture, sign, event
from admission5 import coverage
import common5, lookup, combine5, bridge5

def decisions():
    def case(mode, target, field, value, why, end="to", route=None):
        q=query(mode,target)
        reg=fixture(q,[record(q,route=route)])
        obs=reg["evidence"][0]
        ref={"obs":obs,"proof":reg["checks"][0],"record":reg["records"][0],"source":reg["sources"][0]}
        w=ref[end] if end in ref else obs[end]
        if field=="95%":
            w.update(valid_NG_s=1.9,coverage_NG=.95)
            if target.startswith("R") or route=="split":
                w.update(valid_NGC_s=1.9,coverage_NGC=.95)
        elif field=="drop":
            w.pop(value,None)
        elif field:
            w[field]=value
        scope=reg["events"][0]["scope"]
        reg["events"]=[sign(reg,reg["records"][0],scope)]
        a,=ask(q,reg)
        b,=batch([as_csv(q)],reg)
        t=fixed()[q["target_id"]]
        s=project(t,q,reg)
        h=demand_fields(s,t,{})
        flags=[a["formal"],b["formal"],s["formal"],h["can_plan"] or h["can_use_calibration"]]
        values=[a["value_W"],b["value_W"],s["predicted_W"],h["predicted_W"]]
        if why:
            ok=not any(flags) and all(x is None for x in values) and why in a["reason"]
            ok &= not any(r.get(k) for r in [a,b,s,h] for k in (
                "direct","split","residual","formal_direct","formal_split","formal_residual",
                "can_plan","can_use_calibration","can_compute_B","can_compute_R","can_delta_B","can_delta_R"))
            ok &= all(r.get(k) is None for r in [a,b,s,h] for k in (
                "direct_W","split_W","residual_W","conditional_W","scenario_W","total_kW","energy_MWh"))
        else:
            ok=all(flags) and values==[37]*4 and h["can_plan"]==(mode=="P") and h["can_use_calibration"]==(mode=="K")
        ok=bool(ok and a==b and a["reason"]==s["reason"]==h["reason"])
        return dict(case=f"{mode}/{target}/{route or 'default'}/{end}/{field}={value}",expected=why or "allow",
                    flags=flags,values=values,reason=a["reason"],passed=ok)

    for m in ("P","K"):
        for target in ("B0","B1","R2","B12","R22"):
            yield case(m,target,"",None,"")
        for k,v in (("ready",False),("queue_empty",False),("in_flight",5),("waiting",1),("decoding",1),
                    ("arrivals",1),("warmed",False),("resident",False),("engine_loaded",False),
                    ("background_clean",False),("in_flight",False),("ready",1)):
            yield case(m,"B1",k,v,k)
            yield case(m,"B12",k,v,k,"from")
        for k,v in (("queued",2),("plan_req_s",8),("accepted_req_s",8),("warm",False),
                    ("stable",False),("events_complete",False),("request_count",5),("overlaps_call",True),
                    ("negative_s_NG",.01),("pass_NG",False),("inflight",2)):
            yield case(m,"B1",k,v,k)
        for k,v in (("arrivals",0),("plan_req_s",99),("accepted_req_s",0),("negative_s_NGC",.01),
                    ("pass_NGC",False),("negative_NG",True),("completed",0)):
            yield case(m,"R2",k,v,k)
        yield case(m,"R2","overlaps_call",True,"")
        yield case(m,"R2","plan_req_s",8,"")
        for k,v in (("deltaB_W",999),("deltaR_W",999),("to_host_id","foreign"),("from_rate",99),
                    ("from_coverage",0),("passed95",False),("from_R_NGC_W",999),("to_deployment","other")):
            yield case(m,"R22",k,v,k,"obs")
        for loc in ("record","obs","proof"):
            yield case(m,"R2","R_NGC_W",999,"R_NGC_W",loc)
        for k,v in (("ready",True),("engine_loaded",True),("in_flight",1)):
            yield case(m,"B0",k,v,k)
        for k in ("ready","queue_empty","in_flight","raw_locator","valid_NG_s","eligible_B"):
            yield case(m,"B1","drop",k,k)
        for k,v in (("valid_NG_s",0),("valid_NGC_s",0),("coverage_NG",0),("coverage_NGC",.949999),
                    ("eligible_B",False),("eligible_R",False),("duration_s",0),("mask_NGC","other"),
                    ("mask_NG","other"),("R_W",999),("B_W",61),("N_NGC_W",99),("C_NGC_W",5),
                    ("G_NG_W",60),("B_NG_W",44),("B_NGC_W",32),("R_NGC_W",999),("closure_W",1),
                    ("source_id","other"),("version","v0"),("service_mode","offline_batch"),("use_mode","X")):
            for target,side in (("R2","to"),("R22","from"),("R22","to")):
                yield case(m,target,k,v,k,side)
        for section,k,v in (("obs","value_W",99),("record","value_W",99),("obs","B_W",999),
                            ("proof","eligible_B",False),("record","ready",False),("source","host_id","other"),
                            ("proof","usage_mode","X"),("source","version","bad")):
            yield case(m,"B1",k,v,k,section)
        for target,route in (("B1","direct"),("R2","residual"),("B2","split")):
            yield case(m,target,"95%",None,"",route=route)
            yield case(m,target,"valid_NG_s",1.899999,"valid_NG_s",route=route)
        yield case(m,"B2","eligible_R",False,"eligible_R",route="split")
        yield case(m,"B2","coverage_NGC",0,"coverage_NGC",route="split")
        yield case(m,"R22","B_W",60,"","from")
        yield case(m,"R2","R_W",37.0000005,"")
        yield case(m,"R2","R_W",37.000002,"R_W")
        yield case(m,"R2","R_W",True,"R_W")
        yield case(m,"B1","B_W",37.0000005,"")
        yield case(m,"B1","B_W",37.000002,"B_W")
        yield case(m,"B1","C_W",None,"")
        yield case(m,"B1","eligible_R",False,"")
    yield case("K","B2","end",11,"标定","proof")
    yield case("K","B2","parent_id","test","标定")
    yield case("K","B2","reading_id","late","标定")

@contextlib.contextmanager
def sandbox():
    with tempfile.TemporaryDirectory(prefix="step5-disk-") as tmp, contextlib.ExitStack() as stack:
        temp=Path(tmp)
        for d in ("scope","templates","parameters","examples"):
            shutil.copytree(common5.R/d,temp/d)
        for f in ("history/tpb_conditional_X.csv","evidence/windows.csv","evidence/pairs.csv","evidence/sources.csv",
                  "evidence/bw_windows.csv","evidence/bw_deployments.csv"):
            (temp/f).parent.mkdir(exist_ok=True)
            shutil.copyfile(common5.R/f,temp/f)
        for mod in (common5,lookup,combine5,bridge5):
            stack.enter_context(patch.object(mod,"R",temp))
        for func in (lookup.db,lookup.fixed):
            func.cache_clear()
            stack.callback(func.cache_clear)
        with contextlib.redirect_stdout(io.StringIO()):
            yield temp

def transactions():
    read,out,save,yes=common5.read,common5.out,common5.save,common5.yes
    audit=[]
    def check(label,actual,expected):
        audit.append(dict(case=label,actual=actual,expected=expected,passed=actual==expected))
    with sandbox() as temp:
        qs=[query(m,"B2") for m in ("P","K")]
        ids=[q["target_id"] for q in qs]
        regs=[fixture(q,[record(q,ident=q["use_mode"])]) for q in qs]
        db={k:regs[0][k]+regs[1][k] for k in regs[0]}
        path="parameters/target_bindings.csv"
        fields=(temp/path).read_text("utf-8-sig").splitlines()[0].split(",")
        bindings=[{k:q.get(k) for k in fields} for q in qs]
        out(path,bindings)
        d={"windows":{x["window_id"]:x for x in read("evidence/windows.csv")}}
        def export(label,expect,full):
            if full:combine5.score(d)
            bridge5.interface()
            table=read("results/step6_interface.csv")
            rows=[next(w for w in table if w["row_type"]=="demand" and w["target_id"]==i) for i in ids]
            for j,(w,active) in enumerate(zip(rows,expect)):
                name=label+("/score+export/" if full else "/export/")+qs[j]["use_mode"]
                flags=[k for k in w if k.startswith(("can_","formal_")) and yes(w[k])]
                values={k:w[k] for k in ("direct_W","split_W","residual_W","conditional_W","scenario_W","diagnostic_W","predicted_W") if w[k]}
                expected=["can_compute_B",("can_plan" if not j else "can_use_calibration"),"formal_direct"]
                check(name,[sorted(flags),values,w["value_type"],bool(w["reason"]) if active else "撤销" in w["reason"]],
                      [sorted(expected),dict(direct_W="37",predicted_W="37"),"approved",True] if active else [[],{},"missing",True])
                if active:
                    check(name+"/metadata",[w[k] for k in ("active_gpus","plan_req_s","to_rate","version","deployment_id")],
                          ["1","8","8","v1","dep1"])
        save("parameters/registry.json",db)
        export("approved",[True,True],True)
        scored=read("validation/all_targets.csv")
        x=next(x for x in scored if x["target_id"]=="T128_X_B22")
        x["version"]="v1"
        try:demand_fields(x,fixed()[x["target_id"]],d["windows"])
        except ValueError as err:rejected="版本" in str(err)
        else:rejected=False
        check("X/version conflict",rejected,True)
        out("validation/all_targets.csv",scored)
        bridge5.interface()
        check("X/rebuild",next(r["version"] for r in read("results/step6_interface.csv") if r["target_id"]==x["target_id"]),"v2")
        for i in range(2):
            db["events"].append(event(db["records"][i],db["events"][i]["scope"],2,"revoked"))
            save("parameters/registry.json",db)
            for full in (False,True):
                export("revoke-"+qs[i]["use_mode"],[False,i==0],full)
        q=qs[0]
        job=dict(q,component="B",gpu_sku=q["gpu_or_platform"],unit="W/台")
        for routes in (["direct"],["split"],["direct","split"]):
            z=fixture(q,[record(q,route=r,ident=r) for r in routes])
            z={k:v+v for k,v in z.items()}
            label="duplicate/"+"+".join(routes)
            c=coverage([ids[0]],z["records"],z["events"],[job],registry=z)
            check(label+"/coverage",c,dict(covered=1,denominator=1,rejected=0))
            save("parameters/registry.json",z)
            combine5.score(d)
            r=next(r for r in read("parameters/coverage.csv") if r["mode"]=="P" and r["quantity"]=="B2")
            check(label+"/summary",[int(r[k]) for k in ("formal","direct","split","source_means")],
                  [1,int("direct" in routes),int("split" in routes),len(routes)])
            counts={t["route"]:int(t["n"]) for t in read("validation/route_coverage.csv") if t["mode"]=="P"}
            check(label+"/route",counts,dict(direct=int("direct" in routes),split=int("split" in routes)))
    return audit

class Admission52(unittest.TestCase):
    def test_signed_fields(self):
        for row in decisions():
            with self.subTest(case=row["case"]):self.assertTrue(row["passed"],row)
    def test_disk(self):
        before=common5.sha("parameters/registry.json")
        for row in transactions():
            with self.subTest(case=row["case"]):self.assertTrue(row["passed"],row)
        self.assertEqual(before,common5.sha("parameters/registry.json"))

if __name__=="__main__":
    import json, sys
    rows=list(decisions())+transactions()
    print(json.dumps(rows,ensure_ascii=False,indent=2))
    sys.exit(int(any(not r["passed"] for r in rows)))
