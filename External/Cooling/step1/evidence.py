"""Traceable, non-fitted parameter checks. The scenario model does not import this file."""
from pathlib import Path
import argparse
from cooling.batch import ROOT
from cooling.export import save, table, fresh
from cooling.inputs import load_csv, load_json
from cooling.model import Model
from cooling.physics import require


def audit(folder):
    dst=fresh(folder)
    ref={s["id"]:s for s in load_csv(ROOT/"data/evidence_review.csv")}
    cfg=load_json(ROOT/"examples/day.json")
    model=Model(cfg)
    data=[]
    for r in load_csv(ROOT/"data/ratings.csv"):
        id=r["case_id"]
        if id!="R0":
            require(ref[id.split("_")[0]]["url"]==r["source_url"],"source locator")
        paired=r["cooling_basis"]=="net_sensible" and r["power_scope"] in (
            "indoor_plus_outdoor_system","whole_system")
        ratio=float(r["q_kW"])/float(r["p_kW"]) if r["p_kW"] else None
        lo,hi=model.curve.room_domain
        domain=lo<=float(r["T_in_C"])<=hi
        if id=="R0":
            require(ratio==4 and r["eligible"]=="scenario_only","scenario rating")
        else:
            require(r["eligible"]=="excluded" and not (paired and domain and ratio),"review new evidence")
        data.append(dict(id=id,model=r["model"],net_system_pair=paired,room_domain_match=domain,
                         original_basis_ratio=ratio,used_in_demo=id=="R0",used_for_accuracy=False))
    table(dst/"rating_audit.csv",data)
    # R09. Specific heat in J/(mol K), molecular weight g/mol, ratio in kJ/(kg K).
    t=298.15/1000
    cp=18.42868+24.64301*t-8.913720*t*t+9.664706*t**3-0.012643/t**2
    save(dst/"references.json",dict(Fe_source="R09",T_K=298.15,Fe_cp_J_molK=cp,
        Fe_molar_mass_g_mol=55.845,Fe_cp_kJ_kgK=cp/55.845,server_reference="R03",
        sample_2RU_mean_kJ_K=12.0,weight_reference="R10",H100_H200_max_kg=130.45,
        measured_target_points=0,eligible_independent_off_design_points=0,
        field_accuracy_verified=False,adopted_as_C2=False))
    solids=load_json(ROOT/"examples/mass.json")[2]["components"]
    table(dst/"material_ledger.csv",[
        dict(**x,theoretical_kJ_K=x["mass_kg"]*x["cp_kJ_kgK"],
             effective_kJ_K=x["mass_kg"]*x["cp_kJ_kgK"]*x["alpha"],
             evidence="synthetic_scenario") for x in solids])
    print(len(data),"ratings screened. No matched field points.")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",required=True,type=Path)
    audit(parser.parse_args().out)
