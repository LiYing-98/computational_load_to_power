"""Join numeric exports only after the checks, conserving original units."""
from pathlib import Path
import csv,sys,math
from years21 import read,readrows,table,save
from settings21 import digest


def main(root):
    target=root/"年度策略对照.csv"
    fields=next(iter(readrows("kit/templates/年度策略对照.csv"))).keys()
    groups=[]
    checks=[]
    for g in ("A","B","C"):
        for strategy in ("fixed","capacity"):
            d=root/g/strategy
            a=read(d/"summary.json")
            peak=max(float(x["P_cool_kW"]) for x in readrows(d/"hourly.csv"))
            item=[g,strategy,dict(A="history/01/isolated/C2/data/year_2026_01/annual_case.json",
                   B="qa_year/annual_case.json",C="data/C.json")[g],a["version"],a["config_hash"],a["valid_s"]/3600,
                   a["E_cool_kWh"],a["E_cool_kWh"],a["Q_cool_kWh"],a["COP_cool"],a["DX_s"]/3600,a["FC_s"]/3600,
                   (a["valid_s"]-a["DX_s"]-a["FC_s"])/3600,peak,a["switches"],a["protections"],
                   "不计初启，保护切换已计入总数",a["shortest_s"],a["out_band_s"],a["shortfall_kWh"],
                   a["longest_gap_s"]/3600,dict(A="原版合成点",B="六项测试参数",C="工程估算，非实测")[g]]
            assert len(item)==len(fields)
            groups.append(dict(zip(fields,item)))
            assert a["complete"] and a["valid_s"]==31536000 and a["IT_kWh"]==3942000
            if g!="A":
                report=read(root/g/(strategy+"_audit.json"))
                assert report["ok"] and report["counts"]["steps"]==6307200
                for key in ("daily","monthly"):
                    assert read(root/g/"restarts"/strategy/key/"comparison.json")["ok"]
                checks.append(dict(group=g,policy=strategy,peak_hour_kW=peak,**report["counts"],
                       max_abs_P_kW=report["max_abs"]["steps"]["P_cool_kW"]["abs"],**report["heat"]["segments"]))
    table(target,groups)
    table(root/"year_errors.csv",checks)
    rows=[]
    seasons=read(root/"seasonal_audit.json")
    assert seasons["ok"]
    fine=readrows(root/"seasons_refined/summary.csv")
    for normal,refined in zip(readrows(root/"seasons/summary.csv"),fine,strict=True):
        key=normal["season"]+"_"+normal["strategy"]
        err=seasons["scenarios"][key]
        assert err["ok"]
        row=dict(case=key,**err["heat"]["segments"])
        for k in ("E_cool_kWh","T_min_C","T_max_C","out_band_s","shortfall_kWh","switches"):
            row[k]=float(normal[k])
            row["fine_"+k]=float(refined[k])
            row["delta_"+k]=float(refined[k])-float(normal[k])
        rows.append(row)
    table(root/"refinement.csv",rows)
    for s in ("fixed","capacity"):
        v=readrows(root/"sensitivity"/s/"cases.csv")
        for idx,g in enumerate(("B","C")):
            assert abs(float(v[idx]["annual_kWh"])-read(root/g/s/"summary.json")["E_cool_kWh"])<1e-6
    print("6 years, 4 full independent audits, 6 seasonal cases and two time steps")


if __name__=="__main__":
    main(Path(sys.argv[1]))
