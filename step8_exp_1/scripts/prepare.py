"""Join official text runs, frozen features/splits and bounded metadata by typed identity."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import numpy as np
import pandas as pd

from sources import ROOT, REPO, digest

OUT = ROOT / "01_data"
RAW = "step1/data/runs/llm.parquet"
UP = "step8/01_data/01_source_snapshot/step3/analysis/master_feature_table.parquet"
PAPER = "step8/01_data/02_master/paper_master_all_features.parquet"
SPLIT = "step8/03_splits/development_confirmatory_split.csv"
KEY = "task model_id gpu_model num_gpus max_num_seqs tensor_parallel expert_parallel data_parallel seed num_request_repeats".split()
GROUP = "model_id gpu_model num_gpus weight_precision tensor_parallel data_parallel expert_parallel task seed".split()
STRINGS = set(KEY[:3])


def key(row):
    """JSON order does not identify a run. Accept equivalent numeric field types."""
    values = {}
    for name in KEY:
        value = row[name]
        if pd.isna(value):
            raise ValueError(f"Missing identity field {name}")
        if name in STRINGS:
            values[name] = str(value)
        else:
            integer = int(value)
            if float(value) != integer:
                raise ValueError(f"Non-integral identity field {name}")
            values[name] = integer
    return json.dumps(values, separators=(",", ":"), ensure_ascii=False)


def indexed(frame):
    frame = frame.copy()
    frame.index = frame.run_key.map(lambda value: key(json.loads(value)))
    if not frame.index.is_unique:
        raise ValueError("Duplicate run identity")
    return frame


def safe_ratio(a, b):
    return a.div(b.where(np.isfinite(b) & (b > 0))).replace([np.inf, -np.inf], np.nan)


def main():
    OUT.mkdir(exist_ok=True)
    spec = json.loads((REPO / "step1/analysis/source_manifest.json").read_text())
    assert digest(REPO / RAW) == spec["sha256"]
    raw = pd.read_parquet(REPO / RAW)
    d = raw[raw.task.isin(spec["parquet_metadata"]["scope_filter"])].copy()
    d["raw_row_index_0based"] = d.index
    d["run_key"] = [key(row) for row in d.to_dict("records")]
    d = indexed(d)
    u = indexed(pd.read_parquet(REPO / UP))
    m = indexed(pd.read_parquet(REPO / PAPER))
    splits = indexed(pd.read_csv(REPO / SPLIT))
    assert set(d.index) == set(u.index)
    assert set(d.index[d.is_stable]) == set(m.index) == set(splits.index)
    assert m.paper_row_id.is_unique and splits.paper_row_id.is_unique
    for field in ["paper_row_id","split","diag_model_id","x_protocol_task"]:
        assert m[field].sort_index().equals(splits[field].sort_index())
    assert np.array_equal(d.loc[m.index,"avg_power_watts"],m.P_total)
    assert np.array_equal(d.loc[u.index,"avg_power_watts"],u.y_gpu_avg_power_watts)
    assert (u.loc[d.index,"prov_results_path"].values == d.results_path.values).all()
    # Overlapping columns take their frozen canonical values on the frozen rows.
    extra = u.drop(columns=list(set(u.columns) & set(d.columns)))
    d = d.join(extra)
    for col in m.columns.intersection(d.columns):
        if col != "run_key":
            d.loc[m.index,col] = m[col]
    d = d.join(m.drop(columns=list(set(m.columns) & set(d.columns))))
    records = json.loads((REPO / "step2/analysis/result_metadata_manifest.json").read_text())["records"]
    meta = []
    fields = "request_rate burstiness max_concurrency endpoint_type num_prompts max_num_batched_tokens max_output_tokens duration request_throughput".split()
    for rec in records:
        path = REPO / rec["local_path"]
        data = path.read_bytes()
        assert hashlib.sha256(data).hexdigest() == rec["metadata_sha256"]
        obj = json.loads(data)
        k = key(json.loads(rec["run_key"]))
        assert d.at[k,"results_path"] == rec["results_path"]
        assert d.at[k,"model_id"] == obj["model_id"] and d.at[k,"max_num_seqs"] == obj["max_num_seqs"]
        vals = {f"meta_{f}":obj.get(f) for f in fields}
        vals.update(metadata_path=rec["local_path"],metadata_sha256=rec["metadata_sha256"], run_key=k)
        meta.append(vals)
    meta = indexed(pd.DataFrame(meta)).drop(columns="run_key")
    assert set(meta.index) == set(d.index)
    d = d.join(meta)
    manifests = pd.read_csv(REPO / "step8/01_data/06_manifests/method_evidence_manifest.csv")
    yaml = manifests.loc[manifests.role=="static_deployment"].set_index(["task","model_id","gpu_model"])
    assert yaml.index.is_unique
    d = d.join(yaml[["sha256","snapshot_path"]].rename(columns={"sha256":"deployment_recipe_sha256","snapshot_path":"deployment_recipe_path"}), on=["task","model_id","gpu_model"])
    d["dataset_revision"] = spec["dataset_revision"]
    d["source_path"] = RAW
    d["quality_reason"] = d.unstable_reason.str.split(":").str[0].replace("", "official_stable")
    d["P"],d["Q"],d["B"],d["C"] = d.avg_power_watts,d.request_throughput_req_per_sec,d.avg_batch_size,d.max_num_seqs
    d["p"],d["r_B"] = safe_ratio(d.P,d.num_gpus),safe_ratio(d.B,d.C)
    d["Q_tok"] = d.output_throughput_tokens_per_sec
    d["ITL"] = d.mean_itl_ms
    # Retain exact workload variant specified by the run directory.
    def variant(path):
        fields = Path(path).parent.name.split("+")
        pairs = dict(zip(fields[::2], fields[1::2],strict=True))
        return json.dumps({k:v for k,v in pairs.items() if k not in KEY},sort_keys=True)
    d["path_workload_variant"] = d.results_path.map(variant)
    d["scan_group_id"] = ["SG_"+hashlib.sha256(json.dumps(list(r),ensure_ascii=False,separators=(",",":")).encode()).hexdigest()[:12] for r in d[GROUP].itertuples(index=False,name=None)]
    d["within_group_C_order"] = d.groupby("scan_group_id").C.rank(method="dense").astype(int)
    d["same_C_raw_records"] = d.groupby(["scan_group_id","C"]).C.transform("size")
    stable=d[d.is_stable].copy()
    d["same_C_stable_records"] = d.set_index(["scan_group_id","C"]).index.map(stable.groupby(["scan_group_id","C"]).size()).fillna(0).astype(int)
    d["in_step8"] = d.paper_row_id.notna()
    # Empty split means genuinely outside Step 8.
    stable=d[d.is_stable].copy()
    checks = {"P_equals_E_over_t":(d.P,safe_ratio(d.steady_state_energy_joules,d.steady_state_duration_seconds)),
              "Q_equals_Qtok_over_length":(d.Q,safe_ratio(d.Q_tok,d.avg_output_len)),
              "length_equals_full_tokens_over_completed":(d.avg_output_len,safe_ratio(d.total_output_tokens,d.completed_requests)),
              "Q_equals_full_completed_over_window_seconds":(d.Q,safe_ratio(d.completed_requests,d.steady_state_duration_seconds)),
              "Q_equals_full_run_request_throughput":(d.Q,d.meta_request_throughput)}
    identities=[]
    for name,(a,b) in checks.items():
        valid=np.isfinite(a)&np.isfinite(b)
        close=np.isclose(a[valid],b[valid],rtol=1e-10,atol=1e-10)
        identities.append(dict(check=name,finite=int(valid.sum()),matches=int(close.sum()),max_absolute_difference=float((a-b).abs().max())))
        if name in list(checks)[:3]:
            assert close.all()
    pd.DataFrame(identities).to_csv(OUT/"identity_audit.csv",index=False)
    variations = []
    group_rows=[]
    fixed_tests=["path_workload_variant","meta_endpoint_type","meta_burstiness","meta_request_rate","meta_max_concurrency","meta_max_output_tokens",
                 "meta_max_num_batched_tokens","deployment_recipe_sha256","prov_config_revision","prov_planned_prompt_template_sha256","prov_planned_base_input_lengths_sha256",
                 "prov_planned_request_list_sha256","prov_planned_dataset_revision","prov_planned_tokenizer_revision"]
    for gid,g in d.groupby("scan_group_id"):
        fixed_differences=[field for field in fixed_tests if g[field].dropna().nunique()>1]
        for field in fixed_tests+["num_request_repeats","meta_num_prompts","steady_state_duration_seconds","avg_output_len","x_workload_benchmark_input_tokens_mean","prov_planned_tokenization_status"]:
            vals=g[field].dropna()
            variations.append(dict(scan_group_id=gid,field=field,distinct_nonmissing=vals.nunique(),missing=g[field].isna().sum(),
                                   values=json.dumps(sorted(vals.unique().tolist(),key=str),default=str,ensure_ascii=False)))
        sg=g[g.is_stable]
        group_rows.append(dict(scan_group_id=gid,**g[GROUP].iloc[0].to_dict(),raw_rows=len(g),stable_rows=len(sg),n_C_raw=g.C.nunique(),n_C_stable=sg.C.nunique(),
                          stable_C=json.dumps(sorted(sg.C.unique().tolist())),split="|".join(sg.split.dropna().unique()),repeat_values=json.dumps(sorted(g.num_request_repeats.unique().tolist())),
                          independent_config_differences="|".join(fixed_differences),recipe_known=bool(g.deployment_recipe_sha256.notna().all()),
                          base_lengths_available=bool(g.prov_planned_base_input_lengths_sha256.fillna("").str.len().eq(64).all()),
                          runtime_engine_flags="per-run effective engine configuration unrecorded",
                          comparison_quality="review_independent_differences" if fixed_differences else "matched_recorded_fields_runtime_partially_observed"))
    groups=pd.DataFrame(group_rows)
    d=d.join(groups.set_index("scan_group_id")[["comparison_quality"]],on="scan_group_id")
    stable=d[d.is_stable].copy()
    for df,file in [(d,"run_master"),(stable,"stable_run_master")]:
        df.sort_values(["scan_group_id","C","num_request_repeats"]).to_parquet(OUT/(file+".parquet"),index=False)
    membership="raw_row_index_0based paper_row_id run_key scan_group_id model_id split C B r_B P p Q Q_tok within_group_C_order same_C_raw_records same_C_stable_records in_step8 quality_reason comparison_quality num_request_repeats metadata_path".split()
    d.sort_values(["scan_group_id","C","num_request_repeats"])[membership].to_csv(OUT/"run_group_membership.csv",index=False)
    groups.to_csv(OUT/"scan_group_manifest.csv",index=False)
    pd.DataFrame(variations).to_csv(OUT/"within_group_config_audit.csv",index=False)
    print(groups.comparison_quality.value_counts().to_dict(),d.shape,stable.shape,stable.scan_group_id.nunique())
    print(groups.independent_config_differences.value_counts().to_dict())


if __name__ == "__main__":
    main()

