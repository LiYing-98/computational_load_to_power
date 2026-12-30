"""Cooling Step2 • validation and calibration. No access to the Step1 package."""
from datetime import datetime, timedelta
from hashlib import sha256
import json
import math
from pathlib import Path

VERSION = "cooling21/2.1.2"
MODES = ("DX", "FC")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def num(x, lo=-math.inf, hi=math.inf):
    require(type(x) in (float, int) and math.isfinite(x) and lo <= x <= hi, f"invalid number {x!r}")
    return x


def pos(x):
    require(num(x) > 0, "expected positive")
    return x


def micros(seconds):
    us = round(pos(seconds) * 1e6)
    require(us > 0 and abs(us/1e6-seconds) < 1e-12, "duration must be in whole microseconds")
    return us


def inside(x, limits):
    return limits[0] <= x <= limits[1]


def bounds(values, region=(-273.149999, math.inf)):
    a, b = values
    require(num(a) < num(b) and inside(a, region) and inside(b, region), "invalid or expanded domain")
    return a, b


def stamp(value, offset):
    t = datetime.fromisoformat(value)
    require(t.tzinfo is not None and t.isoformat().endswith(offset) and len(offset) == 6,
            "UTC offset conflict")
    return t


def digest(item):
    return sha256(json.dumps(item, sort_keys=True, allow_nan=False, separators=(',', ':')).encode()).hexdigest()


PHYSICS = ("epsilon_net", "rho_kg_m3", "cp_J_kgK", "Vmax_m3_s", "dp_eq_Pa", "eta_eq")


def validate_fc_keys(f):
    allowed = set(PHYSICS) | set(("enabled kind room_domain_C outside_domain_C Q_limit_kWth "
        "parameter_source profile Vmax_m3_h cp_kJ_kgK n_enabled unit_m3_s unit_m3_h").split())
    require(not set(f)-allowed, "unsupported FC fields: "+str(sorted(set(f)-allowed)))
    if "Q_limit_kWth" in f:
        number_at("fc.Q_limit_kWth",f["Q_limit_kWth"],0)
    if "n_enabled" in f:
        require(type(f["n_enabled"]) is int and f["n_enabled"]>=0,"fc.n_enabled: nonnegative integer required")


def resolve(f):
    """Explicit SI quantities or a named table plus user overrides. Never infer scale."""
    validate_fc_keys(f)
    require(f.get("parameter_source","physical") == "physical", "only physical inputs accepted")
    profile = f.get("profile")
    table = {}
    if profile is not None:
        tables = json.loads(Path(__file__).with_name("data").joinpath("profiles.json").read_text("utf8"))
        require(isinstance(profile,str) and profile in tables, "unknown FC profile")
        table = tables[profile]
    defaults = table.get("values",{})
    require(set(defaults)<=set(PHYSICS)-{"Vmax_m3_s"}, "table cannot assume installed size")
    raw = dict(f)
    source = {}
    for normal, alt, factor in (("cp_J_kgK","cp_kJ_kgK",1000),
                               ("Vmax_m3_s","Vmax_m3_h",1/3600),("unit_m3_s","unit_m3_h",1/3600)):
        if alt in raw:
            require(normal not in raw, "duplicate unit "+normal)
            raw[normal] = pos(raw[alt])*factor
            source[normal] = [alt,raw[alt],factor]
    if "unit_m3_s" in raw or "n_enabled" in raw:
        n=raw.get("n_enabled")
        require(type(n) is int and n>0 and "unit_m3_s" in raw,"need integer n_enabled and unit flow")
        installed = n*pos(raw["unit_m3_s"])
        if "Vmax_m3_s" in raw:
            require(math.isclose(installed,pos(raw["Vmax_m3_s"]),rel_tol=1e-10),"inconsistent total air flow")
        else:
            raw["Vmax_m3_s"]=installed
            source["Vmax_m3_s"]=["unit flow x count",source.get("unit_m3_s",raw["unit_m3_s"]),n]
    values, audit = {}, {}
    missing = [k for k in PHYSICS if k not in raw and k not in defaults]
    require(not missing,"missing FC quantities: "+", ".join(missing))
    for k in PHYSICS:
        value=pos(raw.get(k,defaults.get(k)))
        if k in ("epsilon_net","eta_eq"):
            require(value<=1,"efficiency outside (0,1]")
        if k=="cp_J_kgK":
            require(500<=value<=2000,"air cp outside J/(kg K) range")
        values[k]=value
        audit[k]=dict(value=value,original=source.get(k,[k,value,1]),source="manual" if k in raw else profile,
                      profile_value=defaults.get(k),overridden=k in raw and k in defaults)
    return values,dict(profile=profile,table=table,fields=audit,provided=f)


def number_at(path, v, lower=-math.inf):
    require(type(v) in (float, int) and math.isfinite(v) and v >= lower,
            f"{path}: finite number >= {lower} required, received {v!r}")
    return v


def temperature(path, v):
    require(number_at(path, v) > -273.15, path+": above absolute zero required")
    return v


def domain(path, values):
    require(isinstance(values,(list,tuple)) and len(values)==2, path+": two endpoints in degC required")
    low, high = (temperature(path, x) for x in values)
    require(low < high, path+": strictly increasing endpoints required")
    return low, high


def fields(section, spec, allowed, required=()):
    require(isinstance(spec, dict), section+": expected object")
    extra = set(spec)-set(allowed)
    require(not extra, section+": unsupported field(s) "+str(sorted(extra)))
    missing = set(required)-spec.keys()
    require(not missing, section+": missing field(s) "+str(sorted(missing)))


def setting(spec, key, value, unit, scope, fallback="compatibility.json"):
    return dict(input=spec.get(key), effective=value, unit=unit, scope=scope,
                source="explicit" if key in spec else fallback)


def compatibility():
    return json.loads((Path(__file__).parent/"data"/"compatibility.json").read_text("utf8"))


class FreeCooling:
    """Net room heat removed, total transport input, single-side reference air flow."""
    def __init__(self,f):
        self.params,self.audit=resolve(f)
        eps,rho,cp,self.flow,self.dp,self.eff=(self.params[k] for k in PHYSICS)
        self.K=pos(eps*rho*cp*self.flow/1000)
        self.a=pos(eps*rho*cp*self.eff/self.dp)
        self.limit=number_at("fc.Q_limit_kWth",f["Q_limit_kWth"],0) if "Q_limit_kWth" in f else math.inf
        self.fin=bounds(f["room_domain_C"],(20,30))
        self.fout=domain("fc.outside_domain_C",f.get("outside_domain_C"))
        self.audit.update(K_kW_K=self.K,a_per_K=self.a,hardware_kWth=f.get("Q_limit_kWth"),
                          limits="hardware,shared,available" if "Q_limit_kWth" in f else "no separate hardware rating declared")

    def capacity(self,ti,to,shared,available):
        valid=inside(num(ti),self.fin) and inside(num(to),self.fout) and ti>to
        lim=min(num(shared,0),num(available,0),self.limit)
        return valid,min(lim,self.K*(ti-to)) if valid else 0.

    def cop(self,delta):
        return pos(self.a*pos(delta))

    def electric(self,q,delta,ceiling):
        require(num(q,0)<=ceiling+1e-10,"cooling above physical capacity")
        if not q:
            return None,0.,0.
        cop=self.cop(delta)
        volume=q*self.flow/(self.K*delta)
        require(volume<=self.flow+1e-9,"airflow exceeded")
        return cop,num(q/cop,0),volume

    def device(self,ti,to,shared,avail,q):
        valid,maximum=self.capacity(ti,to,shared,avail)
        require(valid or q==0,"FC outside domain")
        cop,p,v=self.electric(q,ti-to,maximum)
        return dict(K_kW_K=self.K,a_per_K=self.a,Q_FC_max_kWth=maximum,COP=cop,P_FC_kWe=p,V_req_m3_s=v)


class Config:
    """Static per-run constants. FC coefficients are derived from physical inputs only."""
    def __init__(self, cfg, strategy=None):
        self.strategy = cfg.get("strategy", "fixed") if strategy is None else strategy
        require("dx" in cfg and "fc" in cfg and "strategies" in cfg,"dx, fc and strategies required")
        require(isinstance(cfg["fc"],dict),"fc: object required")
        require(not any(k.startswith(("cop_min","outside_domain","dx.","fc.","strategies.")) for k in cfg),"dx/fc temperature fields belong under device")
        require(self.strategy in ("fixed", "capacity") and cfg.get("formal") is False, "scenario only")
        self.site = cfg["site_id"]
        require(isinstance(self.site, str) and self.site.strip() and
                cfg["it_boundary"] == "site_IT_AC_input", "require site AC")
        self.offset = cfg["timezone"]
        self.t0 = stamp(cfg["start"], self.offset)
        self.case = cfg["case_id"]
        require(isinstance(self.case,str) and self.case.strip(),"case_id required")
        reject={"K","a","K_scenario","a_scenario","design_point_unclipped","expected_K_kW_per_K","expected_a_per_K"}
        require(not reject.intersection(cfg),"obsolete coefficient input")
        self._building(cfg["room"], cfg["mass"])
        self.defaults = compatibility()
        self.audit = {}
        self._plant(cfg["dx"], cfg["fc"], cfg["shared_capacity_kWth"])
        policies = cfg["strategies"]
        fields("strategies", policies, ("fixed","capacity"), ("fixed","capacity"))
        f = policies["fixed"]
        for policy in ("fixed","capacity"):
            params = policies[policy]
            prefix = "strategies."+policy+"."
            names = ["entry_margin_K"]
            if policy=="fixed":
                names += ["center_C","half_band_K"]
            fields(prefix, params, names+["cap_reentry_fraction"], names)
            for k in names:
                v = (temperature(prefix+k, params[k]) if k=="center_C" else number_at(prefix+k, params[k], 0))
                self.audit[prefix+k] = setting(params,k,v,"degC" if k=="center_C" else "K",policy)
            k = "cap_reentry_fraction"
            v = number_at(prefix+k, params.get(k,self.defaults[k]), 0)
            require(v<1,prefix+k+": must be in [0,1)")
            self.audit[prefix+k] = setting(params,k,v,"1",policy+" FC hardware reentry")
        controls = policies[self.strategy]
        self.cap_reentry_fraction = controls.get("cap_reentry_fraction",self.defaults["cap_reentry_fraction"])
        self.fraction_source = "explicit" if "cap_reentry_fraction" in controls else "trial_default"
        self.hardware = self.device.audit["hardware_kWth"] if self.enabled else None
        self.reentry_kW = self.cap_reentry_fraction*self.hardware if self.hardware is not None else None
        self.uid = digest([VERSION, self.strategy, cfg, self.device.audit if self.enabled else None,self.audit])
        self.pref = cfg.get("initial_preference", "DX")
        require(self.pref in MODES, "unknown initial preference")
        self.center, self.h, self.H = f["center_C"], f["half_band_K"], controls["entry_margin_K"]
        self.notices = []
        if self.enabled:
            windows = sorted([self.outdoor,self.fout])
            if self.strategy=="fixed" and self.center-self.h >= min(self.indoor[1],self.fin[1]):
                self.notices.append("fixed entry outside positive FC temperature difference; FC heat limit overrides")
            if windows[0][1] < windows[1][0]:
                self.notices.append(f"outside gap ({windows[0][1]}, {windows[1][0]}) degC")
            if self.strategy=="fixed":
                for k,point in (("entry",self.center-self.h),("exit",self.center+self.h)):
                    for name,interval in (("DX",self.outdoor),("FC",self.fout)):
                        if not inside(point,interval):
                            self.notices.append(f"fixed {k} {point} degC outside {name} {interval}; availability overrides")
        self.diagnostics = dict(version=VERSION, uid=self.uid, strategy=self.strategy, parameters=self.audit,
                                notices=self.notices, DX_domain=list(self.outdoor), FC_domain=list(self.fout) if self.enabled else None)
        c = cfg["control"]
        self.control_us = micros(c["dt_s"])
        self.ramp = num(c["ramp_kWth_s"], 0)
        self.tau = pos(c["restore_tau_s"])
        self.refine_us = micros(c["refine_dt_s"])
        self.G=self.Genv+self.Gair+sum(g for g,_ in self.adjacent.values())
        self.max_dt = min(30.,self.tau,self.C/self.G if self.G else math.inf)
        require(max(self.control_us,self.refine_us)/1e6<=self.max_dt,"internal step exceeds min(30, tau, C/G)")
        self.band = bounds(c["scenario_band_C"], self.indoor)
        self.target = num(c["normal_target_C"], *self.indoor)
        self.initial = num(c["initial_C"], *self.indoor)
        self.q0 = c["q_initial"]
        if self.q0 != "balanced":
            num(self.q0, 0, self.shared)

    def _building(self, r, m):
        l, b, h = (pos(r[x]) for x in ("length_m", "width_m", "height_m"))
        A = l*b
        V = num(r.get("air_volume_m3", A*h), 0, A*h)
        rho, cp = pos(r["rho_kg_m3"]), pos(r["cp_kJ_kgK"])
        require(0.5 <= cp <= 2, "specific heat must be in kJ/kg/K")
        wall = num(r.get("wall_exposed_m2", 2*(l+b)*h), 0, 2*(l+b)*h)
        roof = num(r.get("roof_exposed_m2", A), 0, A)
        self.Genv = (wall*num(r["wall_U_W_m2K"], 0)+roof*num(r["roof_U_W_m2K"], 0))/1000
        self.Gair = rho*cp*pos(V)*num(r["ach_per_h"], 0)/3600
        self.adjacent = {}
        for j in r.get("adjacent", []):
            require(j["id"] and j["id"] not in self.adjacent, "duplicate surface")
            self.adjacent[j["id"]] = (num(j["U_W_m2K"], 0)*num(j["area_m2"], 0)/1000,
                                       num(j["T_C"], -273.149999))
        self.solar = num(r["solar_area_m2"], 0)*num(r["solar_effective_fraction"], 0, 1)/1000
        require(not (r.get("solar_in_boundary") and self.solar), "duplicate solar")
        self.light, self.other = num(r["light_W_m2"], 0)*A/1000, num(r["other_sensible_kW"], 0)
        self.fraction = num(r["it_heat_fraction"], 0, 1)
        if "zone_shares" in r:
            require(sum(num(x, 0, 1) for x in r["zone_shares"].values()) <= 1 and
                    r["zone_shares"][r["zone_id"]] == self.fraction, "invalid heat allocation")
        air = rho*V*cp
        parts = m.get("components")
        if m["mode"] == "C2":
            require(parts and m.get("k_C") is None, "C2 needs components alone")
            require(len({i["id"] for i in parts if i["id"]}) == len(parts), "duplicate mass")
            self.C = air + sum(num(i["mass_kg"],0)*pos(i["cp_kJ_kgK"])*num(i["alpha"], 0, 1)
                               for i in parts)
        else:
            require(not parts and m["mode"] in ("C0", "C1"), "invalid thermal mass")
            if m["mode"] == "C0":
                require(m.get("k_C") is None, "C0 air only")
                self.C = air
            else:
                self.C = air*num(m["k_C"], 1)

    def _plant(self, d, f, shared):
        self.shared = num(shared, 0)
        keys = ("kind n_enabled q_rated_per_unit_kW p_rated_per_unit_kW t_in_rated_C "
                "t_out_rated_C evap_gap_K cond_gap_K room_domain_C outside_domain_C "
                "available_cooling_kW auxiliary_included part_load_factor").split()
        fields("dx", d, keys+["cop_min_outdoor_C"],keys)
        self.indoor = bounds(d["room_domain_C"], (20,30))
        self.outdoor = domain("dx.outside_domain_C",d.get("outside_domain_C"))
        name = "cop_min_outdoor_C"
        self.cop_min_outdoor_C = temperature("dx."+name, d.get(name,self.defaults[name]))
        self.audit["dx."+name] = setting(d,name,self.cop_min_outdoor_C,"degC","DX operating COP only")
        for name, spec in (("dx",d),("fc",f)):
            key = "outside_domain_C"
            if key in spec:
                pair = domain(name+"."+key,spec[key])
                self.audit[name+"."+key] = setting(spec,key,list(pair),"degC",name+" inclusive ambient")
        require(d["kind"] == "equivalent_air_cooled_DX_net_sensible_inclusive"
                and d["auxiliary_included"] is True and num(d["part_load_factor"]) == 1,
                "DX requires net sensible heat, system electricity and PLF=1")
        for k in ("evap_gap_K","cond_gap_K","q_rated_per_unit_kW","p_rated_per_unit_kW"):
            require(number_at("dx."+k,d[k])>0, "dx."+k+": positive value required")
        self.de, self.dc = d["evap_gap_K"], d["cond_gap_K"]
        n = d["n_enabled"]
        require(type(n) is int and n >= 0, "dx.n_enabled: nonnegative integer required")
        self.dx = number_at("dx.available_cooling_kW",d["available_cooling_kW"],0)
        require(self.dx <= n*d["q_rated_per_unit_kW"],"dx.available_cooling_kW exceeds enabled rating")
        # The rating is an independent reference, even outside the configured operating range.
        tr = temperature("dx.t_in_rated_C",d["t_in_rated_C"])
        ta = temperature("dx.t_out_rated_C",d["t_out_rated_C"])
        require(ta+self.dc > tr-self.de > -273.15, "dx.t_in_rated_C/t_out_rated_C: invalid rated lift")
        if self.dx > 0:
            require(self.indoor[0]-self.de > -273.15,
                    "dx.evap_gap_K: minimum evaporating temperature below absolute limit")
            require(self.effective(self.outdoor[0])+self.dc > self.indoor[1]-self.de,
                    "dx.cop_min_outdoor_C, dx.outside_domain_C or gaps: nonpositive minimum lift")
        self.eta = d["q_rated_per_unit_kW"]/d["p_rated_per_unit_kW"]/self.ideal(tr,ta)
        require(0 < self.eta <= 1, "invalid DX rating")
        require(type(f.get("enabled")) is bool, "fc.enabled: boolean required")
        validate_fc_keys(f)
        self.enabled = f["enabled"] and f.get("n_enabled",1)>0
        if f.get("n_enabled")==0:
            for key in ("Vmax_m3_s","Vmax_m3_h"):
                if key in f:
                    require(number_at("fc."+key,f[key],0)==0,"fc."+key+": inconsistent flow for zero enabled units")
        self.K = self.a = self.fc = 0
        if not self.enabled:
            return
        require(f["kind"] == "equivalent_dry_indirect_air_net_sensible", "dry indirect only")
        self.device = FreeCooling(f)
        self.fin,self.fout = self.device.fin,self.device.fout
        self.fc,self.K,self.a = self.device.limit,self.device.K,self.device.a

    def effective(self,to):
        return max(to,self.cop_min_outdoor_C)

    def ideal(self, ti, to):
        te, tc = ti-self.de, to+self.dc
        require(tc > te > -273.15, "invalid DX temperature lift")
        return (273.15+te)/(tc-te)
