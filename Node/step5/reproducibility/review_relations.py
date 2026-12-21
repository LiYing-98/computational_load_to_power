"""Offline independent D audit. Read only the released CSVs, never production modules."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from itertools import combinations, product
from pathlib import Path
import csv
import json
import math

ROOT = Path(__file__).resolve().parents[1]
DAY = datetime(2026, 3, 2, tzinfo=timezone.utc)
UNITS = {"node":"W/台","node_equivalent":"W/等效台","rack":"W/柜"}
DIRECTIONS = ("cut_W","forward_cut_W","reverse_delta_W","reverse_cut_W")
POWER = "measured_W derived_W predicted_W scenario_W signed_delta_W diagnostic_W conditional_W".split()
FORMAL = "can_compute_B can_compute_R can_delta_B can_delta_R can_plan can_use_calibration can_connect_gpu can_validate_node".split()


def table(name):
    with (ROOT/name).open(encoding="utf-8-sig",newline="") as f:
        data=csv.DictReader(f)
        assert len(set(data.fieldnames))==len(data.fieldnames),name
        for x in data:
            assert None not in x and None not in x.values(),name
            yield x


def index(name,key):
    result={}
    for r in table(name):
        k=r[key]
        assert k and k not in result,(name,key,k)
        result[k]=r
    return result


def num(v):
    x=float(v)
    assert math.isfinite(x)
    return x


def eq(a,b,where):
    assert abs(num(a)-num(b))<=1e-6,(where,a,b)


def flag(s):
    assert s in ("True","False","1","0"),s
    return s in ("True","1")


def same(a,b,fields,key):
    for k in fields.split():
        assert a[k]==b[k],(key,k,a[k],b[k])


def raw_links(data,key,paths):
    assert {x["detail"] for x in data.values()}==set(paths)
    for f in paths:
        raw=index(f,key)
        assert raw.keys()=={i for i,r in data.items() if r["detail"]==f},f
        for k,a in raw.items():
            b=data[k]
            for fld in a.keys()&b.keys():
                if f=="cooling/pairs.csv" and fld in ("host_id","deployment_id"):
                    continue  # Combined keys are checked from both windows below.
                assert b[fld]==a[fld],(f,k,fld)
        if f=="orfeo/windows.csv":
            yield from (v for v in raw.values() if v["source_id"]=="O5P")


def intervals():
    valid=defaultdict(list)
    for x in table("orfeo/intervals.csv"):
        assert x["utc_day"]=="2026-03-02" and x["unit"]=="s"
        left,right=map(num,(x["start_s"],x["end_s"]))
        eq(right-left,x["duration_s"],x["mask_id"])
        assert 0<=left<right<=86400
        valid[x["mask_id"]].append((left,right))
    for mask,z in valid.items():
        z.sort()
        assert all(a[1]<=b[0]+1e-9 for a,b in zip(z,z[1:])),mask
    return valid


def telemetry(r,spans):
    k=r["window_id"]
    a,b=[(datetime.fromisoformat(r[t])-DAY).total_seconds() for t in ("start_utc","end_utc")]
    w=int(r["duration_s"])
    assert w in (60,900) and b-a==w and a%w==0 and 0<=a<b<=86400
    assert k==f"{r['host_id']}_{w}_{int(a)}" and r["session_id"]=="UTC0302"
    for m in ("NG","NGC"):
        mask=r["mask_"+m]
        assert mask==(r["host_id"]+m if m=="NG" or a%10800<900 else ""),k
        if mask: assert mask in spans,k
        seconds=math.fsum(max(0,min(b,u)-max(a,t)) for t,u in spans.get(mask,[]))
        eq(seconds,r["valid_"+m+"_s"],k)
        eq(seconds,w*num(r["coverage_"+m]),k)
        for c in ("NGB" if m=="NG" else "NGCBR"):
            assert bool(r[c+"_"+m+"_W"])==(seconds>0),k
        if seconds:
            base=num(r["N_"+m+"_W"])-num(r["G_"+m+"_W"])
            eq(base,r["B_"+m+"_W"],k)
            if m=="NGC":
                base-=num(r["C_NGC_W"])
                eq(base,r["R_NGC_W"],k)
            eq(base*seconds/3600,r["B_Wh" if m=="NG" else "R_Wh"],k)
    assert num(r["valid_NGC_s"])<=num(r["valid_NG_s"])+1e-6
    assert num(r["check_sum_s"] or 0)<=num(r["valid_NGC_s"])+1e-6
    overlap=math.fsum(max(0,min(b,u)-max(a,t)) for t,u in spans[r["host_id"]+"NGCcheck"])
    eq(overlap,r["check_sum_s"] or 0,k)
    if num(r["check_sum_s"] or 0):
        eq(num(r["C_check_W"])-num(r["Sum_check_W"]),r["closure_W"],k)
    else:
        assert not any(r[c] for c in ("closure_W","C_check_W","Sum_check_W")),k


def other_masks(wins):
    totals=defaultdict(float)
    for x in table("extra/intervals.csv"):
        if flag(x["valid_joint"]):
            totals[x["window_id"]]+=num(x["offset_stop_s"])-num(x["offset_start_s"])
    assert set(totals)=={k for k,r in wins.items() if r["source_id"] in ("J3","S08")}
    for k,v in totals.items():
        eq(v,wins[k]["observed_s"],k)
        assert wins[k]["mask_id"]==k
    joined=defaultdict(float)
    for x in table("trace/intervals.csv"):
        k=x["mask_key"]
        if k not in wins or wins[k]["source_id"]!="T5KIM":continue
        sec=num(x["relative_end_s"])-num(x["relative_start_s"])
        eq(sec,x["duration_s"],k)
        for m in ("NG","NGC"):
            if flag(x[m]):joined[k,m]+=sec
    for w in table("trace/windows.csv"):
        if w["source_id"]=="T5KIM":
            k=w["window_id"]
            assert w["joined_mask"]==k
            for m in ("NG","NGC"):
                eq(joined[k,m],w["valid_join_"+m+"_s"],k)
            eq(num(w["G0_W"])+num(w["G1_W"]),w["G_W"],k)


def intensity(x,t,rows):
    k=x["window_id"]
    assert t["table_row"]==x["run_id"] and t["model"]==x["model"]
    assert t["active"]==x["active_gpus"] and int(t["active"])+int(t["inactive"])==int(x["installed_gpus"])
    rate=num(t["output_tok_s"])
    eq(rate,x["completed_tok_s"],k)
    factor=rate*3600/1000
    n,g,i,c=[num(t[z+"_Wh"]) for z in ("N","G_act","G_inactive","CPU")]
    assert int(t["inactive"])>0 or i==0
    for col,e in (("N",n),("Gactive",g),("Ginact",i),("G",g+i),("C",c),("B",n-g-i),("R",n-g-i-c)):
        eq(e*factor,x[col+"_W"],k)
    for col,formula,energy in (("B","N_W-G_W","3.6*T*(E_N-E_active-E_idle)"),
                               ("R","N_W-G_W-C_W","3.6*T*(E_N-E_active-E_idle-E_CPU)")):
        r=rows["x_"+k+"_"+col]
        assert r["formula"]==formula and r["intensity_formula"]==energy,k
        assert r["intensity_ref"]=="revision/orfeo/rounding/inputs.csv#"+k
        assert r["intensity_unit"]==t["unit"]=="Wh/千生成词元" and r["inactive_gpus"]==t["inactive"]
        assert "组总量" in r["gpu_scope"] and "同一生成词元分母" in r["denominator_assumption"]
        eq(r["T_tok_s"],rate,k)


def window_values(x):
    k=x["window_id"]
    if x["source_id"]=="O5N":
        return {c:num(x[f"N_{m}_W"])-num(x[f"G_{m}_W"])-(num(x["C_NGC_W"]) if c=="R" else 0)
                for c,m in (("B","NG"),("R","NGC")) if num(x["valid_"+m+"_s"])>0}
    if not x["N_W"] or not x["G_W"]:
        return {}
    v=dict(N=num(x["N_W"]),G=num(x["G_W"]))
    v["B"]=v["N"]-v["G"]
    if x["C_W"] or x["C_proxy_W"]:
        assert not (x["C_W"] and x["C_proxy_W"])
        v["C"]=num(x["C_W"] or x["C_proxy_W"])
        v["R"]=v["B"]-v["C"]
    if x["source_id"].startswith("L5-"):
        for c in ("B","R"):
            if c in v:eq(x[c+"_arithmetic_W"],v[c],k)
        return {}
    return v


def check_scale(values,pairs,bwkeys):
    scales=list(table("results/scale.csv"))
    delta=set()
    points=set()
    mix=defaultdict(list)
    racks=index("parameters/rack.csv","reference_id")
    seen_rack=set()
    for r in scales:
        ref,q,g=r["reference"],r["quantity"],r["group"]
        assert flag(r["accepted"]) and r["scope"]
        assert sum(bool(r[name]) for name in ("nodes","racks","active_nodes"))==1
        n=int(r["nodes"] or r["racks"] or r["active_nodes"])
        assert n>0 and r["count_unit"]==("rack" if r["racks"] else "node")
        if g in ("升档端点差","回降削减对照"):
            p=pairs[ref]
            c=q[-1]
            assert q==("d" if g=="升档端点差" else "cut")+c
            key=ref,q,n
            assert key not in delta
            delta.add(key)
            # High->low cut is the negative of the reversed endpoint change.
            a,b=(values[p[t+"_window"]][c] for t in ("from","to"))
            v=b-a if g=="升档端点差" else -(a-b)
            eq(v,r["bias_W"],key)
            hours=.25
        elif g in ("端点等比例","混合部分开机"):
            v=values[ref][q]
            eq(v,r["power_each"],ref)
            if g=="端点等比例":
                assert (ref,q,n) not in points
                points.add((ref,q,n))
                assert r["alternative"]==ref
                hours=1
            else:
                assert n<=int(r["fleet"])
                hours=8
                mix[q].append((ref,n,int(r["fleet"]),v))
        elif g=="A3二选一":
            assert n==2 and r["alternative"]=="A3" and ref not in seen_rack
            seen_rack.add(ref)
            v=num(racks[ref]["N_b_W"])
            eq(v,r["power_W_per_rack"],ref)
            hours=1
        elif g=="同机共享给定基载":
            v=num(r["shared_B_W"])
            assert int(r["services_each"])>=1
            hours=1
        elif g=="共享偏差":
            v=num(r["bias_W"])
            hours=8760
        else:
            assert g=="削减偏差"
            v=num(r["before_bias_W"])-num(r["after_bias_W"])
            eq(v*n/1000,r["cut_bias_kW"],g)
            hours=8760
        for col,val in (("hours",hours),("single_W",v),("subtotal_kW",v*n/1e3),
                        ("power_kW",v*n/1e3),("energy_MWh",v*n*hours/1e6)):
            eq(val,r[col],(ref,q,n,col))
    assert seen_rack==racks.keys()
    assert delta==set(product(pairs,[label+c for label in ("d","cut") for c in "NGCBR"],(100,1000)))
    assert points==set(product(bwkeys,"NGCBR",(100,1000)))
    mixed=index("results/mixed.csv","component")
    assert mixed.keys()==mix.keys()==set("NGBR")
    for c,r in mixed.items():
        z=mix[c]
        assert set(r["refs"].split("|"))=={i[0] for i in z}
        assert sum(i[1] for i in z)==int(r["active"])==650 and sum(i[2] for i in z)==1000
        kw=sum(i[1]*i[3] for i in z)/1000
        eq(kw,r["kW"],c)
        eq(kw*8/1000,r["MWh_8h"],c)
    return dict(rows=len(scales),both_directions=len(delta),absolute=len(points),mixed=len(mixed))

def check():
    if not __debug__: raise RuntimeError("enable assertions")
    wins=index("evidence/windows.csv","window_id")
    pairs=index("evidence/pairs.csv","pair_id")
    bw=index("evidence/bw_pairs.csv","pair_id")
    more=index("parameters/bw_nonadjacent.csv","pair_id")
    data=index("results/step6_interface.csv","row_id")
    fields=index("results/field_dictionary.csv","field")
    sources=index("evidence/sources.csv","source_id")
    assert next(iter(data.values())).keys()==fields.keys() and all(x["definition"] for x in fields.values())
    assert set(k for k in fields if k.startswith("can_"))==set(FORMAL)
    expected=set()
    counts=Counter()
    def take(i,kind,key,dep,alt,component,count="node",unit=None):
        assert i not in expected,i
        expected.add(i)
        x=data[i]
        assert (x["row_type"],x["record_keys"],x["dependencies"],x["alternative_group"],x["component"])==(kind,key,dep,alt,component),i
        assert (x["count_unit"],x["unit"])==(count,unit or UNITS[count]),i
        assert x["interface_version"]=="5.1" and not flag(x["observed_event"]),i
        assert not any(flag(x[z]) for z in FORMAL),i
        assert not any(flag(x[z]) for z in ("formal_direct","formal_split","formal_residual") if x[z]),i
        assert not any(x[z] for z in ("predicted_W","direct_W","split_W","residual_W","calibration_ref","record_id","baseline_W","route")),i
        assert sum(bool(x[z]) for z in POWER)<=1,i
        allowed={"window":["derived_W"],"contrast":["signed_delta_W"],"reference":["measured_W","scenario_W"],
                 "demand":["diagnostic_W"],"proxy":["derived_W"],"incomplete":[]}
        assert all(z in allowed[kind] for z in POWER if x[z]),i
        if x["source_id"]:
            assert x["family_id"]==sources[x["source_id"]]["family_id"],i
        else:assert kind=="demand" and not key,i
        if kind!="demand":assert x["use_mode"]=="X" and not x["target_id"],i
        if kind!="contrast" or key not in bw:assert not any(x[z] for z in DIRECTIONS),i
        counts[kind]+=1
        return x
    originals=raw_links(wins,"window_id",["orfeo/windows.csv","evidence/bw_windows.csv","evidence/base_windows.csv",
                "compressed/windows.csv","trace/windows.csv","extra/windows.csv","cooling/windows.csv"])
    inputs=index("revision/orfeo/rounding/inputs.csv","window_id")
    assert inputs.keys()=={k for k,x in wins.items() if x["source_id"]=="O5P"}
    for paper in originals:
        intensity(paper,inputs[paper["window_id"]],data)
    list(raw_links(pairs,"pair_id",["orfeo/pairs.csv","evidence/bw_pairs.csv","trace/pairs.csv","extra/pairs.csv","cooling/pairs.csv"]))
    spans=intervals()
    other_masks(wins)
    values={}
    numeric=Counter()
    for k,r in wins.items():
        s=r["source_id"]
        assert not flag(r["eligible_B"]) and not flag(r["eligible_R"]),k
        if s=="O5N":telemetry(r,spans)
        v=values[k]=window_values(r)
        count,unit=("node_equivalent",None) if k=="L5-F14" else ("meter_group","W/计量口径") if s.startswith("CT-") else ("meter_group","W/柜内测点组") if s=="T5UTIL" else ("node",None)
        for c,m in (("B","NG"),("R","NGC")):
            cols=[col for col in (c+"_W",c+"_proxy_W",c+"_"+m+"_W") if r.get(col)]
            assert len(cols)==int(c in v),(k,c,cols)
            if c not in v:continue
            eq(v[c],r[cols[0]],k)
            x=take("x_"+k+"_"+c,"window",k,"evidence/windows.csv#"+k,k,c,count,unit)
            eq(v[c],x["derived_W"],k)
            assert x["value_type"]=={"S02":"reported_difference","O5P":"inverted_estimate","O5N":"telemetry_X"}.get(s,"proxy"),k
            if c!="R" or s!="O5N":assert not x["B_on_NGC_W"],k
            same(x,r,"source_id family_id host_id deployment_id state start_utc end_utc installed_gpus active_gpus session_id block_id run_id",k)
            assert x["boundary"]==(r["boundary"] or r["evidence_grade"]),k
            assert x["duration_s"]==(r["duration_s"] or r["nominal_total_s"]),k
            assert x["validity_mask"]==(r["mask_"+m] or r["mask_id"] or r["joined_mask"]),k
            assert x["valid_s"]==(r["valid_"+m+"_s"] or r["observed_s"]),k
            if x["valid_s"]:
                assert flag(x["eligible_X_95"])==(num(x["valid_s"])>=.95*num(x["duration_s"])),k
            else: assert not x["eligible_X_95"],k
            if s=="O5N":
                assert x["formula"]==("N_NG_W-G_NG_W" if c=="B" else "N_NGC_W-G_NGC_W-C_NGC_W")
                if c=="R":eq(x["B_on_NGC_W"],num(r["N_NGC_W"])-num(r["G_NGC_W"]),k)
            if s=="J3" and c=="R":assert x["value_type"]=="proxy" and cols==["R_proxy_W"]
            numeric["window_"+c]+=1
        if not v:
            x=take("x_"+k,"incomplete",k,"evidence/windows.csv#"+k,k,"B R",count,unit)
            same(x,r,"source_id family_id host_id deployment_id start_utc end_utc",k)
            assert x["value_type"]==("arithmetic_only" if r["B_arithmetic_W"] else "missing")
    assert bw.keys()=={k for k,r in pairs.items() if r["source_id"]=="S02"}
    assert not set(pairs)&more.keys()
    bwkeys={k for k,x in wins.items() if x["source_id"]=="S02"}
    expected_pairs=set()
    for dep in ("BWQ","BWG"):
        keys=sorted((k for k in bwkeys if wins[k]["deployment_id"]==dep),key=lambda k:num(wins[k]["plan_req_s"]))
        assert [num(wins[k]["plan_req_s"]) for k in keys]==[1,2,4,8,16]
        expected_pairs.update(combinations(keys,2))
    actual=set()
    for k,p in {**pairs,**more}.items():
        assert not flag(p["observed_event"]) and not any(p[z] for z in ("transition_Wh","delay_s","recovery_s")),k
        a,b=p["from_window"],p["to_window"]
        before,after=wins[a],wins[b]
        assert a!=b and p["source_id"]==before["source_id"]==after["source_id"],k
        assert (before["state"],after["state"])==(p["from_state"],p["to_state"]),k
        for f in ("host_id","deployment_id"):
            assert p[f]=="|".join(dict.fromkeys([before[f],after[f]])),(k,f)
        is_bw=k in bw or k in more
        if is_bw:
            actual.add((a,b))
            assert p["from_rate"]==before["plan_req_s"] and p["to_rate"]==after["plan_req_s"]
            assert (k in bw)==(num(p["to_rate"])==num(p["from_rate"])*2)
        for c in "NGCBR":
            cols=[f for f in ("delta"+c+"_W","delta"+c+"_proxy_W") if p.get(f)]
            assert len(cols)==int(c in values[a] and c in values[b]),(k,c)
            if not cols:continue
            d=values[b][c]-values[a][c]
            eq(p[cols[0]],d,k)
            if c not in "BR":continue
            if is_bw:
                eq(p["cut"+c+"_W"],-d,k)
                eq(p["reverse_cut"+c+"_W"],d,k)
            if k in more:continue
            x=take("dx_"+k+"_"+c,"contrast",k,"evidence/pairs.csv#"+k,k,"d"+c)
            same(x,p,"source_id family_id from_window to_window from_state to_state validity_mask host_id deployment_id boundary",k)
            assert x["baseline_id"]==a and x["formula"]=="after-before"
            eq(x["signed_delta_W"],d,k)
            assert x["value_type"]==("reported_endpoint" if is_bw else "conditional_endpoint"),k
            assert x["eligible_X_95"]==p["passed95"],k
            if x["eligible_X_95"]:
                assert flag(x["eligible_X_95"])==all(flag(z["passed95"]) for z in (before,after)),k
            if is_bw:
                for z,t in zip(DIRECTIONS,(d,-d,-d,d)):eq(x[z],t,k)
            numeric["contrast_"+c]+=1
    assert expected_pairs==actual and len(actual)==len(bw)+len(more)
    bases=index("parameters/base.csv","reference_id")
    for k,r in bases.items():
        x=take("ref_"+k,"reference",k,"parameters/base.csv","A3" if r["unit"]=="rack" else k,"N",r["unit"])
        assert x["source_id"]==r["source_id"] and x["family_id"]==r["family"] and x["upstream_refs"]==k
        assert x["boundary"]==r["N_port"] and x["lower_exclusive_W"]==r["lower_exclusive_W"]
        estimate=flag(r["estimate"])
        assert (x["measured_W"],x["scenario_W"])==(("",r["N_b_W"]) if estimate else (r["N_b_W"],""))
        if r["scenario_B_W"]:
            m=take("model_"+k,"reference",k,"parameters/base.csv#"+k,k,"B")
            assert k=="F10" and m["boundary"]=="component_model" and m["value_type"]=="scenario"
            same(m,x,"source_id family_id model upstream_refs",k)
            eq(m["scenario_W"],r["scenario_B_W"],k)
            eq(m["scenario_W"],700,k)
    assert "model_F10" in expected
    for k,r in index("history/tpb_conditional_X.csv","run_id").items():
        b=num(r["ipmi_candidate_W"])-num(r["visible0_W"])-num(r["visible1_W"])
        eq(b,(num(r["total_energy_J"])-num(r["gpu_energy_J"]))/num(r["duration_s"]),k)
        for c,v,col in (("B",b,"signed_X_W"),("R",b-num(r["package0_W"])-num(r["package1_W"]),"X_minus_package_proxy_W")):
            x=take("tp_"+k+c,"proxy",k,"history/tpb_conditional_X.csv",k,c)
            assert x["value_type"]=="proxy" and x["source_id"]=="S01" and x["run_id"]==k
            eq(v,r[col],k)
            eq(v,x["derived_W"],k)
    targets=index("scope/targets_v1.csv","target_id")
    scored=index("validation/all_targets.csv","target_id")
    assert targets.keys()==scored.keys()
    links=0
    for k,r in targets.items():
        t=scored[k]
        q=r["quantity"]
        assert (t["mode"],t["quantity"],t["applicable"])==(r["usage_mode"],q,r["applicable"])
        assert not any(flag(t[f]) for f in ("formal","transfer"))
        alt="_".join([r["group_id"],t["mode"],q[1:]])
        x=take("req_"+k,"demand",t["keys"],"validation/all_targets.csv#"+k,alt,q,r["unit"])
        assert x["target_id"]==k and x["upstream_refs"]==r["step3_refs"] and x["use_mode"]==r["usage_mode"]
        assert x["decision_status"]==t["status"] and x["diagnostic_W"]==t["diagnostic_W"]
        if t["keys"]:
            pts=t["keys"].split("|")
            assert x["value_type"]=="reference_link" and t["mode"]=="X" and x["source_id"]=="S02"
            assert len(pts)==len(q)-1 and len(pts)==len(set(pts))
            for i in pts:
                same(x,wins[i],"source_id family_id host_id deployment_id model installed_gpus active_gpus boundary",k)
            assert [wins[i]["plan_req_s"] for i in pts]==r["planned_level"].split("→")[-len(pts):]
            assert x["to_window"]==pts[-1] and x["from_window"]==(pts[0] if len(pts)>1 else "")
            eq(x["diagnostic_W"],values[pts[-1]][q[0]]-(values[pts[0]][q[0]] if len(pts)>1 else 0),k)
            links+=1
        else:
            assert x["value_type"]==("missing" if flag(r["applicable"]) else "not_applicable")
            assert not x["diagnostic_W"] and not x["conditional_W"] and not x["source_id"],k
    assert expected==data.keys()
    scale=check_scale(values,bw,bwkeys)
    return dict(status="PASS",rows=len(data),types=dict(counts),numeric=dict(numeric),
                recomputed=sum(numeric.values()),intensity_formulas=2*len(inputs),reference_links=links,
                masks=len(spans),BW_endpoint_pairs=len(actual),scale=scale)


if __name__=="__main__":
    print(json.dumps(check(),ensure_ascii=False))
