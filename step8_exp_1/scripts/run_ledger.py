"""Create the filterable run ledger with native numeric values and field notes."""
from pathlib import Path
import pandas as pd

from sources import ROOT
from research_workbook import write_workbook


def main():
    data = ROOT / "01_data"
    raw = pd.read_parquet(data / "run_master.parquet")
    stable = raw.loc[raw.in_step8]
    columns = """paper_row_id raw_row_index_0based scan_group_id split model_id task gpu_model num_gpus
    C B r_B P p Q Q_tok mean_itl_ms quality_reason unstable_reason
    num_request_repeats steady_state_duration_seconds avg_output_len weight_precision
    tensor_parallel data_parallel expert_parallel seed architecture same_C_stable_records
    meta_request_rate meta_num_prompts meta_max_output_tokens prov_planned_tokenization_status
    deployment_recipe_path metadata_path run_key""".split()
    notes = [
        ("raw_row_index_0based","冻结 Parquet 全表的零基行号。"),
        ("paper_row_id / split","仅原 Step 8 纳入行具有冻结编号及原划分。"),
        ("scan_group_id","由九个配置字段的有序取值产生，同组内扫描 C。"),
        ("C / B / r_B","配置并发上限、窗口平均运行序列数及 B/C。"),
        ("P / p","稳态窗口全部 GPU 平均功率 W、按卡数平均 W/GPU。"),
        ("Q / Q_tok","Q 为窗口输出 token/s 除以全程平均每请求实际输出长度，单位 req/s；Q_tok 为稳态 token/s。"),
        ("meta_request_rate","客户端设定值 inf 表示持续充分供给。"),
        ("same_C_stable_records","同一组同一并发上限的冻结行数。重复策略会影响测量。"),
        ("quality_reason","上游质量标记。排除行保留完整原因与数值。"),
        ("主数据","run_master.parquet 与 stable_run_master.parquet 保存全字段和完整精度。"),
    ]
    write_workbook(data/"run_ledger.xlsx", {"字段说明":pd.DataFrame(notes,columns=["字段","含义"]),
                                            "文本运行694":raw[columns], "冻结运行565":stable[columns],
                                            "并发扫描组":pd.read_csv(data/"scan_group_manifest.csv")})


if __name__ == "__main__":
    main()

