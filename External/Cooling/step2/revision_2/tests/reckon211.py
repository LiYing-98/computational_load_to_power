"""Standalone arithmetic for the 36 candidate cases and 8 historical waves.
Only raw JSON and the six physical inputs are read. No solver or checker import.
"""
from pathlib import Path
import csv, json, sys, math, gzip

root=Path(sys.argv[1]).resolve()
target=root/"arithmetic"
target.mkdir()
def load(p):return json.loads(p.read_text(encoding="utf-8-sig"))
def put(p,v):
    with p.open("x",encoding="utf8") as f:json.dump(v,f,ensure_ascii=False,indent=2,allow_nan=False)
def table(p,rows):
    with p.open("x",encoding="utf8",newline="")as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
def compare(k,v,e,where):
    global n
    n+=1
    if e is None or isinstance(e,(str,bool,int)):
        ok=(v==e and (type(e) is int or type(v)==type(e)))
    else:
        ok=v is not None and math.isclose(v,e,abs_tol=1e-6,rel_tol=1e-9)
        if v is not None:
            a=abs(v-e)
            if a>peaks.get(k,{}).get("error",-1):peaks[k]=dict(error=a,where=where)
            if a and not diffs:diffs.append(dict(key=k,at=where,actual=v,computed=e))
    if not ok and len(failures)<10:failures.append(dict(key=k,at=where,actual=v,computed=e))
def compare_row(row,reference,where):
    for k,e in reference.items():compare(k,row[k],e,where)
def reset():
    global peaks,diffs,failures,n
    peaks,diffs,failures,n={},[],[],0
def finish(case):
    audits[case]=dict(ok=not failures,comparisons=n,first_failure=failures[0] if failures else None,
                      first_nonzero=diffs[0] if diffs else None,maximum=peaks)
def residual(t0,t1,q0,q1,span,loc):
    r=C*(t1-t0)-(q0-q1)*span
    scale=max(1.,(abs(q0)+abs(q1))*span)
    if abs(r)>max(1e-6,scale*1e-9):failures.append((loc,r))
    return r
def balance(rows):
    store=C*(rows[-1]["T1_C"]-rows[0]["T0_C"])
    net=math.fsum((a["Q_load_kW"]-a["Q_act_kW"])*a["duration_s"] for a in rows)
    scale=max(1.,math.fsum((abs(a["Q_load_kW"])+abs(a["Q_act_kW"]))*a["duration_s"] for a in rows))
    err=store-net
    if abs(err)>max(1e-6,1e-9*scale):failures.append(("total_heat",err))
    return dict(storage_kJ=store,net_kJ=net,heat_error_kJ=err,heat_scale_kJ=scale,
                tolerance_kJ=max(1e-6,1e-9*scale))

base=Path(__file__).resolve().parents[2]/"revision"
cfg=load(base/"data/C.json")
r,f,d=cfg["room"],cfg["fc"],cfg["dx"]
air=r["rho_kg_m3"]*r["cp_kJ_kgK"]*r["air_volume_m3"]
C=air*cfg["mass"]["k_C"]
G=sum(r[k+"_U_W_m2K"]*r[k+"_exposed_m2"] for k in ("wall","roof"))/1000+air*r["ach_per_h"]/3600
internal=r["length_m"]*r["width_m"]*r["light_W_m2"]/1000+r["other_sensible_kW"]
beta=f["epsilon_net"]*f["rho_kg_m3"]*f["cp_J_kgK"]/1000
vmax=f["unit_m3_s"]*f["n_enabled"]
watt=f["dp_eq_Pa"]/f["eta_eq"]
ramp=cfg["control"]["ramp_kWth_s"]
tau=cfg["control"]["restore_tau_s"]
audits,waves,steps={},[],[]

def wave(version,tag):
    reset()
    policy,kind,ulim,coef=tag.split("_")
    U,b=float(ulim),float(coef)
    modes=[]
    detail=[]
    net=[]
    errors=[]
    lock=False
    mode="DX"
    electrical=[]
    observed=load(root/version/(tag+".json"))
    with gzip.open(root/"native_checked"/version/(tag+".jsonl.gz"),"rt",encoding="utf8") as z:
        entries=[json.loads(x) for x in z]
    assert len(entries)==744
    for j,line in enumerate(entries):
        i=j//12
        a=line["segment"]
        state=line["state"]
        t=15.5+(0.02*(-1 if i%2==0 else 1) if kind=="T" and i<60 else 0)
        it=(406.0725+(.2*(-1 if i%2==0 else 1) if kind=="IT" else 0)) if i<60 else (404. if i==60 else 400.)
        # The C fixture starts balanced. Both modes can exactly follow every small load step.
        q=it+internal-G*(24-t)
        D=(24-t)*beta*vmax
        limit=min(D,U,cfg["shared_capacity_kWth"])
        assert 0 < q < 800 and D > q
        was=mode
        if was=="FC":
            mode="DX" if q>limit or (policy=="fixed" and t>=18) else "FC"
        else:
            margin=b*U if lock else 0.
            allowed=t<=16 or policy=="capacity"
            mode="FC" if q+margin<=limit and q/(beta*vmax)<=24-t-2 and allowed else "DX"
        switched=int(j>0 and was!=mode)
        setlock=bool(was=="FC" and mode=="DX" and U<=D and U<q<=800)
        clear=bool(lock and mode=="FC")
        lock=(lock or setlock) and not clear
        if mode=="FC":
            flow=q/(beta*(24-t))
            assert flow<=vmax
            power=flow*watt/1000
        else:
            flow=0.
            # Same indoor and nominal evaporator temperatures, so COP ratio is inverse lift ratio.
            lift=t+d["cond_gap_K"]-(24-d["evap_gap_K"])
            rated=d["t_out_rated_C"]+d["cond_gap_K"]-(24-d["evap_gap_K"])
            power=q*d["p_rated_per_unit_kW"]/d["q_rated_per_unit_kW"]*lift/rated
        if j:
            assert abs(net[-1]-q)<=ramp*5
        net.append(q)
        compare_row(a,dict(mode=mode,switched=switched,protection=0,Q_load_kW=q,Q_req_kW=q,
           Q_FC_max_kW=limit,V_req_m3_s=flow,P_cool_kW=power,Q_act_kW=q,T0_C=24.,T1_C=24.,short_kW=0.,deficit_kW=0.),j)
        if version=="new":
            compare_row(a,dict(fc_cap_lock=lock,fc_lock_set=setlock,fc_lock_cleared=clear,fc_limited=False),j)
            compare("state_lock",state["fc_cap_lock"],lock,j)
        errors.append(residual(a["T0_C"],a["T1_C"],a["Q_load_kW"],a["Q_act_kW"],5,j))
        electrical.append(power*5/3600)
        detail.append(a)
        if j%12==11:
            modes.append(mode)
            compare_row(observed[i],dict(mode=mode,elec=math.fsum(electrical[-12:]),protections=0,
                                         switches=sum(k["switched"]for k in detail[-12:]),short=0.),i+1)
            if observed[i]["state_after_minute"] is not None:
                compare("minute_state",state==observed[i]["state_after_minute"],True,i+1)
    rows=observed
    waves.append(dict(version=version,case=tag,strategy=policy,driver=kind,U_kWth=U,b=b,margin_kWth=b*U,
       switches60=sum(k["switches"] for k in rows[:60]),recovery_switches=sum(k["switches"] for k in rows[60:]),
       first_FC_after60=next((i+1 for i in (60,61) if modes[i]=="FC"),None),
       mode61=modes[60],mode62=modes[61],E60_kWh=math.fsum(k["elec"]for k in rows[:60]),
       E61_62_kWh=math.fsum(k["elec"]for k in rows[60:]),E62_kWh=math.fsum(k["elec"]for k in rows),
       shortfall_kWh=math.fsum(k["short"]for k in rows),protections=sum(k["protections"]for k in rows),
       max_step_heat_kJ=max(map(abs,errors)),**balance(detail)))
    finish(version+"_"+tag)
def cold(tag):
    reset()
    policy,_,level,period=tag.split("_")
    it=float(level)
    dt=float(period[:-1])
    data=load(root/"new"/(tag+".json"))
    y=data["second"]
    old=load(root/"old"/(tag+".json"))["second"]
    rows=y["segments"]
    t,ambient=24.,14.99
    previous=150+internal-G*(t-ambient)
    compare("initial",data["first"]["next_state"]["Q_prev_kW"],previous,"initial")
    errors=[]
    episode=False
    first=None
    cap_seconds=ramp_seconds=overlap=unmet=total=0.
    power,request_deficit,physical_deficit,heat=[],[],[],[]
    stopped=False
    for i,row in enumerate(rows):
        q=it+internal-G*(t-ambient)
        req=max(0.,q+(t-24)*C/tau)
        per=beta*(t-ambient)
        maximum=min(vmax*per,f["Q_limit_kWth"],cfg["shared_capacity_kWth"])
        raw=min(req,maximum)
        actual=min(maximum,previous+ramp*dt,max(raw,previous-ramp*dt,0.))
        limited=maximum<req
        v=actual/per
        p=v*watt/1000
        slope=(q-actual)/C
        stopped=t+dt*slope>30
        span=(30-t)/slope if stopped else dt
        end=t+slope*span
        hit=0. if t>26 else (26-t)/slope if end>26 else None
        if first is None and hit is not None:first=total+hit
        ramping=actual!=raw
        if limited:cap_seconds+=span
        if ramping:ramp_seconds+=span
        if limited and ramping:overlap+=span
        if actual<req:unmet+=span
        expected=dict(mode="FC",start_s=total,duration_s=span,T0_C=t,T1_C=end,Q_load_kW=q,Q_req_kW=req,
            Q_FC_max_kW=maximum,Q_act_kW=actual,V_req_m3_s=v,P_cool_kW=p,fc_limited=limited,
            fc_limited_entry=limited and not episode,first_out_s=hit,ramp_limited=ramping,
            short_kW=max(0.,req-actual),deficit_kW=max(0.,q-actual),protection=0,switched=0)
        compare_row(row,expected,i)
        if stopped:compare("last_step",len(rows),i+1,i)
        errors.append(residual(row["T0_C"],row["T1_C"],row["Q_load_kW"],row["Q_act_kW"],row["duration_s"],i))
        power.append(p*span)
        heat.append(actual*span)
        request_deficit.append(max(0.,req-actual)*span)
        physical_deficit.append(max(0.,q-actual)*span)
        total+=span
        t,previous=end,actual
        episode=limited
    compare_row(y,dict(complete=not stopped,known_cool_kWh=math.fsum(power)/3600,
        E_cool_kWh=None if stopped else math.fsum(power)/3600,valid_s=total,T1_C=t,
        first_out_s=first,stop_s=total if stopped else None,fc_limited_s=cap_seconds,
        shortfall_kWh=math.fsum(request_deficit)/3600,heat_deficit_kWh=math.fsum(physical_deficit)/3600,
        out_band_s=0. if first is None else total-first,ramp_limited_s=ramp_seconds,unmet_s=unmet,
        fc_limited_entries=int(cap_seconds>0),fc_limited_takeovers=0), "window")
    compare("net removal",y["Q_FC_kWh"],math.fsum(heat)/3600,"window")
    compare("full or cutoff",stopped or total==900,True,"window")
    steps.append(dict(case=tag,strategy=policy,it_kW=it,dt_s=dt,old_valid_s=old["valid_s"],
        old_reason=old["reason"],steps=len(rows),**{k:y[k]for k in
        ("valid_s","complete","T1_C","T_max_C","first_out_s","out_band_s","fc_limited_s",
         "fc_limited_entries","ramp_limited_s","unmet_s","shortfall_kWh","heat_deficit_kWh",
         "signed_heat_kWh","known_cool_kWh","E_cool_kWh","Q_FC_kWh","reason")},
        overlap_s=overlap,max_step_heat_kJ=max(map(abs,errors)),abs_sum_kJ=math.fsum(map(abs,errors)),
        signed_sum_kJ=math.fsum(errors),**balance(rows)))
    finish("new_"+tag)

for ver in ("old","new"):
    for tag in load(root/ver/"checks.json")["results"]:
        if "_150_" in tag:
            if ver=="new":cold(tag)
        else:wave(ver,tag)
sensitivity=[]
for coarse in steps:
    if coarse["dt_s"]==5:
        fine=next(a for a in steps if a["it_kW"]==coarse["it_kW"] and a["strategy"]==coarse["strategy"] and a["dt_s"]==2.5)
        differences={key:fine[key]-coarse[key] if coarse[key] is not None and fine[key] is not None else None
                     for key in ("valid_s","T1_C","T_max_C","first_out_s","out_band_s","fc_limited_s",
                                 "unmet_s","shortfall_kWh","heat_deficit_kWh","known_cool_kWh")}
        sensitivity.append(dict(strategy=coarse["strategy"],it_kW=coarse["it_kW"],**differences))
table(target/"reentry.csv",waves)
table(target/"transient.csv",steps)
table(target/"fine_minus_main.csv",sensitivity)
failed={k:v["first_failure"]for k,v in audits.items()if not v["ok"]}
summary=dict(ok=not failed,candidate=sum(k.startswith("new_")for k in audits),old_waves=len(waves)-20,
    new_5s_wave_steps=20*744,old_5s_wave_steps=8*744,transient_steps=sum(s["steps"]for s in steps),
    comparisons=sum(a["comparisons"]for a in audits.values()),failures=failed,
    peak_step_kJ=max(a["max_step_heat_kJ"]for a in steps+waves),
    peak_whole_kJ=max(abs(a["heat_error_kJ"])for a in steps+waves),
    peak_power_kW=max(a["maximum"]["P_cool_kW"]["error"]for a in audits.values()),
    baseline_match=load(root/"old/checks.json")["results"]==load(next((Path(__file__).resolve().parents[1]/"kit").glob("*/reference/v210_baseline.json")))["results"])
put(target/"detail.json",audits)
put(target/"summary.json",summary)
print(str(summary)[:730])
assert summary["candidate"]==36 and summary["ok"] and summary["baseline_match"]
