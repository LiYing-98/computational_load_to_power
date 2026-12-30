"""No production imports. Compare archived observations and fresh outputs after running old checkers."""
from pathlib import Path
from math import fsum, isclose, isfinite
from collections import Counter
import csv,hashlib,gzip,json,re,os

def read(p):
    return json.loads(p.read_text("utf-8-sig"))

def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def table(p,rows):
    with p.open("x",encoding="utf-8-sig",newline="") as stream:
        w=csv.DictWriter(stream,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

def subset(d,fields):
    return {k:d[k] for k in fields.split()}

def compare(tag,old,new):
    if type(old) in (float,int):
        assert type(new) in (float,int) and isfinite(new)
        if type(old) is int:
            assert old==new,(tag,old,new)
        else:
            assert isclose(old,new,abs_tol=1e-6,rel_tol=1e-9),(tag,old,new)
        return abs(old-new)
    if isinstance(old,dict):
        return max((compare(tag+"/"+k,v,new[k]) for k,v in old.items()),default=0)
    if isinstance(old,list):
        return max((compare(tag+"/"+str(j),a,b) for j,(a,b) in enumerate(zip(old,new,strict=True))),default=0)
    assert old==new and type(old)==type(new),(tag,old,new)
    return 0

def summarize(O,F,N,B):
    T=B/"runs/02"
    G=T/"regression"
    M=F/"legacy"
    maprows=[]
    def item(group,case,baseline,review,note,observed,err=0):
        maprows.append({"组":group,"项目":case,"旧证据":Path(os.path.relpath(baseline,N)).as_posix(),
                        "新证据":Path(os.path.relpath(review,N)).as_posix(),"迁移与判定":note,
                        "实测":observed,"与旧值最大绝对差":err,"结果":"PASS"})
    def log(key):
        row=read(O/(key+".log.json"))
        assert row["exit"]==0
        return row
    for k in ("unit","probe","interface_generator"):
        assert "cooling21/2.1.2 src/cooling21.py "+sha(N/"src/cooling21.py") in log(k)["stdout"]
    assert "cooling21/2.1.1 src/cooling21.py "+sha(B/"src/cooling21.py") in log("old_unit")["stdout"]
    def units(row):
        return re.findall(r"^(test_\w+) .* \.\.\. ok\s*$",row["stderr"],re.M)
    cases=units(log("unit"))
    assert len(cases)==len(set(cases))==23 and cases==units(log("old_unit"))==units(read(G/"unit.log.json"))
    old_domain=read(O/"old_domain.json")
    assert old_domain["rejected"] and not read(O/"new_domain.json")["rejected"]
    for case in cases:
        if case=="test_input_guards":
            item("unit",case,O/"old_domain.json",O/"new_domain.json",
                 "仅替换旧 DX [-10,45] 必须报错的断言。改验可用闭区间、紧邻越域与错序、等端、无穷、零温升。保留其余旧检查。",
                 "旧版拒绝："+old_domain["error"]+"。新版接受，四点有效性 False True True False。","口径变化")
        else:
            item("unit",case,O/"old_unit.log.json",O/"unit.log.json","原断言保留","两版本均成功")
    phys=json.loads(log("physics")["stdout"])
    assert phys["ok"] and phys["cases"]==18
    def keyed(path):return {v["id"]:v for v in read(path)["results"]}
    prior=keyed(G/"physics_actual.json")
    fresh=keyed(O/"physics_actual.json")
    assert fresh.keys()==prior.keys() and len(prior)==18
    for k,v in fresh.items():
        item("physics",k,G/"physics_actual.json",O/"physics_actual.json",
             "旧物理检查器逐字段校核，追加与前版实测对照",json.dumps(v),compare(k,prior[k],v))
    sc=json.loads(log("switching")["stdout"])
    assert sc["trace_check"]=="matched" and len(sc["cases"])==17
    oldsw=read(G/"switch_actual.json")
    newsw=read(O/"switch_actual.json")
    for k,v in sc["cases"].items():
        item("switch",k,G/"switch_actual.json",O/"switch_actual.json","原分钟模式、热量和事件检查全部保留",
             json.dumps(v),compare(k,oldsw[k],newsw[k]))
    oldrep=read(G/"switch_report.json")
    rep=read(O/"switch_report.json")
    assert len(rep)==33 and oldrep.keys()==rep.keys()
    assert rep["two_thresholds"]["switches"]==2
    assert all(rep["single_"+str(j)]["switches"]==60 for j in (16,17,18))
    for s in ("fixed","capacity"):
        assert [rep[s+"_cross_H"+str(h)]["switches"] for h in (0,2)]==[59,0]
        m=rep[s+"_forced"]
        assert (m["switches"],m["protection_events"])==(59,30)
    for k,v in rep.items():
        keys="switches protection_events ordinary exit_FC shortest_s reverse_within_s durations_s"
        diff=compare(k,subset(oldrep[k],keys),subset(v,keys))
        if k not in sc["cases"]:
            item("supplement",k,G/"switch_report.json",O/"switch_report.json",
                 "沿用 H=0..3 扰动并逐个核对反转计数及驻留时间",str(subset(v,"switches protection_events")),diff)
    assert json.loads(log("interfaces")["stdout"])["interface_records_matched"]==16
    pi=read(G/"interfaces_actual.json")
    for k,v in read(O/"interfaces_actual.json").items():
        fields="rejected" if v.get("rejected") else "T0_C T1_C P_cool_kW Q_cool_kW E_cool_kWh valid_s complete"
        if "hour_s" in v: fields=" ".join(v.keys())
        assert all(name in v for name in fields.split()),(k,v.keys())
        got=subset(v,fields)
        item("interface",k,G/"interfaces_actual.json",O/"interfaces_actual.json","保留原检查并对照归档输出",
             json.dumps(got),compare(k,subset(pi[k],fields),got))
    more=read(O/"interface/more_offsets.json")
    assert 2700<more["fourth"]["hour_s"]<3600
    for k,v in more.items():
        item("offsets",k,G/"interface/more_offsets.json",O/"interface/more_offsets.json",
             "附加第四刻钟和跨月越带时刻",json.dumps(v),compare(k,read(G/"interface/more_offsets.json")[k],v))
    edges=read(O/"edges/summary.json")
    oldedges=read(T/"edges/summary.json")
    assert edges["ok"] and edges["passed"]==22 and oldedges["results"].keys()==edges["results"].keys()
    assert edges["source"]["src/cooling21.py"]==sha(N/"src/cooling21.py")
    for k,v in edges["results"].items():
        base=oldedges["results"][k]
        assert v["passed"] and v["checks"]>=base["checks"] and v["rejected"]>=base["rejected"]
        assert hashlib.sha256(gzip.decompress((O/"edges"/v["trace"]).read_bytes())).hexdigest()==v["trace_sha256"]
        item("edge",k,T/"edges"/base["trace"],O/"edges"/v["trace"],
             "保留原断言，另拒绝 v2.1.1 年末断点" if k.endswith("_integrity") else "保留原断言",
             str(subset(v,"checks rejected first_difference")),"全部断言通过")
    seasonal=read(O/"season_check.json")
    assert seasonal["ok"] and seasonal["steps"]==311040 and not seasonal["production_imports"]
    assert sha(O/"seasons/drivers.csv")==sha(N.parent/"revision/runs/03/seasons/drivers.csv")
    oldsh=read(T/"audit/seasonal.json")
    for k,v in seasonal["scenarios"].items():
        assert v["ok"] and v["counts"]["steps"]==51840
        observed=subset(v["replayed"],"E_cool_kWh switches protections valid_s T1_C out_band_s")
        item("season",k,T/"audit/seasonal.json",O/"season_check.json",
             "读取归档驱动确切数值，保留旧独立季节复算器，逐步对照",json.dumps(observed),
             compare(k,subset(oldsh["scenarios"][k]["replayed"]," ".join(observed)),observed))
    checks=read(M/"checks.json")
    old=read(N/"runs/before/legacy/checks.json")
    assert checks["all_passed"] and checks["passed"]==old["passed"]==36
    assert checks["entry_sha256"]==sha(N/"src/cooling21.py")
    assert old["entry_sha256"]==sha(B/"src/cooling21.py")
    assert old["results"].keys()==checks["results"].keys()
    corrected=read(F/"first60_corrected.json")
    native=read(O/"native/metadata.json")
    assert native["sha256"]==checks["entry_sha256"] and native["version"]=="cooling21/2.1.2"
    assert corrected.keys()==native["cases"].keys()
    wave,steps=[],[]
    # Compare same-version actual before/after data with the fixture archive.
    for key,status in checks["results"].items():
        assert status["ok"] and old["results"][key]["ok"]
        file=key+".json"
        newdata=read(M/file)
        baseline=N/"runs/before/legacy"/file
        previous=read(baseline)
        archived=read(T/"new"/file)
        if isinstance(previous,list):
            assert len(previous)==len(newdata)==len(archived)==62
            with gzip.open(O/"native"/(key+".jsonl.gz"),"rt",encoding="utf8") as stream:
                records=[json.loads(line) for line in stream]
            assert len(records)==744
            maxerr=0
            for j,(before,now,original) in enumerate(zip(previous,newdata,archived,strict=True)):
                assert now["minute"]==j+1
                for ref in (before,original):
                    fields="minute to it mode switches protections short elec"
                    maxerr=max(maxerr, compare(key,subset(ref,fields),subset(now,fields)))
                ticks=records[j*12:(j+1)*12]
                assert all(d["minute"]==j+1 and d["step"]==j*12+i and d["segment"]["duration_s"]==5 
                           and d["inputs"]["T_out_C"]==now["to"] and d["inputs"]["it_kW"]==now["it"]
                           for i,d in enumerate(ticks))
                energy=fsum(d["segment"]["P_cool_kW"]*5 for d in ticks)/3600
                maxerr=max(maxerr,compare(key,now["elec"],energy))
                assert now["mode"]==ticks[-1]["state"]["mode"]
                assert now["switches"]==sum(d["segment"]["switched"] for d in ticks)
                assert now["protections"]==sum(d["segment"]["protection"] for d in ticks)
                if now["state_after_minute"] is not None:
                    assert now["state_after_minute"]==ticks[-1]["state"],(key,j+1,"checkpoint mismatch")
            e60=fsum(z["elec"] for z in newdata[:60])
            switched=sum(z["switches"] for z in newdata[:60])
            protected=sum(z["protections"] for z in newdata[:60])
            integrated=fsum(d["segment"]["P_cool_kW"]*5 for d in records[:720])/3600
            archived61=status["observed"]["first60_kWh"]
            compare(key,e60+newdata[60]["elec"],archived61)
            assert archived61>e60 and corrected[key]["switches60"]==switched
            compare(key,e60,integrated)
            compare(key,e60,corrected[key]["kWh60"])
            wave.append(dict(case=key,seconds=3600,steps=720,kWh60=e60,native_kWh60=integrated,
                             abs_kWh=abs(integrated-e60),switches60=switched,protections60=protected,
                             excluded_minute61_kWh=newdata[60]["elec"],archived_stat_kWh61=archived61))
            item("legacy36",key,baseline,M/file,
                 "62 个分钟窗不变。首小时电量改用 1–60 分钟，另以 720 步原生积分核对",
                 str(subset(wave[-1],"kWh60 switches60 protections60")),maxerr)
        else:
            y=newdata["second"]
            fields=("duration_s valid_s complete reason E_cool_kWh known_cool_kWh P_cool_kW T1_C T_max_C "
                    "first_out_s out_band_s mode_end switches protections fc_limited_s unmet_s shortfall_kWh "
                    "heat_deficit_kWh signed_heat_kWh")
            segkeys=("mode duration_s start_s T_out_C Q_load_kW Q_req_kW Q_act_kW P_cool_kW COP V_req_m3_s "
                     "T0_C T1_C switched protection fc_limited fc_cap_lock fc_lock_set fc_lock_cleared")
            maxerr=0
            for part in ("first","second"):
                assert newdata[part]["segments"][0]["T_out_C"]==14.99
                for ref in (previous[part],archived[part]):
                    maxerr=max(maxerr,compare(key,subset(ref,fields),subset(newdata[part],fields)))
                    for i,(v,n) in enumerate(zip(ref["segments"],newdata[part]["segments"],strict=True)):
                        maxerr=max(maxerr,compare(key+"/"+part+"/"+str(i),subset(v,segkeys),subset(n,segkeys)))
            if "_1050_" in key:
                assert y["reason"]=="room_outside" and y["next_state"] is None and y["E_cool_kWh"] is None
                assert y["P_cool_kW"] is None and 0<y["valid_s"]<900 and y["known_cool_kWh"]>0
            else:
                assert y["complete"] and y["valid_s"]==900
            steps.append(dict(case=key,outdoor_C=14.99,segments=len(y["segments"]),**subset(y,fields),max_abs=maxerr))
            item("legacy36",key,baseline,M/file,"14.99℃ 阶跃双窗及所有段的热量、模式和有效前缀逐项对照",
                 str(subset(y,"valid_s E_cool_kWh known_cool_kWh T1_C reason")),maxerr)
    assert len(wave)==20 and len(steps)==16
    table(O/"first60.csv",wave)
    table(O/"transient.csv",steps)
    table(O/"mapping.csv",maprows)
    counts=dict(Counter(row["组"] for row in maprows))
    assert counts==dict(unit=23,physics=18,switch=17,supplement=16,interface=16,offsets=2,edge=22,season=6,legacy36=36)
    return dict(passed=counts, mapping_rows=len(maprows), old_rejected=old_domain["error"],
                edge_checks=edges["checks"], edge_rejections=edges["rejections"], legacy_wave_steps=len(wave)*744,
                first60_max_abs_kWh=max(z["abs_kWh"] for z in wave),
                second_window_segments=sum(z["segments"] for z in steps),
                transient_max_error=max(z["max_abs"] for z in steps), physical_max_abs=phys["max_abs"],
                seasonal_steps=seasonal["steps"],switching=sc["cases"], interface_additional=more)
