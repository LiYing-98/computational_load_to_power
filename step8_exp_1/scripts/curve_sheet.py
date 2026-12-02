"""Export curve tables as typed, filterable, one-way workbook views."""
import pandas as pd
from curves import OUT
from research_workbook import write_workbook


def build():
    p=pd.read_parquet(OUT/"normalized_pair_master.parquet")
    lead=["pair_id","C_ref","C_point","rho_request","k_power","Q_ref","Q_point","P_ref_total_W",
          "P_point_total_W","is_reference_anchor","model_id","gpu_model","gpu_count","task","split"]
    p=p[lead+[col for col in p.columns if col not in lead]]
    ex=p[(p.model_id.str.lower()=="openai/gpt-oss-120b") & (p.gpu_count==1)&(p.gpu_model=="B200")&
         (p.task=="gpqa")&p.C_ref.isin([256,3072])]
    sheets={"负荷区间":pd.read_csv(OUT/"load_support_summary.csv"),
            "同组两个参考":ex[lead],"参考配置":pd.read_csv(OUT/"reference_curve_manifest.csv"),
            "全部配对和锚点":p,"近似多值":pd.read_csv(OUT/"ambiguity_cases.csv"),
            "阅读说明":pd.DataFrame([["规范源表","03_task_B_curves/normalized_pair_master.parquet"],
                ["rho_request","原始 benchmark Q_point / Q_ref，表示相对于实际部署参考的吞吐量情景。"],
                ["k_power","原始总 GPU 稳态 P_point / P_ref，单位 W/W。"],
                ["is_reference_anchor","点和参考为同一条实验；统计与训练只用非自配对。"],
                ["角色","这是机器可读结果的静态查看副本。C、B、Q 和 P 的目标点测值均用于离线构造或诊断。"]],
                columns=["项目","含义"])}
    return write_workbook(OUT/"normalized_curves.xlsx",sheets)


if __name__=="__main__":
    print(build())
