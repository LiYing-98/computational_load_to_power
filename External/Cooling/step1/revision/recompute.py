"""Blind numerical reconstruction of the additional synthetic cases.

Uses excess energy relative to the 24 C equilibrium and electric energy per unit of heat.
All controller states are derived from input files alone. Exports are solely assertions.
No solver, adapter, report, kit or previous-run imports.
"""
import csv
import gzip
import hashlib
from math import fsum, isfinite
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOL = 1e-6


def check(cond, message):
    if not cond:
        raise AssertionError(message)


def records(path):
    f = gzip.open if path.suffix==".gz" else open
    with f(path,"rt",encoding="utf-8-sig",newline="") as reader:
        stream = csv.DictReader(reader,strict=True)
        check(len(stream.fieldnames)==len(set(stream.fieldnames)),"duplicate heading")
        for row in stream:
            check(None not in row and None not in row.values(),"malformed record")
            yield row


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        while block:=f.read(1048576):
            h.update(block)
    return h.hexdigest()


def manifest(root):
    m = json.loads((root/"completed.json").read_text(encoding="utf8"))
    current = {p.relative_to(root).as_posix():sha(p) for p in root.rglob("*")
               if p.is_file() and p!=root/"completed.json"}
    check(m["sha256"]==current,"missing, unlisted or changed output")
    inputs = m["inputs_sha256"]
    check(all(sha(HERE/k)==v for k,v in inputs.items()),"changed raw inputs")
    return dict(output_files=len(current),input_files=len(inputs),complete_manifest_sha256=sha(root/"completed.json"),
                audit_module_sha256=sha(Path(__file__)))


class Comparison:
    def __init__(self, name):
        self.label = name
        self.n = self.total = 0
        self.maxima = {}

    def compare(self, row, **expected):
        self.n += 1
        if row is None:
            raise ValueError(f"{self.label} missing row {self.n}")
        self.total += len(expected)
        for key,want in expected.items():
            got = row[key]
            if type(want) in (int,float):
                value = float(got)
                err = abs(value-want)
                ok = isfinite(err) and err<=TOL
                if (key.endswith("_s") and not key.endswith("_kWth_s")) or key in ("substeps","pre_min"):
                    ok = ok and err==0
                if err>=self.maxima.get(key,0.):
                    self.maxima[key] = err
            else:
                ok = got==("" if want is None else str(want).lower() if type(want) is bool else want)
            if not ok:
                raise ValueError(f"{self.label} row {self.n} {key}: got {got} vs {want}")

    def export(self):
        return dict(rows=self.n,fields_compared=self.total,worst_absolute_by_field=self.maxima)


def restore(power,temps,baseline,baseline_T,release,step,parameters):
    _,_,_,_,_,_,_,_,_,Ttol,Ptol,span = parameters
    good,peak,recovered,when = 0,0.,None,None
    for k in range(release,len(power)):
        d = power[k]-baseline[k]
        if d>peak:
            peak,when = d,k*step
        good = good+1 if abs(d)<=Ptol and abs(temps[k]-baseline_T[k])<=Ttol else 0
        if recovered is None and good*step>=span:
            recovered = (k+1-good-release)*step
    return recovered,peak,when


def check_buckets(source,key,seconds,mass,it,power,temp,heat,gains,audit):
    count = 0
    for width in (900,3600,86400):
        size = int(width/seconds)
        for i in range(0,len(power),size):
            row = next(source,None)
            j = i+size
            E = fsum(power[i:j])*seconds/3600
            B = fsum(it[i:j])*seconds/3600
            Q = fsum(heat[i:j])
            load = fsum(gains[i:j])
            start = 24. if not i else temp[i-1]
            residual = mass*(temp[j-1]-start)-load+Q
            check(abs(residual)<=max(1e-6,1e-9*(load+Q)),"independent storage balance")
            audit.compare(row,**key,report_s=width,t_s=i*seconds,duration_s=width,T0_C=start,T1_C=temp[j-1],
              Q_gain_kJ=load,Q_removed_kJ=Q,it_kWh=B,E_cool_kWh=E,E_pair_kWh=E+B,
              P_cool_kW=E*3600/width,P_pair_kW=(E+B)*3600/width,heat_residual_kJ=0,pair_residual_kWh=0)
            count += 1
    check(count==121,"report widths")


def fixed(folder,source,site):
    masses,inputs,params = source
    normal,k,gain,abs0,tau,ramp,capacity,lo,hi,_,_,hold = params
    C = masses["C1"]
    checks = {k:Comparison(k) for k in ("fixed_steps","fixed_cycles","response","fixed_windows")}
    summaries = list(records(folder/"response.csv"))
    actual = {(x["mode"],float(x["dt_s"])):x for x in summaries}
    check(len(summaries)==len(actual)==8,"fixed key uniqueness")
    buckets = records(folder/"fixed/balances.csv")
    H,start,finish,pre = 5,50400,51300,46800
    left,right = start//H,finish//H
    onset = None
    independent_keys = []
    for n in (1,2,4,8):
        h = H/n
        for mode in "ABC":
            name = mode+"_"+format(h,"g").replace(".","p")
            steps = records(folder/"fixed"/(name+"_steps.csv.gz"))
            controls = records(folder/"fixed"/(name+"_cycles.csv.gz"))
            caps = {t:0. for t in (0,2,5,10)}
            power,ends,removed,load_sums = [],[],[],[]
            storage = 0.
            q = inputs[0][0]
            hot = cold = normal
            for i in range(86400//H):
                t = i*H
                nominal,lift,_ = inputs[t//900]
                initial_T = normal+storage/C
                initial_q = q
                setpoint = 22.5 if mode=="C" and pre<=t<start else normal
                cap = baseline[i]*0.9 if mode!="A" and left<=i<right else None
                inv = (lift-storage/C)/(gain*(abs0+storage/C))
                demand = nominal + storage*(1/tau-k/C)+C*(normal-setpoint)/tau
                desired = min(capacity,max(0.,demand),capacity if cap is None else cap/inv)
                cycle_heat = cycle_energy = gain_sum = peak = 0.
                if t==start and cap is not None:
                    onset = max(0,q*inv-cap)
                for j in range(n):
                    # The local ramp from the last true endpoint is a trapezoid plus a rectangle.
                    u = t+j*h
                    offset = storage/C
                    inv = (lift-offset)/(gain*(abs0+offset))
                    need = nominal-k*offset
                    q0 = q
                    travel = min(abs(desired-q0)/ramp,h)
                    if travel < h:
                        q = desired
                    else:
                        q = q0+(ramp*h if desired>q0 else -ramp*h)
                    J = h*q+(q0-q)*travel/2
                    j_electric = J*inv
                    qtop = max(q0,q)*inv
                    if cap is not None:
                        for g in caps:
                            remaining = u+h-max(u,start+g)
                            if remaining>0:
                                # Evaluate from the right, accounting for the time on the plateau.
                                s = max(0.,remaining-(h-travel))
                                qcut = q + (ramp*s if q0>q else -ramp*s if q0<q else 0)
                                caps[g] = max(caps[g],max(qcut,q)*inv-cap)
                    storage += need*h-J
                    nxt = normal+storage/C
                    hot,cold = max(hot,nxt),min(cold,nxt)
                    check(20<=nxt<=30,"fixed outside domain")
                    checks["fixed_steps"].compare(next(steps,None),t_s=u,dt_s=h,control_start_s=t,
                        T0_C=normal+offset,T1_C=nxt,it_kW=site[t//900],available_kWth=capacity,
                        Q_load_kWth=need,q_target_kWth=desired,q0_kWth=q0,q1_kWth=q,
                        Q_removed_kJ=J,cop=1/inv,cap_kW=cap,E_cool_kWh=j_electric/3600,
                        P_peak_kW=qtop,excess_kW=None if cap is None else max(0,qtop-cap),
                        heat_residual_kJ=0)
                    cycle_heat += J
                    cycle_energy += j_electric
                    gain_sum += need*h
                    peak = max(peak,qtop)
                ends.append(nxt)
                power.append(cycle_energy/H)
                removed.append(cycle_heat)
                load_sums.append(gain_sum)
                checks["fixed_cycles"].compare(next(controls,None),t_s=t,duration_s=H,substeps=n,
                    T0_C=initial_T,T1_C=nxt,set_C=setpoint,requested_kWth=demand,q_target_kWth=desired,
                    q0_kWth=initial_q,q1_kWth=q,reference_mean_kW=None if mode=="A" else baseline[i],
                    cap_kW=cap,Q_removed_kJ=cycle_heat,E_cool_kWh=cycle_energy/3600,P_mean_kW=power[-1],
                    P_peak_kW=peak,excess_kW=None if cap is None else max(0,peak-cap),forced_jump=False)
            check(next(steps,None) is None and next(controls,None) is None,"extra trace")
            check_buckets(buckets,dict(mode=mode,dt_s=h),H,C,[v for v in site for i in range(900//H)],
                          power,ends,removed,load_sums,checks["fixed_windows"])
            band = lo-TOL<=cold and hot<=hi+TOL
            if mode=="A":
                baseline,base_T,valid = power,ends,band
                continue
            wait,rebound,peak_t = restore(power,ends,baseline,base_T,right,H,params)
            avg = fsum(power[left:right])/(right-left)
            ref = fsum(baseline[left:right])/(right-left)
            delta = fsum(x-y for x,y in zip(power,baseline))*H/3600
            gate = band and valid and wait is not None
            fields = dict(mode=mode,dt_s=h,control_s=H,onset_excess_kW=onset,end_C=ends[right-1],
                          band_ok=band,recovery_s=wait,rebound5_kW=rebound,base_mean_kW=ref,mean_shed_kW=ref-avg,
                          event_reduction_kWh=(ref-avg)/4,day_delta_kWh=delta,mean_ok=gate and avg<=ref*.9+TOL,
                          actual_mean_kW=avg,allowed_mean_kW=ref*.9,base_valid=valid,gate_ok=gate,
                          raw_mean_ok=avg<=ref*.9+TOL,T_min_C=cold,T_max_C=hot,rebound_t_s=peak_t,
                          recovery_confirmed_s=wait+hold if wait is not None else None,
                          E_cool_kWh=fsum(power)*H/3600)
            for g,w in caps.items():
                fields[f"max_excess_{g}s_kW"] = w
                fields[f"ok_{g}s"] = w<=TOL and gate
                fields[f"raw_ok_{g}s"] = w<=TOL
            checks["response"].compare(actual[mode,h],**fields)
            independent_keys.append(fields)
        print("Independent fixed control",h,"s verified",flush=True)
    check(next(buckets,None) is None,"extra fixed windows")
    return dict(keys=independent_keys,**{k:v.export() for k,v in checks.items()})


def _discrete(key,source,site,dt,steps,trace_check):
    """Independent difference-form actuator. The cap applies to a full discrete step."""
    start,mode,minutes = key
    masses,inputs,params = source
    normal,k,gain,abs0,tau,ramp,capacity,lo,hi,_,_,hold = params
    C = masses["C1"]
    finish = start+900
    i0,i1 = round(start/dt),round(finish/dt)
    storage = 0.
    last = inputs[0][0]
    power,pair,temps,ref,heat,gains = [],[],[],[],[],[]
    peak_miss = 0.
    for i in range(round(86400/dt)):
        t = i*dt
        j = int(t//900)
        nominal,lift,ordinary = inputs[j]
        ref.append(ordinary)
        inside = i0<=i<i1
        if mode=="C" and start-minutes*60<=t<start:
            target = 22.5
        elif mode=="D" and inside:
            target = 25.5
        else:
            target = normal
        cap = .9*ordinary if inside and mode in ("B","C") else None
        x = storage/C
        conv = (lift-x)/(gain*(abs0+x))
        thermal = nominal-k*x
        input_q = thermal+storage/tau+(normal-target)*C/tau
        requested = min(capacity,max(0.,input_q))
        if cap is not None:
            requested = min(requested,cap/conv)
        step = max(-dt*ramp,min(dt*ramp,requested-last))
        last += step
        p = conv*last
        if cap is not None:
            peak_miss = max(peak_miss,p-cap)
        storage += dt*(thermal-last)
        T = normal+storage/C
        check(20<=T<=30,"discrete outside domain")
        temps.append(T)
        power.append(p)
        pair.append(site[j]+p)
        heat.append(last*dt)
        gains.append(thermal*dt)
        trace_check.compare(next(steps,None),mode=mode,t_s=t,dt_s=dt,slot=j,it_kW=site[j],
            T0_C=normal+x,T1_C=T,set_C=target,C_kJ_K=C,Q_load_kW=thermal,Q_req_kW=input_q,
            Q_cool_kW=last,cop=1/conv,P_cool_kW=p,P_pair_kW=site[j]+p,cap_kW=cap,
            in_band=lo<=min(T,normal+x) and max(T,normal+x)<=hi,available_kW=capacity,
            residual_kJ=0.,actual_ramp_kWth_s=step/dt,cap_commanded=cap is not None)
    # A is compared with itself. An algebraic equilibrium rounded another way can
    # introduce a machine-epsilon positive increment and a fictitious rebound time.
    if mode=="A":
        check(max(abs(p-q) for p,q in zip(power,ref))<=1e-9,"A equilibrium")
        ref = power
    wait,peak,when = restore(power,temps,ref,[normal]*len(ref),i1,dt,params)
    changes = [x-y for x,y in zip(power,ref)]
    delta = lambda values: fsum(values)*dt/3600
    count = round(900/dt)
    windows = [fsum(pair[j:j+count])/count for j in range(0,len(pair),count)]
    peak_slot = max(range(96),key=windows.__getitem__)
    fields = dict(mode=mode,event_start_C=temps[i0-1],event_end_C=temps[i1-1],
        min_shed_kW=-max(changes[i0:i1]),avg_shed_kW=-fsum(changes[i0:i1])/count,
        pre_delta_kWh=delta(changes[:i0]),event_reduction_kWh=-delta(changes[i0:i1]),
        recovery_delta_kWh=delta(changes[i1:]),day_delta_kWh=delta(changes),
        rebound_kW=peak,recovery_s=wait,E_cool_kWh=delta(power),E_pair_kWh=delta(pair),
        T_min_C=min(temps),T_max_C=max(temps),baseline_valid=True,recovered=wait is not None,
        temperature_ok=lo-TOL<=min(temps) and max(temps)<=hi+TOL,request_met=peak_miss<=TOL,
        recovery_confirmed_s=wait+hold if wait is not None else None,rebound_t_s=when)
    extra = dict(event_start_s=start,pre_min=minutes,pair_event_avg_kW=windows[start//900],
                 pair_next15_avg_kW=windows[start//900+1],pair_peak_5s_kW=max(pair),
                 pair_peak_fixed15_kW=windows[peak_slot],pair_peak_fixed15_start_s=peak_slot*900,
                 pair_peak_5s_start_s=dt*pair.index(max(pair)))
    return fields,extra,(C,[v for v in site for i in range(count)],power,temps,heat,gains)


def shifted(folder,source,site):
    traces = Comparison("shifted traces")
    situations = Comparison("shifted summaries")
    windows = Comparison("shifted windows")
    actual = list(records(folder/"scenarios.csv"))
    index = {(int(v["event_start_s"]),v["mode"],int(v["pre_min"])):v for v in actual}
    check(len(actual)==len(index)==13,"scenario keys")
    bucket = records(folder/"shifted"/"balances.csv")
    values = []
    for start,durations in [(50400,[5,10,15,30,45,60]),(47700,[60])]:
        for name,pre in [("A",0),("B",0),("D",0)]+[("C",i) for i in durations]:
            key = start,name,pre
            steps = records(folder/"shifted"/f"{start}_{name}_{pre}_steps.csv.gz")
            data,extra,sums = _discrete(key,source,site,5,steps,traces)
            check(next(steps,None) is None,"extra scenario steps")
            situations.compare(index[key],**data,**extra)
            values.append({**data,**extra})
            check_buckets(bucket,dict(mode=name,pre_min=pre,event_start_s=start),5,*sums,windows)
    check(next(bucket,None) is None,"extra scenario windows")
    print("Independent 13 shifted cases verified",flush=True)
    return dict(keys=values,steps=traces.export(),summaries=situations.export(),windows=windows.export())


def main_modes(folder,source,site):
    results = {}
    for dt,directory,name in [(5,folder,"trace.csv"),(2.5,folder/"refined","trace.csv.gz")]:
        steps = records(directory/name)
        traces = Comparison(f"discrete {dt}")
        totals = Comparison(f"daily metrics {dt}")
        actual = list(records(directory/"metrics.csv"))
        index = {row["mode"]:row for row in actual}
        check(len(actual)==len(index)==4,"main mode keys")
        for mode in "ABCD":
            fields,_,_ = _discrete((50400,mode,60 if mode=="C" else 0),source,site,dt,steps,traces)
            totals.compare(index[mode],**fields)
        check(next(steps,None) is None,"extra day rows")
        results[str(dt)]=dict(traces=traces.export(),metrics=totals.export())
    print("Independent 5 and 2.5 s complete daily traces verified",flush=True)
    return results


def additional(folder,source):
    check(source[2][0]==24 and max(abs(u[0]-v[0]) for u,v in zip(source[1],source[1][1:]))
          <=source[2][5]*2.5,"discrete reference conditions")
    power = [float(r["it_kW"]) for r in records(HERE/"data/it_day.csv")]
    return dict(daily=main_modes(folder,source,power),shifted=shifted(folder,source,power),
                fixed=fixed(folder,source,power))
