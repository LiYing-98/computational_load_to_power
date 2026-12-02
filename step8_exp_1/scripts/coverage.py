"""Reproduce the measured-point power coverage analysis from the aligned ledgers."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys

sys.dont_write_bytecode = True
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OLD = ROOT.parent / "step8"
OUT = ROOT / "02_task_A_coverage"
FIG = ROOT / "figures/task_A"
os.environ.setdefault("MPLCONFIGDIR", str(ROOT / "reproducibility/.mplcache"))
RULES = json.loads((ROOT / "00_protocol/coverage_rules.json").read_text(encoding="utf-8"))
PRIMARY = dict(t=RULES["power_fraction"], count=RULES["minimum_plateau_points"],
               span=RULES["minimum_C_span"], elasticity=RULES["maximum_absolute_elasticity"])
GROUP_INFO = ["scan_group_id", "model_id", "gpu_model", "num_gpus", "architecture", "task",
              "weight_precision", "tensor_parallel", "data_parallel", "expert_parallel", "seed", "split"]
CLASSES = ["post_peak_decline", "plateau", "preliminary_decline", "continued_growth",
           "complex_or_unresolved", "insufficient_distinct_C"]


def json_list(vals):
    return json.dumps(np.asarray(vals).tolist(), ensure_ascii=False, separators=(",", ":"))


def classify(frame, t, count, span, elasticity, power="P"):
    """Input rows are sorted by C. Flags and positional evidence refer to that order."""
    c, p = (frame[col].to_numpy(dtype=float) for col in ("C", power))
    ids = frame.paper_row_id.to_numpy()
    n = len(c)
    if not n:
        raise ValueError("An empty scan has no measured curve")
    valid = (np.isfinite(c).all() and np.isfinite(p).all() and (c > 0).all() and
             (p > 0).all() and (np.diff(c) > 0).all())
    pts = pd.DataFrame(index=frame.index)
    flags = ["observed_peak", "within_peak_band", "plateau_point", "after_internal_peak",
             "strong_near_peak", "strong_decline_point", "direct_evidence"]
    for key in flags:
        pts[key] = False
    record = dict(n_rows=n, n_distinct_C=len(np.unique(c)), primary_class="complex_or_unresolved",
                  evidence_grade="unresolved", plateau=False, internal_peak=False, strong_decline=False,
                  preliminary_decline=False, strong=False, tail_drop=np.nan, P_peak=np.nan,
                  invalid_reason="", plateau_interval_count=0)
    if not valid:
        record["invalid_reason"] = "nonfinite_or_nonpositive_C_or_P_or_repeated_or_unsorted_C"
        # A repeated interior cap precludes primary shape adjudication, but its
        # existence does not erase the actual measured maximum or the endpoint.
        if np.isfinite(c).all() and np.isfinite(p).all() and min(c)>0 and min(p)>0:
            peaks=p==p.max()
            ends=c==c.max()
            endpoint_values=p[ends]
            pts["observed_peak"]=peaks
            pts["within_peak_band"]=p>=p.max()*(1-t)
            internal=c[peaks].min()>c.min() and c[peaks].max()<c.max()
            pts["after_internal_peak"]=(c>c[peaks].max()) & internal
            record.update(P_peak=p.max(),peak_C=json_list(np.unique(c[peaks])),
                          peak_row_ids=json_list(ids[peaks]),endpoint_is_peak=bool((peaks&ends).any()),
                          internal_peak=internal,C_first=c.min(),C_last=c.max(),
                          P_last=endpoint_values[0] if len(endpoint_values)==1 else np.nan,
                          tail_drop=1-endpoint_values[0]/p.max() if len(endpoint_values)==1 else np.nan)
        return record, pts
    peak = p.max()
    peaks = np.flatnonzero(p == peak)
    first, last = peaks[[0, -1]]
    internal = bool(first > 0 and last < n-1 and p[:first].min() < peak)
    near = p >= peak*(1-t)
    after = (np.arange(n) > last) & internal
    lower = after & (p <= peak*(1-t))
    qualifies = n >= RULES["minimum_distinct_C"]
    strong_decline = bool(qualifies and lower[-1] and lower.sum() >= 2)
    preliminary = bool(qualifies and lower[-1] and not strong_decline)
    intervals = []
    plateau_points = np.zeros(n, dtype=bool)
    for start in range(n//2, n):
        for end in range(start+count-1, n):
            ratio = c[end]/c[start]
            if ratio < span or not near[start:end+1].all():
                continue
            subset = p[start:end+1]
            spread = (subset.max()-subset.min())/subset.max()
            slope = np.log(p[end]/p[start])/np.log(ratio)
            if spread <= t and abs(slope) <= elasticity:
                intervals.append((start, end, ratio, slope, spread))
                plateau_points[start:end+1] = True
    plateau = bool(qualifies and intervals)
    growth = bool(n>=3 and len(peaks)==1 and last==n-1 and (np.diff(p[-3:])>0).all()
                  and (p[-1]/p[-3]-1)>t)
    label = ("insufficient_distinct_C" if not qualifies else "post_peak_decline" if strong_decline
             else "plateau" if plateau else "preliminary_decline" if preliminary
             else "continued_growth" if growth else "complex_or_unresolved")
    strong = plateau or strong_decline
    pts["observed_peak"] = p == peak
    pts["within_peak_band"] = near
    pts["plateau_point"] = plateau_points & plateau
    pts["after_internal_peak"] = after
    pts["strong_near_peak"] = near & strong
    pts["strong_decline_point"] = lower & strong_decline
    pts["direct_evidence"] = pts.strong_near_peak | pts.strong_decline_point
    record.update(primary_class=label, evidence_grade="strong" if strong else "preliminary" if preliminary
                  else "insufficient" if not qualifies else "unresolved", strong=strong, plateau=plateau,
                  strong_decline=strong_decline, preliminary_decline=preliminary, internal_peak=internal,
                  endpoint_is_peak=bool(p[-1]==peak), endpoint_on_plateau=bool(pts.plateau_point.iloc[-1]),
                  P_peak=peak, peak_C=json_list(c[peaks]), peak_row_ids=json_list(ids[peaks]),
                  first_near_peak_C=c[np.flatnonzero(near)[0]], tail_drop=1-p[-1]/peak,
                  P_last=p[-1], C_first=c[0], C_last=c[-1], n_post_peak=int(after.sum()),
                  pre_peak_C=json_list(c[:first]), post_peak_C=json_list(c[after]),
                  qualifying_post_peak_rows=json_list(ids[lower]), n_evidence_rows=int(pts.direct_evidence.sum()),
                  evidence_row_ids=json_list(ids[pts.direct_evidence]), plateau_interval_count=len(intervals),
                  plateau_rows=json_list(ids[pts.plateau_point]))
    if intervals:
        start, end, ratio, slope, spread = max(intervals, key=lambda x:(x[1]-x[0],x[2],-x[0]))
        subset = p[start:end+1]
        record.update(plateau_C_first=c[start],plateau_C_last=c[end],plateau_span=ratio,
                      plateau_elasticity=slope,plateau_spread=spread,plateau_P_mean=subset.mean(),
                      plateau_P_median=np.median(subset),plateau_P_min=subset.min(),plateau_P_max=subset.max())
    return record, pts


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def frozen_predictions():
    """Use actual Candidate_L1; validate historical identity and exact frozen row predictions."""
    reg = json.loads((OLD/"07_final_fit/final_fit_registry.json").read_text())
    fid = next(x["fit_id"] for x in reg["bindings"] if x["role"]=="Candidate_L1")
    fit = next(x for x in reg["fits"] if x["fit_id"]==fid)
    folder = OLD/fit["relative_dir"]/"full_fit"
    model = folder/"model_pipeline.joblib"
    pipeline = None
    if model.exists():
        sys.path.insert(0,str(ROOT.parent))
        import joblib
        from step8.scripts.engine import _backend_packages
        _backend_packages()
        assert sha(model)==json.loads((folder/"training_manifest.json").read_text())["saved_pipeline_sha256"]
        pipeline = joblib.load(model)
    pred = []
    for split, prior_file in [
        ("development", "13_diagnostics/development_training_fit/Candidate_L1_training_predictions.parquet"),
        ("confirmatory","08_confirmatory/evaluated_predictions/Candidate_L1.parquet")]:
        prior = pd.read_parquet(OLD/prior_file)
        assert set(prior.fit_id)=={fid}
        assert prior.paper_row_id.is_unique
        prior = prior.set_index("paper_row_id")
        if pipeline is not None:
            manifest = json.loads((OLD/f"01_data/04_model_inputs/{split}/L1/data_manifest.json").read_text())
            xpath=OLD/manifest["x_path"]
            assert sha(xpath)==manifest["x_sha256"]
            X = pd.read_parquet(xpath)
            prior = prior.loc[X.paper_row_id].copy()
            yhat = pipeline.predict(X)
            if fit["target_strategy"]=="G-perGPU":
                yhat = yhat * X.x_hardware_num_gpus.to_numpy()
            np.testing.assert_allclose(yhat,prior.y_pred_total,rtol=1e-10,atol=1e-8)
            prior["L1_total_W"] = yhat
        else:
            prior["L1_total_W"] = prior.y_pred_total
        prior["prediction_scope"] = "in_sample_final" if split=="development" else "historical_confirmatory_final"
        prior["prediction_source"] = str(model.relative_to(OLD)) if pipeline is not None else prior_file
        pred.append(prior.reset_index()[["paper_row_id","L1_total_W","prediction_scope","prediction_source","fit_id"]])
    return pd.concat(pred,ignore_index=True)


def fill_summary(df):
    rows = []
    for value, block in sliced(df, ["split","gpu_model","model_id","task","C_band","scan_group_id"]):
        s = block.r_B.dropna()
        item = dict(dimension=value[0],value=value[1],rows=len(block),valid=len(s),groups=block.scan_group_id.nunique(),
                    minimum=s.min(),p05=s.quantile(.05),p25=s.quantile(.25),median=s.median(),
                    p75=s.quantile(.75),p95=s.quantile(.95),mean=s.mean(),maximum=s.max())
        for pct in [99,98,95,90,85]:
            item[f"below_{pct}_rows"]=int((s<pct/100).sum())
            item[f"below_{pct}_groups"]=block.loc[block.r_B<pct/100,"scan_group_id"].nunique()
        rows.append(item)
    return pd.DataFrame(rows)


def sliced(df, dimensions):
    yield ("all","all"),df
    for key in dimensions:
        for val,subset in df.groupby(key,observed=True,dropna=False):
            yield (key,val),subset


def coverage_summary(points):
    rows = []
    for (field,val),block in sliced(points,["split","gpu_model","num_gpus","model_id","task",
                                              "architecture","parallel_configuration"]):
        for label in ["all_groups","strong_group",*CLASSES,"strong_near_peak","plateau_point",
                      "strong_decline_point","direct_evidence","after_internal_peak"]:
            if label == "all_groups":
                sub = block
            elif label == "strong_group":
                sub = block[block.strong]
            elif label in CLASSES:
                sub = block[block.primary_class==label]
            else:
                sub = block[block[label]]
            row = dict(dimension=field,value=val,category=label)
            for unit,num,den in [("rows",len(sub),len(block)),("groups",sub.scan_group_id.nunique(),block.scan_group_id.nunique()),
                                 ("models",sub.model_id.nunique(),block.model_id.nunique())]:
                row.update({unit:num,f"total_{unit}":den,f"fraction_{unit}":num/den})
            rows.append(row)
    return pd.DataFrame(rows)


def save(name, table):
    table.to_csv(OUT/f"{name}.csv",index=False,encoding="utf-8-sig")


def sensitivity(stable):
    rows = []
    scenarios={"primary":{}, "power_03":{"t":.03},"power_10":{"t":.10},"points_2":{"count":2},
               "span_1.5":{"span":1.5},"elasticity_05":{"elasticity":.05},"elasticity_10":{"elasticity":.10}}
    for name, changes in scenarios.items():
        rules=PRIMARY|changes
        for gid,block in stable.groupby("scan_group_id"):
            record, pts = classify(block,**rules)
            rows.append(dict(scenario=name,**rules,scan_group_id=gid,split=block.split.iloc[0],
                             model_id=block.model_id.iloc[0],n_rows=len(block),**{k:record[k] for k in [
                                 "primary_class","strong","plateau","strong_decline","preliminary_decline"]},
                             direct_rows=int(pts.direct_evidence.sum())))
    table=pd.DataFrame(rows)
    save("sensitivity_group_evidence",table)
    result=[]
    for scope,block in [("all",table),*list(table.groupby("split"))]:
        for scenario,sub in block.groupby("scenario",sort=False):
            result.append(dict(population=scope,scenario=scenario,total_groups=len(sub),strong_groups=sub.strong.sum(),
                               strong_models=sub.loc[sub.strong,"model_id"].nunique(),total_models=sub.model_id.nunique(),
                               plateau_flags=sub.plateau.sum(),strong_decline_flags=sub.strong_decline.sum(),
                               preliminary_decline_flags=sub.preliminary_decline.sum(),strong_direct_rows=sub.direct_rows.sum(),
                               total_rows=sub.n_rows.sum()))
    return pd.DataFrame(result)


def main():
    stable = pd.read_parquet(ROOT/"01_data/stable_run_master.parquet").merge(
        frozen_predictions(),on="paper_row_id",validate="one_to_one",how="left")
    assert stable.L1_total_W.notna().all()
    stable = stable.sort_values(["scan_group_id","C"]).reset_index(drop=True)
    stable["parallel_configuration"] = stable[["tensor_parallel","data_parallel","expert_parallel"]].astype(str).agg("/".join,axis=1)
    stable["C_band"]=pd.cut(stable.C,[0,16,64,256,1024,np.inf],labels=["1–16","17–64","65–256","257–1024","1025+"])
    groups, all_pts, steps=[],[],[]
    for gid, group in stable.groupby("scan_group_id",sort=False):
        info=group.iloc[0][GROUP_INFO].to_dict()
        actual,pts=classify(group,**PRIMARY)
        predicted,_=classify(group,**PRIMARY,power="L1_total_W")
        for k in ["primary_class","plateau","strong_decline","preliminary_decline","strong","tail_drop","peak_C"]:
            actual[f"L1_{k}"]=predicted.get(k)
        groups.append(info|actual)
        for k in ["primary_class","strong","evidence_grade"]:
            pts[k]=actual[k]
        all_pts.append(group.join(pts))
        by_cap=[list(sub.itertuples(index=False)) for _,sub in group.groupby("C",sort=True)]
        from itertools import product
        for a,b in (pair for left,right in zip(by_cap,by_cap[1:]) for pair in product(left,right)):
            c0,c1,p0,p1,b0,b1=map(float,(a.C,b.C,a.P,b.P,a.B,b.B))
            good=np.isfinite([c0,c1,p0,p1]).all() and 0<c0<c1 and min(p0,p1)>0
            steps.append(info|dict(from_id=a.paper_row_id,to_id=b.paper_row_id,C_from=c0,C_to=c1,
                  P_from=p0,P_to=p1,B_from=b0,B_to=b1,delta_P=(p1-p0)/p0 if good else np.nan,
                  e_P=np.log(p1/p0)/np.log(c1/c0) if good else np.nan,s_B=(b1-b0)/(c1-c0) if good else np.nan,
                  Q_from=a.Q,Q_to=b.Q,ITL_ms_from=a.mean_itl_ms,ITL_ms_to=b.mean_itl_ms,
                  invalid_reason="" if good and np.isfinite([b0,b1]).all() else "invalid_for_one_or_more_metrics"))
    groups=pd.DataFrame(groups)
    repeat_sensitivity=[]
    for gid,sub in stable.groupby("scan_group_id"):
        repeated=sub.duplicated("C",keep=False)
        if not repeated.any():
            continue
        for method,singles in [("omit_all_repeat_C",sub[~repeated]),*[
            ("one_row_per_repeat_C",sub.loc[sorted(list(sub.index[~repeated])+list(combination))])
            for combination in product(*(list(v.index) for _,v in sub[repeated].groupby("C")))
        ]]:
            alt,_=classify(singles,**PRIMARY)
            repeat_sensitivity.append(dict(scan_group_id=gid,method=method,source_rows=json_list(sub.paper_row_id),
                     repeated_cap_rows=json_list(sub.loc[repeated,"paper_row_id"]),included_rows=json_list(singles.paper_row_id),
                     alternate_class=alt["primary_class"],strong=alt["strong"],n_rows=len(singles)))
    save("repeated_cap_sensitivity",pd.DataFrame(repeat_sensitivity))
    eligible=groups[groups.n_distinct_C>=RULES["minimum_distinct_C"]]
    raw_stats={"n_groups":len(eligible),"n_rows":int(eligible.n_rows.sum()),
               "endpoint_contains_observed_peak":int(eligible.endpoint_is_peak.sum()),
               "groups_with_unique_endpoint_power":int(eligible.tail_drop.notna().sum())}
    for pct in [1,3,5,10,20]:
        raw_stats[f"tail_drop_ge_{pct}_pct"]=int(eligible.tail_drop.ge(pct/100).sum())
    save("basic_scan_summary",pd.DataFrame([raw_stats]))
    points=pd.concat(all_pts).reset_index(drop=True)
    points=points[GROUP_INFO+["paper_row_id","parallel_configuration","C","B","r_B","P","p","Q",
         "output_throughput_tokens_per_sec","mean_itl_ms","avg_output_len","num_request_repeats","steady_state_duration_seconds",
         "C_band","L1_total_W","prediction_scope","prediction_source","fit_id","primary_class","strong","evidence_grade",
         "observed_peak","within_peak_band","plateau_point","after_internal_peak","strong_near_peak",
         "strong_decline_point","direct_evidence"]]
    groups["figure_path"]=groups.scan_group_id.map(lambda g:f"figures/task_A/{g}.png")
    save("scan_group_classification",groups)
    groups.to_parquet(OUT/"curve_features.parquet",index=False)
    save("adjacent_C_metrics",pd.DataFrame(steps))
    save("saturation_point_membership",points)
    save("coverage_summary",coverage_summary(points))
    save("sensitivity_summary",sensitivity(stable))
    save("fill_summary",fill_summary(stable))
    gen_figures(points,groups)


def gen_figures(points,groups):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import ScalarFormatter, MaxNLocator
    full=pd.read_parquet(ROOT/"01_data/run_master.parquet")
    excluded=full[~full.is_stable.astype(bool)].copy()
    assert len(excluded)==len(full)-len(points)
    cols=["scan_group_id","model_id","task","num_gpus","gpu_model","C","P","p","B","r_B","Q",
          "output_throughput_tokens_per_sec","mean_itl_ms","avg_output_len","num_request_repeats",
          "steady_state_duration_seconds","unstable_reason","results_path"]
    save("excluded_plot_points",excluded[cols])
    plt.rcParams.update({"axes.spines.top":False,"axes.spines.right":False,"font.size":9,
                         "axes.labelcolor":"#243f4b","text.color":"#193849","axes.titleweight":"bold"})
    measures=[("P","GPU total power (W)"),("B","Mean running sequences"),("r_B","Mean running / cap (%)"),
              ("Q","Request rate estimate (req/s)"),("output_throughput_tokens_per_sec","Output rate (tokens/s)"),
              ("mean_itl_ms","Mean inter-token latency (ms)")]
    stable_color="#086d78"
    by_id=groups.set_index("scan_group_id")
    fig_index=[]
    for gid,qall in full.groupby("scan_group_id",sort=False):
        block=points[points.scan_group_id==gid].sort_values("C")
        out=excluded[excluded.scan_group_id==gid].sort_values("C")
        if block.empty:
            info=qall.iloc[0].copy()
            info["primary_class"]="excluded only"
            info["split"]="outside frozen groups"
        else:
            info=by_id.loc[gid]
        fig,axs=plt.subplots(2,3,figsize=(12,6.45),sharex=True)
        fig.subplots_adjust(left=.077,right=.977,top=.76,bottom=.15,hspace=.48,wspace=.31)
        fig.suptitle(f"{info.model_id}  /  {info.task}",x=.077,y=.965,ha="left",fontsize=15,fontweight="bold")
        fig.text(.077,.897,f"{gid}   |   {int(info.num_gpus)} × {info.gpu_model}   |   TP/DP/EP {info.tensor_parallel}/{info.data_parallel}/{info.expert_parallel}   |   seed {info.seed}   |   {info.split}")
        fig.text(.077,.854,f"Measured classification: {info.primary_class.replace('_',' ')}   |   {len(block)} frozen points, {len(out)} excluded")
        for idx,(ax,(col,title)) in enumerate(zip(axs.flat,measures)):
            factor=100 if col=="r_B" else 1
            repeat=block.C.duplicated(keep=False)
            ax.plot(block.C,block[col].where(~repeat)*factor,color=stable_color,marker="o",ms=4,lw=1.35,label="Frozen measurement")
            ax.scatter(block.loc[repeat,"C"],block.loc[repeat,col]*factor,color=stable_color,s=16)
            for reason,ex in out.groupby("unstable_reason",dropna=False):
                marker="s" if "short" in str(reason).lower() else "^" if "cascade" in str(reason).lower() else "o"
                ax.scatter(ex.C,ex[col]*factor,marker=marker,s=40,facecolors="none",edgecolors="#897258",lw=1.15,zorder=3)
            if col=="P" and len(block):
                ax.plot(block.C,block.L1_total_W,color="#b65931",ls="--",marker=".",lw=1.2,label="Frozen L1 prediction")
                pk=block[block.observed_peak]
                ax.scatter(pk.C,pk.P,marker="*",s=85,color="#103f46",zorder=4)
            if col=="r_B":
                for v in [85,95,100]:
                    ax.axhline(v,color="#969b9c",linestyle=":",lw=.75)
            ax.set_title(title,fontsize=10,loc="left",pad=6)
            ax.set_xscale("log",base=2)
            cvals=sorted(set(qall.C))
            tickvals=cvals if len(cvals)<=5 else [cvals[i] for i in np.linspace(0,len(cvals)-1,5,dtype=int)]
            ax.set_xticks(tickvals)
            ax.xaxis.set_major_formatter(ScalarFormatter())
            ax.yaxis.set_major_locator(MaxNLocator(nbins=5))
            ax.grid(axis="y",alpha=.22)
            if idx>=3: ax.set_xlabel("Concurrency cap C (log scale)")
        scope=block.prediction_scope.iloc[0] if len(block) else "none"
        fig.text(.077,.043,f"Solid •  frozen measurements    |    Open markers  excluded observations    |    Star  measured peak    |    Dashed  Candidate L1 ({scope})",fontsize=8)
        fig.savefig(FIG/f"{gid}.png",dpi=125)
        plt.close(fig)
        fig_index.append(dict(scan_group_id=gid,model_id=info.model_id,task=info.task,gpu_model=info.gpu_model,
                              num_gpus=info.num_gpus,split=info.split,tensor_parallel=info.tensor_parallel,
                              data_parallel=info.data_parallel,expert_parallel=info.expert_parallel,seed=info.seed,
                              n_frozen=len(block),n_excluded=len(out),classification=info.primary_class,
                              figure=f"figures/task_A/{gid}.png"))
    save("figure_index",pd.DataFrame(fig_index))
    summ=pd.read_csv(OUT/"coverage_summary.csv")
    fig,ax=plt.subplots(figsize=(8,4.4))
    h=.25
    for j,(d,v,color) in enumerate([("all","all","#12616e"),("split","development","#7ca9b4"),
                                    ("split","confirmatory","#cb8f62")]):
        data=summ[(summ.dimension==d)&(summ.value==v)].set_index("category").loc[CLASSES]
        ax.barh(np.arange(len(data))+(j-1)*h,data.fraction_groups*100,h,label=f"{v} (n={data.total_groups.iloc[0]} groups)",color=color)
    ax.set_yticks(np.arange(len(CLASSES)),labels=[s.replace("_"," ") for s in CLASSES]); ax.invert_yaxis()
    ax.set_xlabel("Share of scan groups (%)"); ax.set_title("Power shape in the observed concurrency range",loc="left")
    ax.legend(fontsize=8); fig.tight_layout(); fig.savefig(FIG/"coverage_by_split.png",dpi=155); plt.close(fig)


if __name__=="__main__":
    main()
