"""A10 detached audit: standard-library arithmetic over saved calls, no solver imports."""
import argparse
from datetime import datetime, timedelta
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path

N = Path(__file__).resolve().parents[1]


def read(path):
    if path.suffix == ".gz":
        with gzip.open(path,"rt",encoding="utf8") as stream:
            return json.load(stream)
    return json.loads(path.read_text("utf-8-sig"))


def stamp(t,s):
    return (datetime.fromisoformat(t)+timedelta(seconds=s)).isoformat()


class Audit:
    def __init__(self):
        self.count = self.steps = 0
        self.error = {}
        self.where = "facility"

    def check(self, condition, tag):
        self.count += 1
        if not condition:
            raise ValueError(self.where+" "+tag)

    def compare(self, a, b, tag):
        self.check(math.isfinite(a) and math.isfinite(b) and
                   math.isclose(a,b,abs_tol=1e-6,rel_tol=1e-9),f"{tag}: {a} vs {b}" if a!=b else tag)
        self.error[tag] = max(self.error.get(tag,0),abs(a-b))

    def state(self, s):
        raw = {k:v for k,v in s.items() if k not in ("checksum","_origin")}
        token = sha256(json.dumps(raw,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
        self.check(token==s["checksum"] and raw["version"]=="cooling21/2.1.2","state digest")

    def heat(self, spec, x, y):
        chk, compare = self.check,self.compare
        r, m = spec["room"],spec["mass"]
        chk(x["site_id"]==spec["site_id"] and x["boundary"]=="site_IT_AC_input","thermal registration")
        chk(x["start"]==y["start"] and x["duration_s"]==y["duration_s"] and x["it_kW"]==y["it_kW"],"driver")
        chk(y["P_cool_kW"]==y["cooling_kW"] and y["E_cool_kWh"]==y["cooling_kWh"],"alias")
        chk(m["mode"]=="C1","thermal storage model")
        air = r["air_volume_m3"]*r["rho_kg_m3"]*r["cp_kJ_kgK"]
        g = (r["wall_exposed_m2"]*r["wall_U_W_m2K"]+r["roof_exposed_m2"]*r["roof_U_W_m2K"])/1000
        g += air*r["ach_per_h"]/3600
        light = r["length_m"]*r["width_m"]*r["light_W_m2"]/1000
        elapsed, temp, energy = 0,y["T0_C"],[]
        for a in y["segments"]:
            self.steps += 1
            seconds = a["duration_s"]
            chk(seconds>0 and a["start_s"]==elapsed and a["T0_C"]==temp,"solver continuity")
            compare(a["Q_it_kW"],x["it_kW"],"Q_IT")
            compare(a["Q_light_kW"],light,"light")
            compare(a["Q_other_kW"],r["other_sensible_kW"],"other")
            # A partial report step carries the original decision until the native phase expires.
            net = (x["it_kW"]+g*(x["T_out_C"]-a["T_decision_C"])+light+r["other_sensible_kW"]
                   +x["solar_W_m2"]*r["solar_area_m2"]*r["solar_effective_fraction"]/1000)
            compare(a["Q_load_kW"],net,"sensible heat")
            compare((a["T1_C"]-temp)*air*m["k_C"],(net-a["Q_act_kW"])*seconds,"heat residual kJ")
            if a["mode"]=="DX":
                d = spec["dx"]
                evap = a["T_decision_C"]-d["evap_gap_K"]
                nominal = d["t_in_rated_C"]-d["evap_gap_K"]
                outside = max(x["T_out_C"],d["cop_min_outdoor_C"])
                compare(a["T_out_eff_C"],outside,"COP temperature")
                eff = d["q_rated_per_unit_kW"]/d["p_rated_per_unit_kW"]*(
                    d["t_out_rated_C"]+d["cond_gap_K"]-nominal)/(273.15+nominal)
                cop = eff*(273.15+evap)/(outside+d["cond_gap_K"]-evap)
                compare(a["P_cool_kW"],a["Q_act_kW"]/cop,"DX power")
            elif a["mode"]=="FC":
                fc = spec["fc"]
                cop = fc["epsilon_net"]*fc["rho_kg_m3"]*fc["cp_J_kgK"]*(
                      a["T_decision_C"]-x["T_out_C"])*fc["eta_eq"]/fc["dp_eq_Pa"]
                compare(a["P_cool_kW"],a["Q_act_kW"]/cop,"FC power")
            else:
                chk(a["mode"] is None and a["P_cool_kW"]==a["Q_act_kW"]==0,"idle cooling")
            elapsed += seconds
            energy.append(a["P_cool_kW"]*seconds)
            temp = a["T1_C"]
        chk(elapsed==y["valid_s"] and temp==y["T1_C"],"thermal duration")
        compare(math.fsum(energy)/3600,y["known_cool_kWh"],"integral")
        if y["complete"]:
            chk(elapsed==x["duration_s"] and y["next_state"]["start"]==stamp(x["start"],elapsed),"phase")
            self.state(y["next_state"])
            compare(y["P_cool_kW"]*elapsed/3600,y["known_cool_kWh"],"averaging")
            compare(y["E_cool_kWh"],y["known_cool_kWh"],"total energy")
        else:
            chk(y["P_cool_kW"] is None and y["E_cool_kWh"] is None and y["next_state"] is None,
                "invalid continuation")

    def archive(self,out,pins,run,expected):
        data = {}
        for strategy, cases in expected.items():
            data[strategy] = {}
            for name,target in cases.items():
                self.where = key = name+"_"+strategy
                src = read(out/(name+".json"))
                reply = read(out/(key+".json.gz"))
                rows = reply["windows"]
                state = reply["initial"]
                self.state(state)
                self.check(src["label"]==pins["label"]=="JP_1_1" and
                           run["archive"][key]["uid"]==pins["uid"][key]==state["uid"],"pinned receipt")
                self.check(run["archive"][key]["calls"]==len(rows)==target["n"],"counts")
                cold, it = 0,[]
                for row,y in zip(src["records"],rows,strict=True):
                    x = row["inputs"]
                    self.where = key+" "+x["start"]
                    self.check(x["start"]==state["start"] and y["T0_C"]==state["T_C"] and
                               y["complete"] and y["diagnostics"]["strategy"]==strategy,"state transfer")
                    self.compare(x["it_kW"],row["server_kW"]+row["shared_kW"],"IT boundary")
                    self.heat(src["spec"],x,y)
                    state = y["next_state"]
                    self.check(state["uid"]==pins["uid"][key],"solver identity")
                    it.append(x["it_kW"]*x["duration_s"]/3600)
                    if x["T_out_C"]==14.99:
                        self.check(y["DX_s" if strategy=="fixed" else "FC_s"]==x["duration_s"],"14.99C")
                        cold += x["duration_s"]
                self.check(cold==(3600 if name=="weather_gap" else 0),"weather hours")
                result = data[strategy][name] = dict(n=len(rows),it_kWh=math.fsum(it),
                    total_kWh=math.fsum(y["E_cool_kWh"] for y in rows),
                    **{k:sum(y[k] for y in rows) for k in ("valid_s","DX_s","FC_s","switches")})
                for k,v in target.items():
                    if k.endswith("kWh"):
                        self.compare(result[k],v,"archive_"+k)
                    else:
                        self.check(result[k]==v,"counts "+k)
        return data

    def midnight(self,out,expected):
        self.where = "midnight"
        demo = out/"example"
        old = read(demo/"port.json")
        self.check(old.keys()==expected.keys() and old["uid"]==expected["uid"] and old["formal"] is False,
                   "example identity")
        for a,b in zip(old["windows"],expected["windows"],strict=True):
            self.check(a.keys()==b.keys(),"example keys")
            for k, v in b.items():
                if k.endswith(("kWh","kW")) and v is not None:
                    self.compare(a[k],v,"example "+k)
                else:
                    self.check(a[k]==v,"example "+k)
        self.compare(old["known_cool_kWh"],expected["known_cool_kWh"],"example prefix")
        d = read(out/"repair.json.gz")
        original, new = d["original"],d["continuous"]
        src = read(demo/"drivers.json")
        spec = read(demo/"spec.json")
        self.check(old["E_cool_kWh"] is None and [y["reason"] for y in original]==
                   [None,None,None,"missing_input","no_restart_state"],"gap")
        self.check(original[:3]==new[:3] and new[3:]==d["resumed"],"restart from saved state")
        for rows,drivers in ((original,src),(new,d["fixed_drivers"])):
            for y,(x,_) in zip(rows,drivers,strict=True):
                self.heat(spec,x,y)
        self.check(src[3][0]["T_out_C"] is None,"genuine missing input")
        src[3][0]["T_out_C"] = -5
        self.check(src==d["fixed_drivers"],"repair changed other fields")
        self.check(sum(y["valid_s"] for y in original)==900 and sum(y["valid_s"] for y in new)==907,
                   "window accounting")
        self.compare(math.fsum(y["known_cool_kWh"] for y in original),old["known_cool_kWh"],"replay")
        return dict(known_kWh=old["known_cool_kWh"],seconds=900,full_kWh=None,restored_s=907,
                    repaired_kWh=math.fsum(y["E_cool_kWh"] for y in new),restart_matches=True)

    def probes(self,out):
        raw = read(out/"probes.json.gz")
        data = {}
        for self.where,record in raw.items():
            s,r = record["site"],record["reply"]
            y = r["thermal"]
            self.heat(s["spec"],r["cooling_input"],y)
            shared = r["shared_kW"]
            if shared is not None:
                self.compare(shared,(1063.73+662+34.6)/1000,"equipment")
            if r["it_kW"] is not None:
                self.compare(r["it_kW"],r["window"]["server_kW"]+shared,"device AC")
            if r["aux_kW"] is not None:
                self.compare(r["aux_kW"],.172,"auxiliary")
            self.check(r["cooling_kW"]==y["P_cool_kW"] and r["valid_s"]==y["valid_s"] and
                       r["known_cooling_kWh"]==y["known_cool_kWh"],"electrical port")
            if r["complete"]:
                self.check(y["complete"] and r["center_valid_s"]==r["duration_s"],"valid center")
                net = r["it_kW"]+r["cooling_kW"]+r["aux_kW"]
                gross = r["it_kW"]/s["eta_IT"]+(r["cooling_kW"]+r["aux_kW"])/s["eta_nonIT"]
                self.compare(gross,r["center_kW"],"center")
                self.compare(gross-net,r["loss_kW"],"loss")
            else:
                self.check(r["center_kW"] is None and r["loss_kW"] is None,"partial subtotal")
            if r["center_valid_s"]:
                h = r["center_valid_s"]/3600
                volume = h*r["it_kW"]/s["eta_IT"]+(h*r["aux_kW"]+r["known_cooling_kWh"])/s["eta_nonIT"]
                self.compare(volume,r["known_center_kWh"],"prefix center")
                self.compare(volume-h*(r["it_kW"]+r["aux_kW"])-r["known_cooling_kWh"],
                             r["known_loss_kWh"],"prefix loss")
            else:
                self.check(r["known_center_kWh"] is None,"no known full branch")
            data[self.where] = {k:r[k] for k in ("reason","complete","valid_s","T1_C","in_band","out_band_s",
                             "unmet_s","capped_s","cap_missed","cooling_kW","center_kW","known_center_kWh")}
        self.where = "probe outcomes"
        q = {k:x["reply"] for k,x in raw.items()}
        self.check(len(q)==17 and q["winter"]["FC_s"]==q["winter_dx"]["DX_s"]==q["warm"]["DX_s"]==60,
                   "winter strategies")
        self.check(q["electrical"]["capped_s"]==40 and q["setpoint"]["T1_C"]<24 and
                   q["electrical"]["T1_C"]>24,"control")
        self.check(all(a["available_kW"]==1 for a in q["driver_limit"]["thermal"]["segments"]),"thermal limit")
        self.check(q["thermal_zero"]["complete"] and q["thermal_zero"]["unmet_s"]==200
                   and not q["thermal_zero"]["in_band"],"short but computed")
        for k in ("thermal_stop","thermal_partial"):
            self.check(q[k]["reason"]=="room_outside" and 0<q[k]["center_valid_s"]<900
                       and q[k]["T1_C"]==30 and q[k]["next_state"] is None,"thermal abort")
        self.check(q["thermal_partial"]["known_cooling_kWh"]>0,"known cooling was lost")
        self.check(q["missing_state"]["reason"]=="no_restart_state" and q["no_mode"]["reason"]=="no_valid_mode",
                   "gap cause")
        for k in ("missing_weather","missing_server","missing_heat_limit","missing_shared"):
            self.check(q[k]["reason"]=="missing_input" and q[k]["next_state"] is None,k)
        self.check(q["missing_aux"]["next_state"] is not None and not q["missing_aux"]["complete"],
                   "independent AC and thermal gaps")
        self.check(q["missing_server"]["it_kW"] is None and q["missing_server"]["shared_kW"]>0 and
                   q["zero_server"]["it_kW"]==q["warm"]["shared_kW"],"server unknown or zero")
        return data


def verify(batch):
    out = Path(batch)/"evidence/facility"
    run = read(out/"run.json")
    pins = read(N/"contracts/facility_sources.json")
    expected = read(N/"task12/acceptance/facility_expected.json")
    audit = Audit()
    for key,value in pins["files"].items():
        audit.check(run["files"][key]==value,"source mismatch "+key)
    audit.check(run["versions"]==dict(cooling="cooling21/2.1.2",shared="1.0.1",psd="1.0.0",auxiliary="1.0.0"),
                "versions")
    results = audit.archive(out,pins,run,expected["cooling21_C_winter_JP11_inputs"])
    midnight = audit.midnight(out,expected["cooling21_midnight_gap"])
    probes = audit.probes(out)
    errors = read(out/"rejections.json")
    audit.check(len(errors)==10,"rejections count")
    for name,v in errors.items():
        audit.check(v["expected"] in v["reason"],name)
    # Each of the 6 trajectories, the 907 s gap, its repair, 17 meter probes, 10 invalid requests.
    n = 6+2+len(probes)+len(errors)
    return dict(status="PASS",tested=n,passed=n,expected_rejections=len(errors),not_run=0,
                max_abs_diff=max(audit.error.values()),assertions=audit.count,solver_rows=audit.steps,
                errors_by_unit=audit.error,archive=results,midnight=midnight,probes=probes,
                scope="Offline verification of saved calls and independent thermal/electrical calculations")


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--read-only",action="store_true")
    opts = parser.parse_args()
    receipt = verify(opts.out)
    target = opts.out/"evidence/facility/check.json"
    if opts.read_only or target.exists():
        if receipt != read(target):
            raise ValueError("mismatched audit receipt")
    else:
        target.write_text(json.dumps(receipt,ensure_ascii=False,allow_nan=False,indent=2)+"\n",
                          encoding="utf8",newline="\n")
    print(json.dumps({k:v for k,v in receipt.items() if k not in ("errors_by_unit","probes")}))
