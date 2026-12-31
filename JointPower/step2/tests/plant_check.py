"""Arithmetic and archive checks; standard library only, no model calls."""
import argparse
import csv
from datetime import datetime, timedelta
import gzip
from hashlib import sha256
import json
from math import isclose, fsum
from pathlib import Path

PIN="0556cecfc7454778cdb0cb54d9fbaaf55ec59bc54c0578fdac5ac73014169c00"
DEVICES={"dell_z9864f_atis":("N1",1063.73),"ibm_fs5300_12":("S1",662.),"aten_kg0016_220":("R1",34.6)}


def check(ok,key):
    if not ok:
        raise ValueError(key)


def read(path):
    if path.suffix==".gz":
        with gzip.open(path,"rb") as h:
            return json.load(h)
    return json.loads(path.read_bytes())


def table(path):
    op=gzip.open if path.suffix==".gz" else open
    with op(path,"rt",encoding="utf-8-sig",newline="") as h:
        yield from csv.DictReader(h)


def plus(t,seconds):
    return (datetime.fromisoformat(t)+timedelta(seconds=seconds)).isoformat()


def verify_weather(base):
    # Recover the 2026 source byte for byte from mapped numbers, without the project.
    digest=sha256(b"start,duration_s,T_out_C,solar_W_m2,source\r\n")
    source={}
    for i,r in enumerate(table(base/"map_A.csv.gz"),2):
        time=r["source_start"]
        t,g=float(r["T_out_C"]),float(r["solar_W_m2"])
        source[time[5:13]]=(time,str(i),t,g)
        digest.update(f"{time},3600,{t:.12f},{g:.12f},synthetic_hourly_hold\r\n".encode())
    check(len(source)==8760 and digest.hexdigest()==PIN,"source reconstruction SHA-256")
    n=0
    for k,year,hours in [("C",2027,72),("A",2025,8760),("B",2040,8784),("D",2029,8760)]:
        start=f"{year}-01-01T00:00:00+08:00"
        for j,r in enumerate(table(base/f"map_{k}.csv.gz")):
            target=plus(start,3600*j)
            check(r["start"]==target and r["end"]==plus(target,3600) and r["duration_s"]=="3600"
               and r["source_sha256"]==PIN and r["source"]=="synthetic_hourly_hold",target)
            suffix=target[5:13]
            keys=[suffix] if suffix[:5]!="02-29" else ["02-28"+suffix[5:],"03-01"+suffix[5:]]
            check(r["rule"]==("month_day_hour" if len(keys)==1 else "mean_feb28_mar01"),target)
            for idx,key in enumerate(keys):
                tag="2" if idx else ""
                check((r["source_start"+tag],r["source_line"+tag])==source[key][:2],target)
            if len(keys)==1:
                check(not r["source_start2"] and not r["source_line2"],target)
            for i,field in enumerate(("T_out_C","solar_W_m2"),2):
                check(float(r[field])==sum(source[key][i] for key in keys)/len(keys),target+" "+field)
            n+=1
        check(j+1==hours,"incomplete "+k)
    return dict(hours=n,reconstructed_sha256=digest.hexdigest())


def state(q):
    if q is None:
        return
    obj={k:v for k,v in q.items() if k not in ("_origin","checksum")}
    check(q["checksum"]==sha256(json.dumps(obj,sort_keys=True,separators=(",",":"),
            allow_nan=False).encode()).hexdigest(),"invalid state "+q["start"])
    if "_origin" in q:
        age=(datetime.fromisoformat(q["start"])-datetime.fromisoformat(q["_origin"])).total_seconds()
        check((age%5)*1e6==q["phase_us"] and bool(q["hold"])==bool(q["phase_us"]),"phase "+q["start"])


class Audit:
    def __init__(self):
        self.maximum={}
        self.receipts=self.substeps=self.values=0

    def compare(self,x,y,unit,field):
        self.values+=1
        check(isclose(x,y,rel_tol=1e-9,abs_tol=1e-6),f"{self.at} {field} {x} != {y}")
        err=abs(x-y)
        if unit not in self.maximum or err>self.maximum[unit]["abs"]:
            self.maximum[unit]=dict(abs=err,where=self.at,field=field)

    def receipt(self,site,reply,name):
        self.receipts+=1
        y=reply
        self.at=name+" "+y["start"]
        self.check_heat(site,y)
        self.at=name+" "+y["start"]
        c=self.compare
        if y["shared_kW"] is not None:
            total=0
            ids=set()
            for item in y["external"]["trace"]["items"]:
                check(item["id"] not in ids and (item["source"],item["unit_W"])==DEVICES[item["device"]],
                      self.at+" equipment")
                ids.add(item["id"])
                reg=site["plan"]["groups"][item["group"]][0]
                check(all(item[k]==reg[k] for k in ("id","device","count")),self.at+" equipment binding")
                total+=item["count"]*DEVICES[reg["device"]][1]/1000
            check(len(ids)==3,self.at+" missing group")
            c(total,y["shared_kW"],"kW","shared")
            if y["window"]["server_kW"] is not None:
                c(y["it_kW"],total+y["window"]["server_kW"],"kW","IT")
        check(y["aux_kW"]==site["aux_kW"],self.at+" aux")
        if y["complete"]:
            check(y["center_valid_s"]==y["duration_s"] and y["thermal_complete"],self.at+" coverage")
            c(y["center_kW"],y["it_kW"]+y["cooling_kW"]+y["aux_kW"]+y["loss_kW"],"kW","supply sum")
            c(y["center_kW"],y["it_kW"]/site["eta_IT"]+
                   (y["cooling_kW"]+y["aux_kW"])/site["eta_nonIT"],"kW","two branches")
        else:
            check(y["center_kW"] is None and y["loss_kW"] is None,self.at+" partial")
        if y["center_valid_s"]:
            h=y["center_valid_s"]/3600
            known=y["it_kW"]*h/site["eta_IT"]+(y["known_cooling_kWh"]+y["aux_kW"]*h)/site["eta_nonIT"]
            c(known,y["known_center_kWh"],"kWh","prefix center")
            c(known-(y["it_kW"]+y["aux_kW"])*h-y["known_cooling_kWh"],y["known_loss_kWh"],"kWh","prefix loss")
        else:
            check(y["known_center_kWh"] is None,self.at+" null inlet")

    def check_heat(self,site,y):
        model=site["spec"]
        r,d,f=model["room"],model["dx"],model["fc"]
        air=r["rho_kg_m3"]*r["cp_kJ_kgK"]*r["air_volume_m3"]
        inertia=air*model["mass"]["k_C"]
        conductance=(r["wall_exposed_m2"]*r["wall_U_W_m2K"]+r["roof_exposed_m2"]*r["roof_U_W_m2K"])/1000
        h=y["thermal"]
        x=y["cooling_input"]
        key=self.at
        c=self.compare
        state(y["next_state"])
        seconds=0
        temp=h["T0_C"]
        energies=[]
        modes={"FC":0.,"DX":0.}
        unmet=0
        for a in h["segments"]:
            self.substeps+=1
            self.at=key+"+"+str(seconds)
            check(seconds==a["start_s"] and temp==a["T0_C"],self.at+" discontinuity")
            dt=a["duration_s"]
            ti=a["T_decision_C"]
            to=x["T_out_C"]
            load=x["it_kW"]+(to-ti)*(conductance+air*r["ach_per_h"]/3600)+r["other_sensible_kW"]
            load+=r["light_W_m2"]*r["length_m"]*r["width_m"]/1000
            load+=x["solar_W_m2"]*r["solar_effective_fraction"]*r["solar_area_m2"]/1000
            c(a["Q_load_kW"],load,"kWth","room load")
            c((a["T1_C"]-temp)*inertia,dt*(load-a["Q_act_kW"]),"kJ","storage")
            c(a["T1_C"],temp+dt*(load-a["Q_act_kW"])/inertia,"C","room temperature")
            request=max(0.,load+inertia*(ti-a["set_C"])/model["control"]["restore_tau_s"])
            c(a["Q_req_kW"],request,"kWth","request")
            if a["mode"]=="DX":
                nominal=d["t_in_rated_C"]-d["evap_gap_K"]
                inner=ti-d["evap_gap_K"]
                outer=max(to,d["cop_min_outdoor_C"])
                check(outer==a["T_out_eff_C"] and d["outside_domain_C"][0]<=to<=d["outside_domain_C"][1],
                      self.at+" DX temperature domain")
                eff=(d["t_out_rated_C"]+d["cond_gap_K"]-nominal)/(nominal+273.15)
                cop=d["q_rated_per_unit_kW"]/d["p_rated_per_unit_kW"]*eff*(inner+273.15)/(outer+d["cond_gap_K"]-inner)
                power=a["Q_act_kW"]/cop
            elif a["mode"]=="FC":
                check(f["outside_domain_C"][0]<=to<=f["outside_domain_C"][1] and ti>to,self.at+" FC domain")
                volume=a["Q_act_kW"]*1000/(f["epsilon_net"]*f["rho_kg_m3"]*f["cp_J_kgK"]*(ti-to))
                c(volume,a["V_req_m3_s"],"m3/s","FC flow")
                power=volume*f["dp_eq_Pa"]/f["eta_eq"]/1000
            else:
                check(a["mode"] is None and a["Q_act_kW"]==0,self.at+" idle")
                power=0
            c(a["P_cool_kW"],power,"kW","cooling electrical")
            if a["mode"]:
                modes[a["mode"]]+=dt
            unmet+=dt if a["Q_req_kW"]>a["Q_act_kW"] else 0
            seconds+=dt
            temp=a["T1_C"]
            energies.append(power*dt/3600)
        check(seconds==y["valid_s"] and y["T1_C"]==temp and y["unmet_s"]==unmet and
              all(modes[m]==y[m+"_s"] for m in modes),self.at+" time and modes")
        c(fsum(energies),y["known_cooling_kWh"],"kWh","cooling energy")
        if y["thermal_complete"]:
            check(seconds==y["duration_s"] and plus(y["start"],seconds)==y["next_state"]["start"]
                  and y["next_state"]["T_C"]==temp,self.at+" thermal end")
            c(y["cooling_kW"],fsum(energies)*3600/seconds,"kW","mean cooling")
        else:
            check(y["next_state"] is None and y["cooling_kW"] is None,self.at+" failed thermal state")


def inspect_core(base,meter):
    result=verify_weather(base)
    summary=read(base/"summary.json")
    check(summary["status"]=="PASS" and not summary["formal"] and summary["source"]["sha256"]==PIN,"scope")
    rejected=read(base/"rejections.json")
    check(len(rejected)==13 and all(x["expected"] in x["reason"] for x in rejected.values()),"rejections")
    cases=read(base/"probes.json.gz")
    check(len(cases)==29,"missing probes")
    for key,item in cases.items():
        state(item["state"])
        meter.receipt(item["site"],item["reply"],key)
    y={k:v["reply"] for k,v in cases.items()}
    check(y["cold"]["FC_s"]==60 and y["winter_dx"]["DX_s"]==60 and y["cross"]["switches"]==1,"winter")
    check(y["cross"]==y["repaired"] and y["gap"]["reason"]=="missing_input" and
          y["postgap"]["reason"]=="no_restart_state","repair")
    check(y["supply_short"]["complete"] and y["supply_short"]["out_band_s"]>0 and
          y["partial_prefix"]["reason"]=="room_outside" and
          0<y["partial_prefix"]["center_valid_s"]<900 and y["repair_partial"]["complete"],"partial")
    check(y["aux_missing"]["thermal_complete"] and not y["aux_missing"]["complete"] and
          y["after_aux"]["complete"] and y["missing_server"]["it_kW"] is None,"gaps")
    eq=0
    for code in "ABCD":
        design=read(base/f"design_{code}.json.gz")
        meter.receipt(design["site"],design["reply"],code+" design")
        for j,sample in enumerate(read(base/f"sample_{code}.json.gz")):
            state(sample["before"])
            meter.receipt(design["site"],sample["reply"],code+str(j))
        timers=summary["timings"][code]
        cursor=timers["first_state"]["start"]
        for i,row in enumerate(table(base/f"timings_{code}.csv.gz")):
            check(row["reference_sha256"]==row["cached_sha256"] and row["start"]==cursor,code+" benchmark")
            cursor=plus(cursor,int(row["duration_s"]))
            eq+=1
        check(cursor==timers["last_state"]["start"] and i+1==timers["exact_equal"]==432,code+" timing length")
    return dict(**result,probes=len(cases),rejected=len(rejected),matched_records=eq)


def check_pair(rows,summary,meter):
    seconds=sum(int(r["duration_s"]) for r in rows)
    check(seconds==summary["duration_s"]==86400 and len(rows)==summary["segments"] and
          rows[0]["start"]==summary["start"] and rows[-1]["end"]==summary["end"],"day coverage")
    for label,name in [(summary["reference"],"base"),(summary["alternative"],"variant")]:
        target=summary[name]
        prefix=label+"_"
        meter.at=summary["start"]+" "+label
        for key in ("it","center","loss","cooling"):
            value=fsum(float(r[prefix+key+"_kW"])*int(r["duration_s"])/3600 for r in rows)
            meter.compare(value,target[key+"_kWh"],"kWh",key)
        for key in ("DX_s","FC_s","out_band_s","unmet_s","switches"):
            check(fsum(float(r[prefix+key]) for r in rows)==target[key],meter.at+" "+key)
        check(isclose(target["pue"],target["center_kWh"]/target["it_kWh"],rel_tol=1e-10,abs_tol=1e-10),meter.at+" pue")
    meter.compare(summary["delta_center_kWh"],summary["variant"]["center_kWh"]-summary["base"]["center_kWh"],
                  "kWh","center difference")


def inspect_year(root,code,meter):
    base=root/"windows"/code
    design=read(root/"core"/f"design_{code}.json.gz")["site"]
    alt=dict(design,strategy="capacity")
    picked=read(base/"selected.json")
    rules=read(root/"selection.json")
    labels=rules["ordered_quarter_rules"]+(rules["extra_A_quarters"] if code=="A" else [])
    check(set(picked["rules"])==set(labels) and len(set(picked["rules"].values()))>=6 and
          set(picked["quarters"])==set(picked["rules"].values()),code+" selected windows")
    check(sha256((root/"selection.json").read_bytes()).hexdigest()==picked["sources"]["selection"],"rules")
    yearly=read(base/"summary.json")
    check(yearly["code"]==code and yearly["status"]=="PASS" and not yearly["formal"] and
          yearly["sources"]==picked["sources"],code+" status")
    seasons={day:[] for day in picked["season"]}
    for row in table(base/"strategy.csv.gz"):
        seasons[row["start"][:10]].append(row)
    check(len(seasons)==4 and set(seasons)==set(yearly["days"]),code+" seasons")
    for day,rows in seasons.items():
        check_pair(rows,yearly["days"][day],meter)
    seasonal={r["start"]:r for rows in seasons.values() for r in rows}
    leap={}
    if code=="B":
        leap={r["start"]:r for r in table(base/"feb29.csv")}
        check_pair(list(leap.values()),yearly["leap"],meter)
    hours={row["start"][:13]:row for row in table(root/"core"/f"map_{code}.csv.gz")}
    seen={t:[] for t in picked["quarters"]}
    prefix={}
    count=0
    extra_s=0
    n_leap=0
    n_seasons=0
    with gzip.open(base/"replay.jsonl.gz","rb") as h:
        for line in h:
            x=json.loads(line)
            count+=1
            t=x["start"]
            d=x["duration_s"]
            y=x["reply"]
            check(t==y["start"]==x["before"]["start"] and y["duration_s"]==d and y["complete"],t)
            state(x["before"])
            if y["start"]==design["spec"]["start"]:
                check(x["before"]["T_C"]==design["initial"]["T_C"] and
                      x["before"]["Q_prev_kW"]==design["initial"]["Q_prev_kW"],"annual initial")
            if "base" in prefix and prefix["base"]["start"]==t:
                check(prefix["base"]==x["before"],t+" base state")
            prefix["base"]=y["next_state"]
            check(y["window"]["server_kW"]==x["server_kW"],t+" driver")
            meter.receipt(design,y,code+" annual")
            for key in ("T_out_C","solar_W_m2"):
                check(float(hours[t[:13]][key])==x["weather"][key]==y["cooling_input"][key],t+" weather")
            if t[:10]==picked["first_switch_day"]:
                extra_s+=d
            if x["selected"]:
                floor=t[:14]+f"{int(t[14:16])//15*15:02d}"+":00+08:00"
                seen[floor].append((d,y["center_kW"]*d/3600))
            if x["seasonal"]:
                n_seasons+=1
                row=seasonal[t]
                check(float(row["server_kW"])==x["server_kW"] and int(row["duration_s"])==d,t+" forcing")
                for strategy,case in (("fixed",design),("capacity",alt)):
                    before=x[strategy+"_before"]
                    state(before)
                    if t[11:19]=="00:00:00":
                        check(before["_origin"]==before["start"]==t and
                              all(before[k]==design["initial"][k] for k in ("T_C","Q_prev_kW","mode","started")),
                              t+" independent season start")
                    else:
                        check(before==prefix[strategy],t+" strategy continuity")
                    z=x[strategy]
                    check(z["start"]==t and z["duration_s"]==d and z["it_kW"]==y["it_kW"] and
                          z["strategy"]==strategy and z["center_kW"]==float(row[strategy+"_center_kW"]),t+" strategy")
                    meter.receipt(case,z,code+" "+strategy)
                    prefix[strategy]=z["next_state"]
            if t in leap:
                n_leap+=1
                before=x["leap_before"]
                check(before==prefix.get("leap",x["before"]),t+" leap start")
                state(before)
                z=x["leap_reply"]
                check(z["start"]==t and z["duration_s"]==d and z["it_kW"]==y["it_kW"] and
                      z["center_kW"]==float(leap[t]["leap_center_kW"]),t+" leap forcing")
                for key in ("T_out_C","solar_W_m2"):
                    check(z["cooling_input"][key]==float(hours["2040-02-28"+t[10:13]][key]),t+" leap weather")
                meter.receipt(design,z,code+" leap")
                prefix["leap"]=z["next_state"]
    check(count==yearly["direct_segments"] and n_seasons==yearly["n_point_seasonal_fixed"]==
          yearly["n_point_seasonal_capacity"] and n_leap==yearly["n_point_leap"] and
          extra_s==86400,code+" trial count")
    if code=="B":
        check(prefix["leap"]==yearly["leap_final"] and
              prefix["leap"]["start"]=="2040-03-01T00:00:00+08:00","March boundary")
    for t,items in seen.items():
        check(sum(d for d,e in items)==900,t+" selected duration")
        meter.at=t
        meter.compare(fsum(e for d,e in items),picked["quarters"][t],"kWh","selected energy")
    return dict(quarters=len(seen),segments=count,leap_segments=n_leap,paired_segments=n_seasons)


def inspect_shortage(root,code,meter):
    site=read(root/"core"/f"design_{code}.json.gz")["site"]
    outcome={}
    for run in ("base","low","high"):
        directory=root/"shortage"/code/run
        summary=read(directory/"summary.json")
        check(summary["status"]=="PASS" and (summary["code"],summary["run"])==(code,run),"shortage")
        receipts=read(directory/"receipts.json.gz") if summary["replayed"] else []
        episodes=list(table(directory/"episodes.csv")) if summary["substeps"] else []
        check(len(receipts)==summary["replayed"] and len(episodes)==summary["substeps"],"shortage receipts")
        idx=0
        for item in receipts:
            q,y=item["before"],item["reply"]
            state(q)
            check(q["start"]==y["start"] and y["unmet_s"]>0,"shortage continuity")
            meter.receipt(site,y,code+" "+run+" shortfall")
            for seg in y["thermal"]["segments"]:
                if seg["short_kW"]<=0:
                    continue
                row=episodes[idx]
                idx+=1
                check(plus(y["start"],seg["start_s"])==row["start"] and
                      float(row["duration_s"])==seg["duration_s"] and
                      (seg["ramp_limited"],seg["cap_active"],seg["thermal_short"])==
                      tuple(row[k]=="True" for k in ("ramp_limited","cap_active","thermal_short")),
                      row["start"]+" limits")
                meter.at=code+" "+run+" "+row["start"]
                delta=seg["Q_req_kW"]-seg["Q_act_kW"]
                meter.compare(float(row["short_kWhth"]),delta*seg["duration_s"]/3600,"kWhth","shortfall")
                if seg["ramp_limited"] and not seg["thermal_short"] and not seg["cap_active"] and seg["start_s"]==0:
                    c=site["spec"]["control"]
                    ramp=c["ramp_kWth_s"]*(c["dt_s"]-q["phase_us"]/1e6)
                    if q["phase_us"]:
                        ramp=min(ramp,q["remaining_kW"])
                    meter.compare(q["Q_prev_kW"]+ramp,seg["Q_act_kW"],"kWth","ramp at event")
        check(idx==len(episodes) and fsum(float(r["duration_s"]) for r in episodes)==summary["unmet_s"],
              "shortfall duration")
        meter.at=code+" "+run+" annual"
        meter.compare(fsum(float(r["short_kWhth"]) for r in episodes),summary["shortfall_kWhth"],
                      "kWhth","annual shortfall")
        outcome[run]=dict(replayed=len(receipts),unmet_s=summary["unmet_s"],
                          shortfall_kWhth=summary["shortfall_kWhth"])
    return outcome


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--audit",type=Path,required=True)
    ap.add_argument("--core-only",action="store_true")
    ap.add_argument("--case",choices=("A","B"))
    ap.add_argument("--out",type=Path)
    a=ap.parse_args()
    meter=Audit()
    result={"core":inspect_core(a.audit/"core",meter)}
    if not a.core_only:
        for code in ([a.case] if a.case else ["A","B"]):
            result[code]=inspect_year(a.audit,code,meter)
            if not a.case:
                result[code]["unmet"]=inspect_shortage(a.audit,code,meter)
    result.update(status="PASS",maximum=meter.maximum,values=meter.values,
                  receipts=meter.receipts,substeps=meter.substeps,method="offline arithmetic")
    output=json.dumps(result,indent=2,allow_nan=False,ensure_ascii=False)
    if a.out:
        with a.out.open("x",encoding="utf-8",newline="\n") as h:
            h.write(output+"\n")
    print(output)


if __name__=="__main__":
    main()

