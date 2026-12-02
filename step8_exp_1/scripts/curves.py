"""Rebuild observed relative-throughput curves and transfer diagnostics from the run ledgers."""
import argparse
import itertools
import json
import math
import os
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "01_data"
OUT = ROOT / "03_task_B_curves"
TRANSFER = ROOT / "05_transfer_validation"
FIG = ROOT / "figures" / "task_B"
REPORT = ROOT / "reports"
BINS = [0, .1, .25, .5, .75, .9, 1, np.inf]
LABELS = ["(0,.10]", "(.10,.25]", "(.25,.50]", "(.50,.75]", "(.75,.90]", "(.90,1]", "(1,inf)"]


def csv(df, location):
    df.to_csv(location, index=False, encoding="utf-8-sig")


def bins(rho):
    return pd.cut(rho, bins=BINS, labels=LABELS, ordered=True)


def compute_pair(point, ref, duplicate):
    if not all(math.isfinite(x) and x > 0 for row in (point, ref)
               for x in (row.P, row.Q, row.B, row.C, row.output_throughput_tokens_per_sec)):
        raise ValueError(f"Unusable denominator or measurement: {point.paper_row_id}/{ref.paper_row_id}")
    anchor = ref.paper_row_id == point.paper_row_id
    change = point.num_request_repeats != ref.num_request_repeats
    return dict(pair_id=f"{ref.paper_row_id}_{point.paper_row_id}",
                reference_curve_id=f"R_{ref.paper_row_id}", scan_group_id=ref.scan_group_id,
                split=ref.split, model_id=ref.model_id, diag_model_id=ref.model_id,
                gpu_model=ref.gpu_model, gpu_count=ref.num_gpus, task=ref.task,
                architecture=ref.architecture, ref_paper_row_id=ref.paper_row_id,
                point_paper_row_id=point.paper_row_id, ref_run_key=ref.run_key, point_run_key=point.run_key,
                C_ref=ref.C, C_point=point.C, B_ref=ref.B, B_point=point.B,
                fill_ref=ref.r_B, fill_point=point.r_B, Q_ref=ref.Q, Q_point=point.Q,
                P_ref_total_W=ref.P, P_point_total_W=point.P,
                Q_tok_ref=ref.output_throughput_tokens_per_sec,
                Q_tok_point=point.output_throughput_tokens_per_sec,
                ref_repeats=ref.num_request_repeats, point_repeats=point.num_request_repeats,
                ref_duration_s=ref.steady_state_duration_seconds, point_duration_s=point.steady_state_duration_seconds,
                ref_output_len=ref.avg_output_len, point_output_len=point.avg_output_len,
                rho_request=point.Q/ref.Q, k_power=point.P/ref.P,
                rho_concurrency=point.C/ref.C, rho_actual_concurrency=point.B/ref.B,
                rho_output_token=point.output_throughput_tokens_per_sec/ref.output_throughput_tokens_per_sec,
                is_reference_anchor=anchor, repeat_count_changed=change, duplicate_C_endpoint=duplicate,
                comparison_quality=("duplicate_C_different_repeat_strategy" if duplicate else
                                    "possible_repeat_confounding" if change else "matched_recorded_fields"),
                support_status="observed_anchor" if anchor else "observed_scan_proxy",
                provenance_id="01_data/stable_run_master.parquet")


def make_pairs(stable):
    main, sensitive = [], []
    assert stable.paper_row_id.is_unique
    for _, g in stable.groupby("scan_group_id", sort=True):
        assert g.model_id.nunique() == g.split.nunique() == g.num_gpus.nunique() == 1
        rows = list(g.sort_values(["C","paper_row_id"]).itertuples(index=False))
        duplicates = set(g.loc[g.C.duplicated(keep=False), "C"])
        for ref in rows:
            for pt in rows:
                if pt.C < ref.C or ref.paper_row_id == pt.paper_row_id:
                    dupe = ref.C in duplicates or pt.C in duplicates
                    pair = compute_pair(pt, ref, dupe)
                    if dupe and not pair["is_reference_anchor"]:
                        sensitive.append(pair)
                    else:
                        main.append(pair)
    return pd.DataFrame(main), pd.DataFrame(sensitive)


def counts(g):
    return {"n_pairs":len(g), "n_curves":g.reference_curve_id.nunique(),
            "n_groups":g.scan_group_id.nunique(),"n_models":g.model_id.nunique(),
            "n_original_runs":len(set(g.ref_paper_row_id) | set(g.point_paper_row_id))}


def curve_diagnostics(pairs):
    manifest, cases, flips = [], [], []
    for cid, g in pairs.groupby("reference_curve_id"):
        g = g.sort_values("C_point")
        pts = list(g.itertuples(index=False))
        ref = pts[-1]
        assert ref.is_reference_anchor and g.is_reference_anchor.sum() == 1
        q = g.rho_request.to_numpy()
        k = g.k_power.to_numpy()
        dq = np.diff(q)
        dk = np.diff(k)
        peak = g.loc[g.k_power.eq(g.k_power.max()),"C_point"]
        def branch(c):
            return "pre_P_peak" if c < peak.min() else "post_P_peak" if c > peak.max() else "P_peak_or_tie_interval"
        def q_region(a,b):
            segment=g.loc[g.C_point.between(a.C_point,b.C_point),"rho_request"].to_numpy()
            return ("near_flat_range_within_2pp" if np.ptp(segment)<=.02 else
                    "folding_interval" if (np.diff(segment)>0).any() and (np.diff(segment)<0).any()
                    else "other_interval")
        default_near = False
        for a,b in itertools.combinations(pts,2):
            dr,dp = abs(a.rho_request-b.rho_request),abs(a.k_power-b.k_power)
            if dr <= .05:
                cases.append(dict(reference_curve_id=cid, scan_group_id=ref.scan_group_id,model_id=ref.model_id,
                     split=ref.split, C_ref=ref.C_ref, C_a=a.C_point,C_b=b.C_point,
                     paper_row_a=a.point_paper_row_id,paper_row_b=b.point_paper_row_id,
                     rho_a=a.rho_request,rho_b=b.rho_request,k_a=a.k_power,k_b=b.k_power,
                     delta_rho_abs=dr,delta_k_abs=dp,delta_P_abs_W=abs(a.P_point_total_W-b.P_point_total_W),
                     a_branch=branch(a.C_point),b_branch=branch(b.C_point),Q_interval=q_region(a,b),
                     includes_anchor=b.is_reference_anchor))
                default_near |= dr<=.02 and dp>=.05
        for a,b in zip(pts,pts[1:]):
            if b.rho_request < a.rho_request:
                flips.append(dict(reference_curve_id=cid, scan_group_id=ref.scan_group_id,model_id=ref.model_id,
                                  split=ref.split,C_ref=ref.C_ref,C_from=a.C_point,C_to=b.C_point,
                                  rho_from=a.rho_request,rho_to=b.rho_request,k_from=a.k_power,k_to=b.k_power))
        manifest.append(dict(reference_curve_id=cid, scan_group_id=ref.scan_group_id,
            ref_paper_row_id=ref.ref_paper_row_id, model_id=ref.model_id, split=ref.split,
            gpu_model=ref.gpu_model,gpu_count=ref.gpu_count,task=ref.task,C_ref=ref.C_ref,n_nonself=len(g)-1,
            rho_min=q.min(),rho_max=q.max(),k_min=k.min(),k_max=k.max(),
            C_obs_P_peaks="|".join(map(str,peak)),ref_curve_has_q_decline=bool((dq<0).any()),
            ref_curve_has_p_decline=bool((dk<0).any()), q_fold=(dq<0).any() and (dq>0).any(),
            p_fold=(dk<0).any() and (dk>0).any(),
            q_decline_gt_1pct=bool((dq < -.01*q[:-1]).any()),p_decline_gt_1pct=bool((dk < -.01*k[:-1]).any()),
            ref_curve_has_ambiguity=default_near, anchor_only=len(g)==1,
            duplicate_C_reference=ref.duplicate_C_endpoint, figure=f"figures/task_B/{ref.scan_group_id}.png"))
    return pd.DataFrame(manifest),pd.DataFrame(cases),pd.DataFrame(flips)


def summarize(pairs, curves, near):
    p = pairs[~pairs.is_reference_anchor].copy()
    p["rho_bin"] = bins(p.rho_request)
    assert p.rho_bin.notna().all()
    support, unusual = [],[]
    for name,g in [("all",p),*p.groupby("split")]:
        for b in LABELS:
            sub=g[g.rho_bin==b]
            support.append(dict(scope=name,rho_bin=b,**counts(sub),n_pairs_scope=len(g),
               rho_min=sub.rho_request.min(),rho_max=sub.rho_request.max(),k_q10=sub.k_power.quantile(.1),
               k_median=sub.k_power.median(),k_q90=sub.k_power.quantile(.9)))
        for label,sub in [("rho_gt_1",g[g.rho_request>1]),("k_gt_1",g[g.k_power>1]),
                          ("both_gt_1",g[(g.rho_request>1)&(g.k_power>1)]),
                          ("all_nonself",g)]:
            unusual.append(dict(scope=name,subset=label,**counts(sub),rho_max=sub.rho_request.max(),k_max=sub.k_power.max()))
    conditions=[]
    by_ref=[]
    for (cap,gpu),group in p.groupby(["C_ref","gpu_model"]):
        for label,sub in [("all_nonself",group),("rho_gt_1",group[group.rho_request>1]),
                          ("k_gt_1",group[group.k_power>1])]:
            by_ref.append(dict(C_ref=cap,gpu_model=gpu,subset=label,**counts(sub),
                               denominator=len(group),rho_max=sub.rho_request.max(),k_max=sub.k_power.max()))
    for key in ["gpu_model","architecture","gpu_count","task","C_ref","repeat_count_changed","model_id"]:
        for (val,b),sub in p.groupby([key,"rho_bin"],observed=True):
            # One median per model to moderate long-scan and repeated-reference effects.
            med=sub.groupby("model_id").k_power.median()
            conditions.append(dict(condition=key,value=val,rho_bin=b,**counts(sub),
                median_of_model_medians=med.median(),between_model_p10=med.quantile(.1),
                between_model_p90=med.quantile(.9),pooled_pair_median=sub.k_power.median()))
    diags=[]
    for name,g in [("all",p),*p.groupby("task")]:
        for field in ["rho_concurrency","rho_actual_concurrency","rho_output_token"]:
            diff=g[field]-g.rho_request
            diags.append(dict(scope=name,coordinate=field,**counts(g),
                   median_signed_diff=diff.median(),median_abs_diff=diff.abs().median(),
                   p90_abs_diff=diff.abs().quantile(.9),max_abs_diff=diff.abs().max(),
                   spearman=g[[field,"rho_request"]].corr(method="spearman").iloc[1,0]))
    sensitivity=[]
    for dr,dk in itertools.product([.01,.02,.05],[.05,.10]):
        a=near[(near.delta_rho_abs<=dr)&(near.delta_k_abs>=dk)]
        sensitivity.append(dict(max_delta_rho=dr,min_delta_k=dk,n_point_comparisons=len(a),
            n_curves=a.reference_curve_id.nunique(),n_groups=a.scan_group_id.nunique(),
            n_models=a.model_id.nunique(),n_curves_with_nonself=curves.n_nonself.gt(0).sum()))
    for fn, data in [("load_support_summary",support),("nonmonotonicity_summary",unusual),
           ("conditional_curve_summary",conditions),("coordinate_diagnostics",diags),
           ("ambiguity_sensitivity",sensitivity),("above_reference_by_cap_gpu",by_ref)]:
        csv(pd.DataFrame(data),OUT/f"{fn}.csv")


def symdiff(a,b):
    return 2*abs(a-b)/(a+b) if np.isfinite(a+b) and a+b>0 else np.nan


def transfer(raw):
    matches=[]
    checked=invalid=0
    for group,g in raw.groupby("scan_group_id"):
        for a,b in itertools.combinations(g.sort_values(["C","run_key"]).itertuples(index=False),2):
            if a.C==b.C:
                continue
            checked+=1
            db,dq=symdiff(a.B,b.B),symdiff(a.Q,b.Q)
            if not np.isfinite([db,dq]).all() or min(a.Q,b.Q)<=0:
                invalid+=1
                continue
            if max(db,dq)>.10:
                continue
            row=dict(scan_group_id=group,model_id=a.model_id,task=a.task,gpu_model=a.gpu_model,
                     gpu_count=a.num_gpus,delta_B_abs=abs(a.B-b.B),delta_Q_abs=abs(a.Q-b.Q),
                     delta_P_abs_W=abs(a.P-b.P),delta_B_symmetric=db,delta_Q_symmetric=dq,
                     delta_P_symmetric=symdiff(a.P,b.P),meets_5pct=max(db,dq)<=.05,
                     both_stable=bool(a.is_stable and b.is_stable),
                     evidence_grade="matched_aggregates_only_arrival_uncontrolled")
            for rowid,obs in [("low",a),("high",b)]:
                for field in ["paper_row_id","run_key","C","B","Q","P","r_B","num_request_repeats",
                              "steady_state_duration_seconds","avg_output_len","mean_itl_ms","is_stable",
                              "unstable_reason","results_path"]:
                    row[f"{field}_{rowid}"]=getattr(obs,field)
            matches.append(row)
    e=pd.DataFrame(matches)
    csv(e,TRANSFER/"equivalence_evidence.csv")
    (TRANSFER/"screening_denominators.json").write_text(json.dumps(dict(
        text_rows=len(raw),scan_groups=raw.scan_group_id.nunique(),distinct_C_pairs=checked,
        unavailable_B_or_Q=invalid,matches_10pct=len(e),matches_5pct=int(e.meets_5pct.sum())),indent=2))
    return e


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--stage",choices=["tables","views","all"],default="all")
    stage=parser.parse_args().stage
    for d in (OUT,TRANSFER,FIG,REPORT):
        d.mkdir(exist_ok=True,parents=True)
    if stage!="views":
        stable=pd.read_parquet(DATA/"stable_run_master.parquet")
        pairs, sensitivity=make_pairs(stable)
        curves,near,flips=curve_diagnostics(pairs)
        flags=["ref_curve_has_q_decline","ref_curve_has_p_decline","ref_curve_has_ambiguity"]
        pairs=pairs.merge(curves[["reference_curve_id",*flags]],on="reference_curve_id",validate="many_to_one")
        assert pairs.pair_id.is_unique and pairs.is_reference_anchor.sum()==len(stable)
        pairs.to_parquet(OUT/"normalized_pair_master.parquet",index=False)
        csv(pairs,OUT/"normalized_pair_master.csv")
        csv(sensitivity,OUT/"duplicate_C_pair_sensitivity.csv")
        csv(curves,OUT/"reference_curve_manifest.csv")
        csv(near,OUT/"ambiguity_cases.csv")
        csv(flips,OUT/"q_foldback_segments.csv")
        summarize(pairs,curves,near)
        transfer(pd.read_parquet(DATA/"run_master.parquet"))
        print(f"Authoritative tables: {len(pairs)} entries; {len(curves)} references")
    if stage!="tables":
        from curve_views import views
        views()


if __name__=="__main__":
    main()
