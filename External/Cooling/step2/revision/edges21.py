"""Supplementary adversarial and dimensional checks on real calls."""
from copy import deepcopy
from pathlib import Path
from datetime import timedelta
import sys, json, math, hashlib, subprocess
from years21 import Config, annual, read, save, table, readrows
from cooling21 import choose,step,heat,initial,simulate,excursion
from settings21 import FreeCooling
from interface21 import driver
from bridge21 import batch,map_initial


def main(root):
    out=root/"edges"
    out.mkdir()
    cfg=read(root/"qa_year/annual_case.json")
    c=Config(cfg)
    rejects={}
    def reject(tag,fn):
        try:
            fn()
        except ValueError as e:
            rejects[tag]=str(e)
            return
        raise AssertionError("unexpectedly accepted "+tag)

    # A clean, isolated interpreter receives only the selected physical case.
    isolated=subprocess.run([sys.executable,"-I","-B","-X","utf8","trace21.py",str(root/"qa_year")],
        capture_output=True,encoding="utf8",check=True)
    save(out/"clean_process.json",json.loads(isolated.stdout))
    for key,value in [("epsilon_net",0),("epsilon_net",1.01),("rho_kg_m3",-1),("cp_J_kgK",1.005),
                      ("eta_eq",1.1),("eta_eq",float("inf")),("Vmax_m3_s",-2),("dp_eq_Pa",0),
                      ("cp_kJ_kgK",1.005),("Vmax_m3_h",324000),("Vmax_cfm",10),("pressure_kPa",0.4),
                      ("design_point_unclipped",{}),("K",50),("a",1),("K_scenario",75),
                      ("a_scenario",1.5),("expected_K_kW_per_K",75),("expected_a_per_K",1.5)]:
        reject(f"{key}={value}",lambda:Config(dict(cfg,fc=dict(cfg["fc"],**{key:value}))))
    reject("scale conflict",lambda:Config(dict(cfg,fc=dict(cfg["fc"],unit_m3_s=20,n_enabled=4))))
    reject("before epoch",lambda:initial(c,driver(c,-5)["start"],24,300,"DX",True))
    reject("missing scale",lambda:Config(read("examples/missing.json")))
    reject("ambient cp in J",lambda:Config(dict(cfg,room=dict(cfg["room"],cp_kJ_kgK=1005))))
    stiff=dict(cfg,room=dict(cfg["room"],adjacent=[dict(id="wall",U_W_m2K=8000,area_m2=1000,T_C=26)]))
    reject("C_over_G",lambda:Config(stiff))
    reject("tau",lambda:Config(dict(cfg,control=dict(cfg["control"],restore_tau_s=3))))
    no_g=Config(dict(cfg,room=dict(cfg["room"],wall_exposed_m2=0,roof_exposed_m2=0,ach_per_h=0)))
    assert no_g.G==0 and no_g.max_dt==30
    options={}
    for name in ("manual","selected","override"):
        m=Config(read("examples/"+name+".json"))
        options[name]=m.device.audit
    assert options["selected"]["K_kW_K"]==Config(read("data/C.json")).K
    assert options["selected"]["a_per_K"]!=options["override"]["a_per_K"]
    changed=Config(dict(cfg,room=dict(cfg["room"],cp_kJ_kgK=1.01,rho_kg_m3=1.15)))
    assert changed.C!=c.C and changed.Gair!=c.Gair and changed.K==c.K
    options.update(room_before=[c.Gair,c.C],room_after=[changed.Gair,changed.C],zero_G_bound=no_g.max_dt)
    no_limit=dict(cfg["fc"])
    del no_limit["Q_limit_kWth"]
    options["unrated"]=FreeCooling(no_limit).device(24,-10,950,920,920)
    assert options["unrated"]["Q_FC_max_kWth"]==920
    save(out/"parameters.json",options)
    a=choose(c,"DX",28,16,750,800)
    equal=choose(c,"DX",24,15,c.K*7,800)
    assert a["Q_margin_kW"]==50 and a["selected"]=="FC" and a["r_K"]>=2
    assert equal["selected"]=="FC" and not equal["protection"]
    assert choose(c,"DX",24,math.nextafter(15.,math.inf),c.K*7,800)["selected"]=="DX"
    assert excursion(24,26,5,c.band)==(0.,None)
    assert excursion(26,26.1,5,c.band)==(5.,0.)
    # Shared availability only; both sources share the cap.
    memory=initial(c,c.t0.isoformat(),24,394,"FC",True)
    track=[]
    for n,lim in enumerate((800,280,800,0,800)):
        y=step(memory,driver(c,t=n*5,it_kW=400,T_out_C=16,available_kW=lim),{},5,c)
        memory=y["next_state"]
        track.append(y)
    assert track[1]["shortfall_kWh"]>0 and track[3]["P_cool_kW"]==0 and track[4]["segments"][0]["event"]=="resume"
    save(out/"thresholds.json",dict(capped=a,exact=equal,shared_availability=track))
    # Signed winter decomposition including the temperature-sensitive envelope.
    winter=[step(None,driver(c,T_out_C=to),{},5,c)["segments"][0] for to in (0,-10)]
    first,last=winter
    hold=last["Q_act_kW"]/first["COP"]
    assert abs(first["Q_load_kW"]-475.56)<1e-6 and abs(last["Q_load_kW"]-463.71)<1e-6
    save(out/"winter.json",dict(points=winter,hold_kW=hold,load_effect=hold-first["P_cool_kW"],
         efficiency_effect=last["P_cool_kW"]-hold,total=last["P_cool_kW"]-first["P_cool_kW"]))
    # Independent restart, 7 s split, residual ramp, preservation of a held controller.
    mode={"control_mode":"B","cap_kW":110}
    one=step(None,driver(c,dt=15),mode,15,c)
    left=step(None,driver(c,dt=7),mode,7,c)
    save(out/"state_7s.json",left["next_state"])
    cut=read(out/"state_7s.json")
    right=step(cut,driver(c,7,8),mode,8,Config(cfg))
    assert cut["phase_us"]==2000000 and right["next_state"]==one["next_state"]
    de=abs(left["E_cool_kWh"]+right["E_cool_kWh"]-one["E_cool_kWh"])
    assert de<1e-6
    for k,v in [("uid","bad"),("version","2.0.0"),("mode","FC"),("site_id","BAD"),("T_C",25)]:
        reject("tamper "+k,lambda:step(dict(cut,**{k:v}),driver(c,7),{},5,c))
    reject("checkpoint strategy",lambda:step(cut,driver(c,7),{},5,Config(cfg,"capacity")))
    reject("time",lambda:step(cut,driver(c,8),{},5,c))
    reject("wrong model",lambda:step(cut,driver(c,7,thermal_id="DX_DAY_V1"),{},5,c))
    for value in (None,{},dict(T_C=24)):
        reject("seed "+str(value),lambda:map_initial(c,dict(site_id=c.site,thermal_id="DX_DAY_V1",initial=value)))
    save(out/"restart.json",dict(whole=one,left=left,right=right,delta_E=de))

    # Physical driver changes within one control cycle, including zero and unknown.
    meta=dict(site_id=c.site,timezone=c.offset,formal=False,thermal_id=c.case)
    weather=[driver(c,0,2),driver(c,2,3,T_out_C=34,available_kW=330),driver(c,5,10)]
    it=[dict(driver(c,0,15),evidence="test")]
    act=[dict(start=driver(c,3)["start"],duration_s=4,available_kW=220,cap_kW=40,control_mode="B")]
    b=list(batch(meta,weather,it,c,driver(c,15)["start"],act))
    assert len(b)==5 and abs(b[1][0]["Q_cool_kW"]-330)<1e-6
    assert b[2][0]["Q_cool_kW"]<=220+1e-9 and b[0][0]["P_cool_kW"]==129.25875
    save(out/"intra_step.json",b)
    missing=[dict(driver(c,0,5),available_kW=None)]
    no=next(batch(meta,missing,it[:0]+[dict(driver(c),evidence="test")],c,driver(c,5)["start"]))
    assert no[0]["complete"] is False
    # Keep the known prefix and IT; restore only from an independent state.
    bad=[driver(c,0,3600),driver(c,3600,3600,T_out_C=-11),driver(c,7200,3600)]
    partial=annual(c,bad,out/"low_domain")
    assert partial["coverage"]==1/3 and partial["E_cool_kWh"] is None and partial["longest_gap_s"]==7200
    bad[1]["T_out_C"]=None
    missing_hour=annual(c,bad,out/"missing_hour")
    assert missing_hour["known_cool_kWh"]>0 and missing_hour["IT_kWh"]==1500
    fresh=initial(c,bad[2]["start"],24.2,500,"DX",True)
    independent=step(fresh,bad[2],{},3600,c)
    assert independent["complete"]
    save(out/"restart_after_gap.json",dict(input=bad[2],synthetic_independent_seed=fresh,
         E_cool_kWh=independent["E_cool_kWh"],end=independent["next_state"]))
    low=deepcopy(cfg)
    low["room"].update(length_m=65,width_m=25,wall_exposed_m2=900,roof_exposed_m2=1625,air_volume_m3=8125)
    m=Config(low)
    cold=step(None,driver(m,dt=86400,T_out_C=-10,it_kW=15.26),{},86400,m)
    assert cold["first_out_s"]<cold["stop_s"]<86400 and cold["T1_C"]==20 and cold["E_cool_kWh"] is None
    rows=cold.pop("segments")
    table(out/"oversized_room.csv",rows)
    cold.update(gap_s=86400-cold["valid_s"],coverage=cold["valid_s"]/86400,config=low)
    save(out/"oversized_room.json",cold)
    save(out/"rejects.json",rejects)
    print("PASS",len(rejects),"negative cases, 7s split, clock, gaps and physical limits")


if __name__=="__main__":
    main(Path(sys.argv[1]))
