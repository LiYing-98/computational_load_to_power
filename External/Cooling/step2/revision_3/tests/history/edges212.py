"""Directed boundary checks of the actual v2.1.2 step, selector and batch endpoints.
Run in a fresh interpreter. Only the C input and an old serialized state are data
dependencies. Every trajectory and its inputs are archived, including failures.
"""
from argparse import ArgumentParser
from copy import deepcopy
from datetime import timedelta
from hashlib import sha256
from math import fsum, inf, isclose, isfinite, nan, nextafter
from pathlib import Path
import gzip
import json
import sys
import traceback

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
CBASE = ROOT.parent / "revision" / "data" / "C.json"
sys.path.insert(0, str(SRC))
import cooling21 as m
import bridge21
import settings21


def dump(x):
    return json.dumps(x, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def read(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))


def save(p, value):
    p.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)+"\n", encoding="utf8")


def sha(p):
    return sha256(p.read_bytes()).hexdigest()


def config(u=400, *, time=None, shared=800, dx=800, enabled=True, fraction=None):
    cfg = read(CBASE)
    if u is None:
        del cfg["fc"]["Q_limit_kWth"]
    else:
        cfg["fc"]["Q_limit_kWth"] = u
    cfg["shared_capacity_kWth"] = shared
    cfg["dx"]["available_cooling_kW"] = dx
    if dx == 0:
        cfg["dx"]["n_enabled"] = 0
    if time:
        cfg["start"] = time
    cfg["fc"]["enabled"] = enabled
    if fraction is not None:
        cfg["strategies"][policy]["cap_reentry_fraction"] = fraction
    c = m.Config(cfg, policy)
    setups[c.uid] = cfg
    return c


def verify(key, got, expected, *, exact=True):
    error = None
    if not exact:
        error = abs(got-expected)
        ok = isclose(got, expected, abs_tol=1e-6, rel_tol=1e-9)
    else:
        ok = got == expected
        if isinstance(expected, bool):
            ok = ok and type(got) is bool
    stats["checks"] += 1
    if error is not None:
        stats["max_abs"][key] = max(stats["max_abs"].get(key, 0), error)
    if not ok:
        diff = dict(key=key, actual=got, expected=expected, error=error, check=stats["checks"])
        stats.setdefault("first_difference", diff)
        raise AssertionError(repr(diff)[:600])


def rejected(label, fn, sample):
    try:
        fn()
    except (ValueError, TypeError) as err:
        trace.append(dict(kind="rejection", label=label, input=sample, exception=type(err).__name__, reason=str(err)))
        stats["rejected"] += 1
    else:
        verify("must reject "+label, False, True)


def record(c,t,length,it,to=15.5,action=None,**fields):
    x = dict(start=(c.t0+timedelta(seconds=t)).isoformat(), duration_s=length, site_id=c.site,
             boundary="site_IT_AC_input", T_out_C=to, it_kW=it, solar_W_m2=0, source="edge_fixture")
    x.update(fields)
    return x, action or {}


def apply(c, state, pair):
    x, a = pair
    y = m.step(deepcopy(state), x, a, x["duration_s"], c)
    trace.append(dict(kind="step", uid=c.uid, state=state, inputs=x, action=a, output=y))
    verify("P_alias", y["cooling_kW"], y["P_cool_kW"])
    verify("E_alias", y["cooling_kWh"], y["E_cool_kWh"])
    if y["complete"]:
        verify("state lock", y["fc_cap_lock"], y["next_state"]["fc_cap_lock"])
    return y


def call(c, state, *args, **kwargs):
    return apply(c, state, record(c,*args,**kwargs))


def check_selector(c, last, q, lock, expected, to=15.5, avail=800):
    y = m.choose(c, last, 24., to, q, avail, fc_cap_lock=lock)
    trace.append(dict(kind="choose", uid=c.uid, inputs=[last,24,to,q,avail,lock], output=y))
    verify("chosen at "+repr(q), y["selected"], expected)
    return y


def basic_lock(c):
    a = call(c,None,0,60,405.8725)
    b = call(c,a["next_state"],60,60,406.2725)
    verify("initial FC",a["mode_end"],"FC")
    verify("FC to DX",b["mode_end"],"DX")
    verify("one exit",b["switches"],1)
    verify("locked",b["next_state"]["fc_cap_lock"],True)
    verify("set once",sum(i["fc_lock_set"] for i in b["segments"]),1)
    return b["next_state"]


def reload_state(s, name):
    path = OUT / (case+"_"+name+".json")
    save(path,s)
    return read(path)


def thresholds():
    c = config()
    s = basic_lock(c)
    for q,mode in [(nextafter(398.,-inf),"FC"),(398.,"FC"),(nextafter(398.,inf),"DX")]:
        got = check_selector(c,"DX",q,True,mode)
        verify("physical capacity undiminished",got["Q_FC_max_kW"],400)
    check_selector(c,"DX",400.,False,"FC")
    check_selector(c,"FC",400.,False,"FC")
    check_selector(c,"DX",398.,True,"DX",avail=399.)
    check_selector(c,"DX",399.,True,"FC",avail=399.,to=14.99)
    y = call(c,None,0,60,404)
    verify("404 start",y["mode_end"],"FC")
    verify("start unlocked", y["fc_cap_lock"],False)
    for k,b in enumerate([-1e-8,1.,1.01,nan,inf,-inf,True,False,"0.005",None]):
        raw = read(CBASE)
        raw["strategies"][policy]["cap_reentry_fraction"] = b
        rejected("invalid fraction "+str(k),lambda:m.Config(raw,policy),repr(b))
    for b in (0.,.001,.01,nextafter(1.,0.)):
        cc = config(fraction=b)
        verify("uid sensitivity",cc.uid!=c.uid,True)
        rejected("fraction mismatch",lambda:call(cc,s,120,60,404),[cc.uid,s])
    verify("default b threshold",check_selector(c,"DX",398.001,True,"DX")["Q_req_kW"],398.001)


def exclusions():
    # Independent hardware absent or inactive, insufficient DX as well, or only common availability limiting.
    for c,t,it,action in [(config(None),16.,575,{}),(config(800),16.,575,{}),
                          (config(shared=350),15.5,365,{}),(config(),15.5,405,{"available_kW":360}),
                          (config(dx=390),15.5,408,{}),(config(),15.5,407,{"available_kW":390}),
                          (config(),18.1,300,{}),(config(),15.5,300,{"control_mode":"B","cap_kW":2})]:
        s = m.initial(c,c.t0.isoformat(),24.,300.,"FC",True)
        y = call(c,s,0,5,it,t,action)
        verify("no false lock",y["fc_cap_lock"],False)
        verify("not set",sum(a["fc_lock_set"] for a in y["segments"]),0)
        if t==18.1:
            verify("thermal only",y["mode_end"],"DX" if policy=="fixed" else "FC")
    # Demand above D but below U cannot cause a hardware lock. U exactly D can.
    k = config().K
    for u,expected in [(k*8.5,True),(nextafter(k*8.5,inf),False)]:
        c = config(u)
        s = m.initial(c,c.t0.isoformat(),24.,552.,"FC",True)
        y = call(c,s,0,5,588)
        verify("U vs D", y["fc_cap_lock"], expected)
    # Simultaneous high-temperature and independent-capacity triggers must remain separately observable.
    c=config()
    s=m.initial(c,c.t0.isoformat(),24.,390.,"FC",True)
    last=call(c,s,0,5,405.,18.)["segments"][0]
    verify("temperature trigger",last["fc_temp_exit"],policy=="fixed")
    verify("concurrent capacity exit",last["fc_lock_set"],True)
    # A remembered but presently inactive FC is not evidence of a capacity-induced exit.
    c = config()
    inactive = m.initial(c,c.t0.isoformat(),24.,0.,"FC",True)
    verify("off not active",call(c,inactive,0,5,410)["fc_cap_lock"],False)
    y = call(c,m.initial(c,c.t0.isoformat(),24.,5.,"FC",True),0,5,410,action={"cap_kW":0})
    verify("not transferred", y["fc_cap_lock"],False)
    verify("electrical stop", y["E_cool_kWh"],0.)


def protection():
    c=config()
    s=basic_lock(c)
    normal = call(c,s,120,5,405.0725)
    verify("DX holds if locked",normal["mode_end"],"DX")
    for it,limited in ((405.67685,False),(430,True)):
        y = call(c,s,120,5,it,14.99)
        a=y["segments"][0]
        verify("sole source",y["mode_end"],"FC")
        verify("release",y["fc_cap_lock"],False)
        verify("actual transfer",y["switches"],1)
        verify("limited time",y["fc_limited_s"],5 if limited else 0)
        verify("entry",y["fc_limited_entries"],int(limited))
        verify("limited transfer",y["fc_limited_takeovers"],int(limited))
        verify("clear once",sum(i["fc_lock_cleared"] for i in y["segments"]),1)
        if limited:
            verify("max at transfer",a["Q_act_kW"],400.)
            z = call(c,y["next_state"],125,5,it,15.)
            verify("recover DX",z["mode_end"],"DX")
            verify("relocked",z["fc_cap_lock"],True)
        else:
            verify("399 request",a["Q_req_kW"],399,exact=False)
    for dx in (0,370):
        cc=config(dx=dx)
        q=check_selector(cc,"DX",399,True,"FC")
        verify("DX undercapacity", q["Q_DX_max_kW"],dx)
        # Protection must be available even when neither entry margin nor temperature test would admit.
        check_selector(cc,"DX",399,True,"FC",to=18.)
        y=call(cc,None,0,5,402.11,18.)
        verify("DX unavailable protection",y["protections"],1)
        verify("FC only",y["FC_s"],5.)
    off = call(c,s,120,5,406,available_kW=0)
    verify("stop",off["E_cool_kWh"],0.)
    verify("no off switch",off["switches"],0)
    verify("carry lock",off["fc_cap_lock"],True)
    stay = call(c,off["next_state"],125,5,394.)
    verify("hold on restart",stay["mode_end"],"DX")
    verify("still locked",stay["fc_cap_lock"],True)
    released = call(c,off["next_state"],125,5,380.)
    verify("release on restart",released["mode_end"],"FC")
    verify("released",released["fc_cap_lock"],False)
    # Zero cap makes FC a commanded, but not active, restart.
    zero=call(c,off["next_state"],125,5,380.,action={"cap_kW":0})
    verify("zero FC output",zero["E_cool_kWh"],0.)
    verify("no false release",zero["fc_cap_lock"],True)

def holdout():
    # Independently construct a drive with a non-equilibrium warm start, unchanged target, and another unit size.
    # At this load both sources can follow the target without ramp saturation whenever selected.
    c=config(317.,time="2026-03-13T04:02:00+08:00")
    ti, to, C, G, tau = 24.3,15.1,30150.,1.185,180.
    s=m.initial(c,c.t0.isoformat(),ti,316.,"DX",True)
    reqs=[316.95,317.05,316.95,315.30,316.96,317.25,316.7,315.]
    modes=["FC","DX","DX","FC","FC","DX","DX","FC"]
    locks=[False,True,True,False,False,True,True,False]
    drives=[]
    for i,q in enumerate(reqs):
        load=q-C*(ti-24)/tau
        it=load-G*(to-ti)-4
        ti += (load-q)*5/C
        drives.append((it,ti))
    for i,(it,temp) in enumerate(drives):
        y=call(c,s,i*5,5,it,to)
        row=y["segments"][0]
        verify("independent request",row["Q_req_kW"],reqs[i],exact=False)
        verify("independent mode",row["mode"],modes[i])
        verify("independent lock",y["fc_cap_lock"],locks[i])
        verify("independent temperature",y["T1_C"],temp,exact=False)
        verify("independent output",row["Q_act_kW"],reqs[i],exact=False)
        s=y["next_state"]
    stats.update(hardware_kWth=317.,initial_T_C=24.3,requests=reqs,expected_modes=modes)


def exclusions_cold():
    c=config(800.)
    for model,to,fields,action,reason in [
        (config(enabled=False),14.99,{},{},"no_valid_mode"),
        (c,-10.0001,{},{},"no_valid_mode"),(c,46,{},{},"no_valid_mode"),
        (c,None,{},{},"missing_input"),(c,14.99,dict(available_kW=None),{},"missing_input"),
        (c,14.99,{},dict(available_kW=None),"missing_input"),
        (c,14.99,dict(available_kW=0),{},None),(c,14.99,{},dict(available_kW=0),None)]:
        y=call(model,None,0,5,1050,to,action,**fields)
        verify("recognized gap",y["reason"],reason)
        verify("no spurious cold",y["fc_limited_s"],0)
        if reason:
            for field in ("next_state","E_cool_kWh","P_cool_kW"):
                verify(field,y[field],None)
            verify("no false prefix",y["valid_s"],0)
        else:
            verify("off",y["segments"][0]["reason"],"equipment_off")
            verify("off power",y["P_cool_kW"],0)
            verify("off still heats",y["T1_C"]>24,True)
    y=call(c,None,0,5,1050,24.)
    verify("no positive delta",y["mode_end"],"DX")
    verify("no limited at zero delta",y["fc_limited_s"],0)
    y=call(c,None,0,5,5,-10.)
    verify("no request",y["segments"][0]["reason"],"no_request")
    verify("no request power",y["P_cool_kW"],0.)
    s=m.initial(c,c.t0.isoformat(),24.,385.,"FC",True)
    y=call(c,s,0,5,5,-10.)
    a=y["segments"][0]
    verify("ramped residual",a["Q_act_kW"],235.)
    verify("no residual request",a["Q_req_kW"],0.)
    verify("residual power",y["P_cool_kW"]>0,True)
    verify("no spurious limited", y["fc_limited_s"],0.)


def contrasts():
    c=config(800.)
    stats["contrasts"]=[]
    for amb,first,second in [(14.99,614,614),(14.99,150,600),(15.,150,614),(-10.,150,614),(-10.1,150,614)]:
        a = call(c,None,0,900,first,amb)
        if amb < -10:
            verify("cold domain",a["reason"],"no_valid_mode")
            stats["contrasts"].append(dict(to=amb,first=first,second=second,stop=a["reason"],valid_s=a["valid_s"]))
            continue
        y = call(c,a["next_state"],900,900,second,amb)
        verify("full window",y["complete"],True)
        verify("no limited",y["fc_limited_s"],0.)
        if first == second:
            verify("steady temperature",y["T1_C"],24.,exact=False)
            verify("steady FC",y["FC_s"],900.)
        if amb==15:
            verify("legal DX handles shortage",y["DX_s"]>0,True)
        stats["contrasts"].append({**dict(to=amb,first=first,second=second),
            **{k:y[k] for k in ("E_cool_kWh","T1_C","FC_s","DX_s","shortfall_kWh","fc_limited_s","valid_s")}})


def integrity():
    c=config()
    s=basic_lock(c)
    for k,v in (("fc_cap_lock",False),("phase_us",1),("Q_prev_kW",24),("remaining_kW",1),("mode","FC")):
        bad={**s,k:v}
        rejected("checksum "+k,lambda:call(c,bad,120,60,405),bad)
    for k,v in (("version","cooling21/2.1.0"),("fc_cap_lock",1),("fc_cap_lock","false"),
                ("phase_us",1),("remaining_kW",200)):
        bad={**s,k:v}
        del bad["checksum"]
        bad=m.seal(bad)
        rejected("invalid payload "+k,lambda:call(c,bad,120,60,405),bad)
    rejected("clock",lambda:call(c,s,125,60,405),s)
    # Real frozen checkpoint, not a fabricated version tag.
    old=read(ROOT.parent/"revision/runs/03/C"/policy/"end_state.json")
    rejected("actual v2.1.0 state",lambda:call(config(800),old,31536000,5,405),old)
    verify("old version",old["version"],"cooling21/2.1.0")
    prior=read(ROOT.parent/"revision_2/runs/02/year/C"/policy/"end_state.json")
    rejected("actual v2.1.1 state",lambda:call(config(800),prior,31536000,5,405),prior)
    verify("prior version",prior["version"],"cooling21/2.1.1")


def verify_parts(full,parts):
    for k in ("valid_s","known_cool_kWh","shortfall_kWh","heat_deficit_kWh","fc_limited_s",
              "unmet_s","out_band_s","DX_s","FC_s","Q_FC_kWh","Q_DX_kWh","E_DX_kWh","E_FC_kWh"):
        verify(k,fsum(y[k] for y in parts),full[k],exact=False)
    for k in ("switches","protections","fc_limited_entries","fc_limited_takeovers","fc_lock_sets","fc_lock_clears"):
        verify(k,sum(y[k] for y in parts),full[k])
    for k in ("event","fc_lock_set","fc_lock_cleared"):
        def sequence(ys):
            return [q[k] for y in ys for q in y["segments"] if q[k]]
        verify(k+" sequence",sequence(parts),sequence([full]))
    verify("full carried state",parts[-1]["next_state"],full["next_state"])
    verify("last mode",parts[-1]["mode_end"],full["mode_end"])
    verify("T1_C",parts[-1]["T1_C"],full["T1_C"],exact=False)


def paths(c, initial, records):
    """Run the same continuous inputs via the direct and two streaming interfaces."""
    state=initial
    direct=[]
    weather,it,actions=[],[],[]
    site=dict(site_id=c.site,thermal_id=c.case,timezone=c.offset,formal=False,conditioned_zones=1)
    for x,a in records:
        y=apply(c,state,(x,a))
        direct.append(y)
        state=y["next_state"]
        w={k:v for k,v in x.items() if k not in ("it_kW","boundary")}
        p={k:v for k,v in x.items() if k in ("start","duration_s","it_kW","boundary","site_id")}
        weather.append(w)
        it.append(dict(p,evidence="edge_fixture",it_kWh=p["duration_s"]*p["it_kW"]/3600))
        actions.append(dict(a,start=x["start"],duration_s=x["duration_s"]))
    end=(settings21.stamp(x["start"],c.offset)+timedelta(seconds=x["duration_s"])).isoformat()
    sequence=list(m.simulate(records,c,deepcopy(initial)))
    file_rows=list(bridge21.batch(site,weather,it,c,end,actions=actions,state=deepcopy(initial)))
    trace.append(dict(kind="interfaces",site=site,weather=weather,it=it,actions=actions,until=end,
                      initial=initial,batch=file_rows,simulate=sequence))
    verify("simulate complete response",sequence,direct)
    verify("batch row count",len(file_rows),len(records))
    for (row,continuation),y in zip(file_rows,direct,strict=True):
        verify("batch full state",continuation,y["next_state"])
        for key,value in y.items():
            if key not in ("next_state","failure","segments"):
                verify("batch "+key,row[key],value)
    return direct


def restart_lock():
    c=config(time="2026-01-31T23:57:30+08:00")
    records=[record(c,i*60,60,405.8725 if i%2==0 else 406.2725) for i in range(60)]
    records += [record(c,3600,60,404),record(c,3660,60,406.2725),record(c,3720,60,404)]
    seq=paths(c,None,records)
    verify("day-spanning modes",[y["mode_end"] for y in seq],["FC"]+["DX"]*59+["FC","DX","FC"])
    verify("switch count",sum(y["switches"] for y in seq),4)
    saved=reload_state(seq[1]["next_state"],"minute2")
    c=m.Config(deepcopy(setups[c.uid]),policy)
    left=call(c,saved,120,30,405.8725)
    saved=reload_state(left["next_state"],"feb1")
    verify("calendar boundary",saved["start"],"2026-02-01T00:00:00+08:00")
    verify("calendar lock",saved["fc_cap_lock"],True)
    right=call(c,saved,150,30,405.8725)
    verify_parts(seq[2],[left,right])
    saved=right["next_state"]
    for i in range(3,len(records)):
        y=apply(c,saved,records[i])
        verify("resumed minute "+str(i+1),y,seq[i])
        saved=y["next_state"]
    stats.update(minutes=len(records),resume_minutes=[61,63],lock_exit_minutes=[2,62])


def restart_limited():
    c=config(800,time="2026-01-31T23:44:53+08:00")
    warm=call(c,None,0,900,150,14.99)["next_state"]
    full=call(c,warm,900,900,614,14.99)
    # Integer direct inputs and CSV-style floating equivalents must give an identical signed checkpoint.
    parts=[record(c,900,7,614,14.99),record(c,907,893,614,14.99)]
    rows=paths(c,warm,parts)
    verify_parts(full,rows)
    saved=reload_state(rows[0]["next_state"],"limited_midstep")
    numeric_copy=record(c,900,7,614.,14.99)
    numeric_copy[0]["solar_W_m2"]=0.
    numeric=apply(c,warm,numeric_copy)
    verify("mixed number checkpoint",numeric["next_state"],saved)
    stats["mixed_number_equal_checksum"]=numeric["next_state"]["checksum"]==saved["checksum"]
    verify("phase",saved["phase_us"],2000000)
    verify("calendar boundary",saved["start"],"2026-02-01T00:00:00+08:00")
    verify("limited at cut",rows[0]["fc_limited_s"],2.)
    fresh=m.Config(deepcopy(setups[c.uid]),policy)
    right=apply(fresh,saved,parts[1])
    verify("all thermal fields and events after reload",right,rows[1])
    overlap=fsum(a["duration_s"] for a in full["segments"] if a["fc_limited"] and a["ramp_limited"])
    verify("ramp overlapping insufficient capacity",overlap>0,True)
    stats.update(overlap_s=overlap,limited_s=full["fc_limited_s"],entries=full["fc_limited_entries"],
                 unmet_s=full["unmet_s"],phase_us=saved["phase_us"],remaining_kW=saved["remaining_kW"])

def interruptions():
    c=config(800)
    warm=call(c,None,0,900,150,14.99)["next_state"]
    x=record(c,900,900,1050,14.99)
    nxt=record(c,1800,120,150,14.99)
    seq=list(m.simulate([x,nxt],c,deepcopy(warm)))
    trace.append(dict(kind="gap",records=[x,nxt],initial=warm,output=seq))
    verify("trusted stop",seq[0]["reason"],"room_outside")
    verify("finite prefix",0<seq[0]["valid_s"]<900,True)
    verify("positive known",seq[0]["known_cool_kWh"]>0,True)
    verify("next invalid",seq[1]["reason"],"no_restart_state")
    for y in seq:
        for field in ("next_state","P_cool_kW","E_cool_kWh","cooling_kWh","cooling_kW"):
            verify("unknown "+field,y[field],None)
    rejected("no invented restart",lambda:apply(c,None,nxt),nxt)
    full=apply(c,warm,x)
    left=call(c,warm,900,653,1050,14.99)
    right=call(c,left["next_state"],1553,247,1050,14.99)
    verify_parts(full,[left,right])
    verify("truncated substep valid duration",right["valid_s"]<2.,True)


def actions():
    c=config(800)
    s=call(c,None,0,900,150,14.99)["next_state"]
    inputs=[(0,7,{}),(7,1,{"control_mode":"B","cap_kW":1.}),
            (8,5,{"available_kW":210.}),(13,887,{})]
    pairs=[record(c,900+t,dt,614,14.99,a) for t,dt,a in inputs]
    seq=paths(c,s,pairs)
    verify("ramp forbids electrical reduction",seq[1]["segments"][0]["cap_missed"],True)
    verify("hard availability before ramp",seq[2]["segments"][0]["forced_jump"],True)
    verify("actual hard ceiling",seq[2]["segments"][0]["Q_act_kW"],210.)
    # One extra reporting edge inside each constant driver, without moving physical changes.
    st=s
    for (t,dt,a),full in zip(inputs,seq,strict=True):
        d=min(dt/2,2.5)
        x=call(c,st,900+t,d,614,14.99,a)
        y=call(c,x["next_state"],900+t+d,dt-d,614,14.99,a)
        verify_parts(full,[x,y])
        st=y["next_state"]
    # A binding but feasible electrical ceiling on a limited cold window.
    y=call(c,None,0,5,950,14.99,{"control_mode":"B","cap_kW":30.})
    z=y["segments"][0]
    if z["cap_missed"]:
        # A balanced start at 800 kW cannot meet this cap in 5 s. Start at the lower dispatch.
        s=m.initial(c,c.t0.isoformat(),24.,185.,"FC",True)
        y=call(c,s,0,5,950,14.99,{"control_mode":"B","cap_kW":30.})
        z=y["segments"][0]
    verify("active electric limit",z["cap_active"],True)
    verify("binding electric limit",z["P_cool_kW"],30.,exact=False)
    verify("limit below maximum",z["Q_act_kW"]<z["Q_FC_max_kW"],True)


def main():
    global OUT, policy, trace, stats, case, setups
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--out",required=True,type=Path)
    OUT=parser.parse_args().out
    OUT.mkdir(parents=True,exist_ok=False)
    sources={Path(a.__file__) for a in (m,settings21,bridge21,sys.modules["years21"])}
    if not all(p.resolve().parent==SRC for p in sources) or m.VERSION!="cooling21/2.1.2":
        raise RuntimeError("production import outside candidate")
    report=dict(version=m.VERSION,python=sys.version,source={str(p.relative_to(ROOT).as_posix()):sha(p)
                for p in sorted(sources|{Path(__file__).resolve()})},C_sha256=sha(CBASE),
                abs_tol=1e-6,rel_tol=1e-9,exact_states=True,results={},ok=True)
    setups={}
    for policy in ("fixed","capacity"):
        for fn in (thresholds,exclusions,protection,holdout,exclusions_cold,contrasts,integrity,
                   restart_lock,restart_limited,actions,interruptions):
            case=policy+"_"+fn.__name__
            stats=dict(checks=0,rejected=0,max_abs={},passed=False)
            trace=[]
            try:
                fn()
                stats["passed"]=True
            except Exception as exc:
                report["ok"]=False
                stats["exception"]=traceback.format_exc().replace(str(ROOT),"<revision_3>")
                stats.setdefault("first_difference",repr(exc)[:500])
                print(case,stats["exception"][-550:],file=sys.stderr)
            stats.setdefault("first_difference",None)
            payload=dump(trace).encode()
            file=case+".json.gz"
            (OUT/file).write_bytes(gzip.compress(payload,compresslevel=5,mtime=0))
            report["results"][case]=dict(stats,trace=file,trace_sha256=sha256(payload).hexdigest())
    save(OUT/"specs.json",setups)
    report["passed"]=sum(int(s["passed"]) for s in report["results"].values())
    report["checks"]=sum(s["checks"] for s in report["results"].values())
    report["rejections"]=sum(s["rejected"] for s in report["results"].values())
    save(OUT/"summary.json",report)
    print(report["passed"],"/",len(report["results"]),report["checks"],"checks",report["rejections"],"rejections")
    if not report["ok"]:
        raise SystemExit(1)


if __name__=="__main__":
    main()
