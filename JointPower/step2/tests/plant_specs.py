"""Write a NEW set of four editable scenario templates, without modifying prior files."""
from pathlib import Path
import argparse
import csv
import json
import sys
NEW = Path(__file__).resolve().parents[1]
ROOT = NEW.parents[1]
sys.path.insert(0,str(ROOT))
from JointPower.step1.revision_1_3_2.src import facility as f


def make(code, folder, modules):
    base = ROOT / "Workload/step2/results" / folder
    meta = f.read(base/"business/manifest.json")
    assert meta["site_id"] == "pending_site" and meta["facility_id"] == "pending_facility"
    with (base/"inventory.csv").open(encoding="utf-8-sig",newline="") as file:
        inventory = list(csv.DictReader(file))
    n = len(inventory)
    g = sum(int(row["installed_gpus"]) for row in inventory)
    label = "JP2-"+folder
    spec = f.read(f.TEMPLATE)
    for key in ("annual_it_kWh","end_exclusive"):
        del spec[key]
    spec.update(case_id=label+"-air",site_id=label,start=meta["start"],
                template_note="Synthetic single zone. See JointPower/step2/contracts/plant.md")
    if modules:
        # Equivalent 50 x 20 x 5 m air halls side by side, external perimeter only.
        rows,cols = modules
        blocks=rows*cols
        length,width,height=50*rows,20*cols,5
        area=length*width
        spec["room"].update(length_m=length,width_m=width,height_m=height,
                  air_volume_m3=area*height,wall_exposed_m2=2*(length+width)*height,
                  roof_exposed_m2=area,solar_area_m2=area,other_sensible_kW=blocks)
        capacity=800*blocks
        spec["dx"].update(n_enabled=8*blocks,available_cooling_kW=capacity)
        spec["fc"].update(n_enabled=3*blocks,Vmax_m3_s=102*blocks,Q_limit_kWth=capacity)
    else:
        # Use Step1's small-room geometry for the five-host example only.
        small=f.make_site(n,g)["spec"]
        spec["room"]=small["room"]
        capacity=40
        spec["dx"].update(n_enabled=4,available_cooling_kW=capacity,
                          q_rated_per_unit_kW=10,p_rated_per_unit_kW=2.5)
        spec["fc"].update(n_enabled=1,unit_m3_s=5,Vmax_m3_s=5,Q_limit_kWth=capacity)
    # Explicit SI data, no filesystem lookup of the optional named FC profile.
    spec["fc"].pop("profile")
    spec["control"].update(ramp_kWth_s=capacity/5,q_initial=0)
    spec["shared_capacity_kWth"]=capacity
    grouping=(n+15)//16
    groups={k:[dict(id=label+"-"+k,count=grouping,device=device)]
            for k,device in zip(("network","storage","rack_it"),
            ("dell_z9864f_atis","ibm_fs5300_12","aten_kg0016_220"),strict=True)}
    room=spec["room"]
    aux=room["length_m"]*room["width_m"]*room["light_W_m2"]/1000+room["other_sensible_kW"]
    result = dict(site_id=label,facility_id=label+"-facility",layout_version=meta["layout_version"],
        n_hosts=n,n_cards=g,thermal_id=spec["case_id"],legacy=False,spec=spec,strategy="fixed",
        initial=dict(T_C=24.,Q_prev_kW=0.,mode="DX",started=False),plan=dict(groups=groups),
        eta_IT=.95,eta_nonIT=.98,aux_kW=aux,
        evidence="JP2 synthetic planning only. Cooling v2.1.2 C_winter and Step1 JP-1.3.2, contracts/plant.md",
        conditioned_zones=1,formal=False,timezone="+08:00")
    f.validate(result,meta["start"])
    return result


if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("out",type=Path)
    args=p.parse_args()
    args.out.mkdir(exist_ok=True,parents=True)
    for code,folder,modules in [("C","C_crossday",None),("A","A_baseline_2025",(6,6)),
                                ("B","B_leap_2040",(1,3)),("D","custom_example",(1,1))]:
        with (args.out/f"site_{code}.json").open("x",encoding="utf-8",newline="\n") as h:
            json.dump(make(code,folder,modules),h,indent=2,allow_nan=False)
            h.write("\n")

