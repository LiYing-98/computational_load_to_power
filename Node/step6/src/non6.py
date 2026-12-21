"""Node_step6 historical diagnostics only. No power model is (re)trained here.

Only the measured aggregate tables and fixed, held-out predictions from the
5.2 delivery are admitted. Nothing obtains planning or calibration rights.
"""
from __future__ import annotations

import csv
from fractions import Fraction as F
from hashlib import sha256
from itertools import combinations, pairwise, product
from math import ceil, fsum, isclose, isfinite, log2, sqrt
from pathlib import Path
from statistics import fmean, median
from tempfile import TemporaryDirectory


STAGE = Path(__file__).resolve().parents[1]
S5 = STAGE.parent / "step5"
MANIFEST = "reproducibility/public_manifest.csv"
MANIFEST_SHA = "e3d7c732b4a1310e702e0df71de82eb9353ebcb7fa0db618109055eb5c43fb0a"
SOURCES = {
    MANIFEST: ("path", "5.2 冻结摘要逐件核验"),
    "evidence/bw_hosts.csv": ("host_id", "同一双卡服务器核验"),
    "evidence/bw_deployments.csv": ("deployment_id", "两套部署与参与卡身份核对"),
    "evidence/bw_windows.csv": ("window_id", "原报整数均值、显示精度及 IPMI 边界，核验留出"),
    "evidence/bw_pairs.csv": ("pair_id", "相邻双端及回降对照"),
    "revision/blackwell/folds.csv": ("model+test", "同部署留出预测，核对留出及作整机压力实验"),
    "orfeo/windows.csv": ("window_id", "仅 O5P，论文同分母条件反演"),
    "orfeo/pairs.csv": ("pair_id", "两父均 O5P 的部署变化对照"),
    "revision/orfeo/rounding/inputs.csv": ("window_id", "原表 VI 强度、速率及显示半单位"),
    "revision/orfeo/rounding/points.csv": ("window_id+assumption+component", "核验两种取整解释的点界"),
    "revision/orfeo/rounding/differences.csv": ("from_key+to_key+assumption+component", "核验两个端点的差界"),
}
GROUPS = ("BWQ", "BWG", "pooled")
ALPHAS = (0, 0.03, 0.05, 0.10)
TAUS = (0.03, 0.05, 0.10)
MODELS = ("B_mean", "CR_mean", "B_median", "CR_median", "B_linear", "CR_linear",
          "B_log", "CR_log", "Clog_Rmean", "Cmean_Rlog")
X = dict(info_mode="X", formal=False)


def require(ok, context):
    if not ok:
        raise ValueError(f"非 GPU 回查失败 {context}")


def close(a, b, context):
    require(isclose(float(a), float(b), abs_tol=1e-7, rel_tol=1e-12), (context, a, b))


def by(rows, *keys):
    def key(x):
        return x[keys[0]] if len(keys) == 1 else tuple(x[k] for k in keys)
    d = {key(row): row for row in rows}
    require(len(d) == len(rows) and all(all(x[k] != "" for k in keys) for x in rows), keys)
    return d


def inputs():
    def read(name):
        with (S5 / name).open(encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))
    require(sha256((S5 / MANIFEST).read_bytes()).hexdigest() == MANIFEST_SHA, MANIFEST)
    manifest = by(read(MANIFEST), "path")
    data, sources = {}, []
    for path, (key, use) in SOURCES.items():
        if path != MANIFEST:
            require(sha256((S5 / path).read_bytes()).hexdigest() == manifest[path]["sha256"], path)
            data[path] = read(path)
        sources.append(dict(path="Node/step5/" + path, key=key, use=use, enters_prediction=False))
    return data, sources


def endpoint_data(data):
    hosts = by(data["evidence/bw_hosts.csv"], "host_id")
    deployments = by(data["evidence/bw_deployments.csv"], "deployment_id")
    W = by(data["evidence/bw_windows.csv"], "window_id")
    pairs = by(data["evidence/bw_pairs.csv"], "pair_id")
    require(len(W) == 10 and len(hosts) == 1 and set(deployments) == set(GROUPS[:2]), "S02支持")
    for i, x in W.items():
        d = deployments[x["deployment_id"]]
        h = hosts[x["host_id"]]
        require(x["source_id"] == h["source_id"] == "S02" and i.startswith("S02_v2_")
                and d["host_id"] == h["host_id"] and d["model"] == x["model"]
                and x["installed_gpus"] == d["installed_gpus"] == h["installed_gpus"] == "2"
                and d["active_gpus"] == x["active_gpus"] and h["installed_sockets"] == "2"
                and x["boundary"] == "BMC_IPMI" and x["state"] == "S2" and x["unit"] == "W/台"
                and x["eligible_B"] == x["eligible_R"] == "False" and x["evidence_grade"] == "published_rounded_mean"
                and int(x["reported_windows"]) * int(x["individual_window_s"]) == int(x["nominal_total_s"]), i)
        require(x["level"] == x["plan_req_s"] and not x.get("mask_NG") and not x.get("mask_NGC"), i)
        for k, half in zip("NGCBR", (0.5, 0.5, 0.5, 1, 1.5)):
            x[k] = int(x[k + "_W"])
            close(x[k + "_lo_W"], x[k] - half, i)
            close(x[k + "_hi_W"], x[k] + half, i)
        require(x["N"] - x["G"] == x["B"] == x["C"] + x["R"], i)
    expected = set()
    for dep in GROUPS[:2]:
        z = sorted((w for w in W.values() if w["deployment_id"] == dep), key=lambda w: int(w["level"]))
        require([int(t["level"]) for t in z] == [1, 2, 4, 8, 16], dep)
        expected.update(pairwise(t["window_id"] for t in z))
    actual = by(list(pairs.values()), "from_window", "to_window")
    require(set(actual) == expected, "S02同部署低到高邻档")
    endpoints = []
    for key, p in pairs.items():
        a, b = W[p["from_window"]], W[p["to_window"]]
        require(p["observed_event"] == "False" and all(a[k] == b[k] == p[k] for k in
                ("deployment_id", "model", "host_id", "boundary", "source_id", "family_id", "active_gpus", "installed_gpus")), key)
        require((a["level"], b["level"]) == (p["from_rate"], p["to_rate"]), key)
        for k in "NGCBR":
            close(b[k] - a[k], p["delta" + k + "_W"], (key, k))
        for k in "BR":
            close(p["cut" + k + "_W"], a[k] - b[k], (key, k))
            close(p["reverse_cut" + k + "_W"], b[k] - a[k], (key, k))
        for direction, u, v in (("forward", a, b), ("reverse", b, a)):
            r = dict(pair_id=key, direction=direction, deployment=p["deployment_id"], model=p["model"],
                     from_window=u["window_id"], to_window=v["window_id"], from_rate=u["level"], to_rate=v["level"],
                     source_id=p["source_id"], boundary=p["boundary"], observed_event=False, delay_s=None,
                     guaranteed_cut_W=None, transition_Wh=None, **X)
            for k in "NGCBR":
                r["from_" + k + "_W"] = u[k]
                r["to_" + k + "_W"] = v[k]
                r["delta" + k + "_W"] = v[k] - u[k]
                r["cut" + k + "_W"] = u[k] - v[k]
            r.update(cut_W=r["cutN_W"], delta_W=r["deltaN_W"], cut_lo_W=r["cutN_W"]-1, cut_hi_W=r["cutN_W"]+1)
            require(r["cut_W"] == r["cutG_W"] + r["cutB_W"], key)
            endpoints.append(r)
    return W, pairs, endpoints


def budget(rows, alpha, tau, robust=False):
    """Exact intersection for all admissible GPU errors and optional rounded means.

    For each admissible (N,G), lower = (N-G)+aG-tN and upper = (N-G)-aG+tN.
    Max lower <= min upper iff every lower i <= every upper j. All halfplanes
    are affine, so testing the rectangle vertices is exact. The same b must
    work for *all* realizations, hence i,j may be different corners of one row.
    """
    a, t = F(str(alpha)), F(str(tau))
    vs = []
    for w in rows:
        n0, g0 = F(str(w["N"])), F(str(w["G"]))
        diag = [(n0, g0)]
        if robust:
            diag = product((F(w["N_lo_W"]), F(w["N_hi_W"])), (F(w["G_lo_W"]), F(w["G_hi_W"])))
        for n, g in diag:
            require(n >= g > 0, w["window_id"])
            vs.append((n, g, n-g, w["window_id"]))
    def lower(x, t=t): return x[2] + a*x[1] - t*x[0]
    def upper(x, t=t): return x[2] - a*x[1] + t*x[0]
    def t_req(l, u): return (l[2] - u[2] + a*(l[1] + u[1])) / (l[0] + u[0])
    def a_cap(l, u): return (t*(l[0] + u[0]) - (l[2] - u[2])) / (l[1] + u[1])
    # N-G >= 0, so including i=j also enforces nonnegative w and upper.
    low = max(F(0), max(map(lower, vs)))
    high = min(map(upper, vs))
    tau0 = max(t_req(l, u) for l, u in product(vs, repeat=2))
    alpha0 = min(a_cap(l, u) for l, u in product(vs, repeat=2))
    opt_b = max(lower(x, tau0) for x in vs)
    require(opt_b == min(upper(x, tau0) for x in vs) and opt_b >= 0, "minimax")
    require((t >= tau0) == (low <= high) == (a <= alpha0), "双向阈值")
    def keys(fn):
        return "|".join(sorted({x[3] for x in vs if fn(x)}))
    neg = keys(lambda x: t*x[0] < a*x[1])
    return dict(L_W=float(low), U_W=float(high), feasible=low<=high, gap_W=float(max(0, low-high)),
                L_keys=keys(lambda x: lower(x) == low) or "b>=0", U_keys=keys(lambda x: upper(x) == high),
                negative_budget_keys=neg, reason="某档 GPU 误差已超全部预算" if neg else
                ("各档区间不相交" if low > high else "交集非空"),
                min_tau=float(tau0), minimax_B_W=float(opt_b),
                min_tau_L_keys=keys(lambda x: lower(x, tau0) == opt_b), min_tau_U_keys=keys(lambda x: upper(x, tau0) == opt_b),
                alpha_cap=float(alpha0) if alpha0 >= 0 else None, feasible_at_alpha_zero=alpha0>=0)


def budgets(windows):
    rows = []
    for group in GROUPS:
        z = [x for x in windows.values() if group == "pooled" or x["deployment_id"] == group]
        for a, t in product(ALPHAS, TAUS):
            r = budget(z, a, t)
            robust = budget(z, a, t, True)
            require(r["L_W"] <= robust["L_W"] and r["U_W"] >= robust["U_W"] and r["min_tau"] <= robust["min_tau"], group)
            rows.append(dict(group=group, alpha=a, tau=t, n_points=len(z), **r,
                             **{"robust_"+k:v for k,v in robust.items()}, **X))
    return rows


def estimator(component, method, train, held):
    """Audit one frozen prediction using its original interpolation weights only."""
    raw = [r[component] for r in train]
    if method in ("mean", "median"):
        return 0.0 if len(held) == 2 else float((fmean if method == "mean" else median)(raw))
    require(method in ("linear", "log"), method)
    def x(r):
        level = float(r["level"])
        return log2(level) if method == "log" else level
    tr = list(map(x,train))
    mid = fmean(tr)
    ss = fsum((z-mid)**2 for z in tr)
    def apply(t):
        weights = [1/len(tr) + (z-mid)*(x(t)-mid)/ss for z in tr]
        return fsum(b*w for b,w in zip(raw,weights))
    return apply(held[-1]) - (apply(held[0]) if len(held)==2 else 0.0)


def holdouts(data, windows, pairs):
    folds = data["revision/blackwell/folds.csv"]
    index = by(folds, "model", "test")
    require(set(index) == set(product(MODELS, set(windows)|set(pairs))), "180 条原留出")
    rows = []
    for f in folds:
        k, m = f["test"], f["model"]
        direct = f["route"] == "direct"
        joint = f["holdout"] == "adjacent"
        train_ids = f["train"].split()
        targets = [pairs[k][s+"_window"] for s in ("from", "to")] if joint else [k]
        own = {i for i,x in windows.items() if x["deployment_id"]==f["deployment"]}
        require(set(targets) <= own and set(train_ids)==own-set(targets)
                and len(train_ids)+len(targets)==len(own)==5, (m,k,"train"))
        train = [windows[y] for y in train_ids]
        held = [windows[y] for y in targets]
        require({r["block_id"] for r in train}.isdisjoint({r["block_id"] for r in held}), k)
        require(sum(int(r["nominal_total_s"]) for r in train)==int(f["nominal_s"]), k)
        x = [int(r["level"]) for r in train]
        within = all(min(x)<int(t["level"])<max(x) for t in held)
        require(f["region"] == ("interpolate" if within else "extrapolate"), k)
        require((direct and m.startswith("B_")) or (f["route"]=="split" and m.startswith("C")), m)
        ref = index["B_mean",k]
        require(all(ref[z]==f[z] for z in ["holdout","nominal_s","region","deployment"])
                and set(train_ids)==set(ref["train"].split()), "不同支持")
        def truth(c):
            return held[-1][c] - (held[0][c] if joint else 0)
        observed, pred, e = map(float,(f["observed_W"], f["predicted_W"], f["error_W"]))
        close(observed,truth("B"),k)
        close(e,pred-observed,k)
        close(abs(e),f["abs_error_W"],k)
        r = dict(model=m, test=k, deployment=f["deployment"], holdout=f["holdout"], region=f["region"],
                 train=f["train"], n_train_means=len(train), n_train_segments=sum(int(row["reported_windows"]) for row in train),
                 nominal_s=int(f["nominal_s"]), channels="N G" if direct else "N G C", route=f["route"],
                 from_window=targets[0] if joint else None, to_window=targets[-1], observed_B_W=observed, predicted_B_W=pred,
                 eB_W=e, g_given_W=truth("G"), observed_N_W=truth("N"), center_W=truth("G")+pred,
                 eN_at_given_G_W=truth("G")+pred-truth("N"), cut_error_at_given_G_W=-e if joint else None,
                 abs_error_W=abs(e), eB_sq_W2=e*e, **X)
        close(e,r["eN_at_given_G_W"],k)
        if direct:
            close(estimator("B",m.split("_")[1],train,held),pred,(k,m,"B"))
            require(not any(f[z] for z in ("pred_C_W", "pred_R_W", "eC_W", "eR_W", "cross_W2")), m)
        else:
            methods = [m.split("_")[1]] * 2 if m.startswith("CR_") else [z[1:] for z in m.split("_")]
            pc, pr, ec, er, cross = map(float,(f["pred_C_W"],f["pred_R_W"],f["eC_W"],f["eR_W"],f["cross_W2"]))
            close(pc,estimator("C",methods[0],train,held),(k,m,"C"))
            close(pr,estimator("R",methods[1],train,held),(k,m,"R"))
            close(pred,pc+pr,k)
            close(ec,pc-truth("C"),k)
            close(er,pr-truth("R"),k)
            close(e,ec+er,k)
            close(cross,2*ec*er,k)
            close(e*e,ec*ec+er*er+cross,k)
            if methods[0]==methods[1] and methods[0]!="median":
                close(pred,index["B_"+methods[0],k]["predicted_W"],"等价线性映射")
            r.update(pred_C_W=pc, pred_R_W=pr, eC_W=ec, eR_W=er, eC_sq_W2=ec*ec, eR_sq_W2=er*er,
                     cross_W2=cross, interaction="zero" if min(abs(ec),abs(er))<1e-10 else
                     "cancel" if ec*er<0 else "reinforce")
        rows.append(r)
    return rows


def sign_class(lo, hi, truth):
    require(lo<=hi, "区间方向")
    if truth==0:
        return "zero_truth"
    if lo<=0<=hi:
        return "uncertain"
    return "hit" if truth*lo>0 and truth*hi>0 else "opposite"


def pressure(folds, windows):
    rows=[]
    for f, a in product(folds,ALPHAS):
        r = {k:f[k] for k in ("model","test","deployment","holdout","region","n_train_means","channels",
                              "nominal_s","g_given_W","observed_N_W","center_W","eB_W","info_mode","formal")}
        r.update(alpha=a, tau=0.05)
        if f["holdout"]=="level":
            g,n = f["g_given_W"],f["observed_N_W"]
            bound = abs(f["eB_W"]) + a*g
            r.update(worst_abs_W=bound, worst_share=bound/n, within_5pct=bound<=.05*n+1e-9)
        else:
            ga,gb=[windows[f[side+"_window"]]["G"] for side in ("from","to")]
            for label,base in (("free",ga+gb),("common",abs(gb-ga))):
                lo,hi=(f["center_W"]+s*a*base for s in (-1,1))
                outcome=sign_class(lo,hi,f["observed_N_W"])
                for key,val in (("lo_W",lo),("hi_W",hi),("sign_ok",outcome=="hit"),("class",outcome),
                                ("worst_abs_W",abs(f["eB_W"])+a*base)):
                    r[label+"_"+key]=val
        rows.append(r)
    return rows


def error_summary(rows, prefix):
    """Equal weight within a group. Published means have identical nominal duration."""
    e=[x["eB_W"] for x in rows]
    err=sorted(abs(x) for x in e)
    mse=fmean(x*x for x in e)
    v=dict(mae_W=fmean(err),bias_W=fmean(e),P90_W=err[ceil(.90*len(err))-1],max_W=max(err),mse_W2=mse,
           rmse_W=sqrt(mse), worst_key=max(rows,key=lambda r:r["abs_error_W"])["test"])
    if rows[0]["route"]=="split":
        v.update(C_mse_W2=fmean(x["eC_sq_W2"] for x in rows), R_mse_W2=fmean(x["eR_sq_W2"] for x in rows),
                 cross_W2=fmean(x["cross_W2"] for x in rows), cancel=sum(x["interaction"]=="cancel" for x in rows),
                 reinforce=sum(x["interaction"]=="reinforce" for x in rows))
        close(mse,v["C_mse_W2"]+v["R_mse_W2"]+v["cross_W2"],prefix)
    return {prefix+"_"+k:y for k,y in v.items()}


def summaries(folds, scores):
    si=by(scores, "model","test","alpha")
    summary=[]
    contrasts=[]
    for group in GROUPS:
        for region in ("all","interpolate","extrapolate"):
            z=[x for x in folds if (group=="pooled" or x["deployment"]==group) and
               (region=="all" or x["region"]==region)]
            for m,a in product(MODELS, ALPHAS):
                level=[x for x in z if x["model"]==m and x["holdout"]=="level"]
                adj=[x for x in z if x["model"]==m and x["holdout"]=="adjacent"]
                l=[si[m,w["test"],a] for w in level]
                h=[si[m,w["test"],a] for w in adj]
                r=dict(model=m,group=group,region=region,alpha=a,channels=l[0]["channels"],n_level=len(l),
                       n_adj=len(h),run_pass_count=sum(x["within_5pct"] for x in l),
                       run_worst_mean_W=fmean(x["worst_abs_W"] for x in l),
                       run_worst_max_share=max(x["worst_share"] for x in l),**X)
                r.update(error_summary(level,"run"),**error_summary(adj,"change"))
                for policy in ("free","common"):
                    for outcome in ("hit","opposite","uncertain","zero_truth"):
                        r[policy+"_"+("sign_hits" if outcome=="hit" else outcome)] = sum(x[policy+"_class"]==outcome for x in h)
                    r[policy+"_worst_mean_W"]=fmean(x[policy+"_worst_abs_W"] for x in h)
                summary.append(r)
            if region!="all":
                continue
            # Same held-out keys, same calibration rows, same GPU error budget.
            for baseline,alt in combinations(MODELS,2):
                for a in ALPHAS:
                    r=dict(group=group,baseline=baseline,alternative=alt,alpha=a,
                           more_C_channels=int(alt.startswith("C"))-int(baseline.startswith("C")),**X)
                    for kind,prefix in (("level","run"),("adjacent","change")):
                        keys=sorted(x["test"] for x in z if x["model"]==baseline and x["holdout"]==kind)
                        pairs=[(si[baseline,k,a],si[alt,k,a]) for k in keys]
                        delta=[abs(y["eB_W"])-abs(x["eB_W"]) for x,y in pairs]
                        r.update({prefix+"_n":len(keys),prefix+"_mae_diff_W":fmean(delta),
                                  prefix+"_better":sum(e<-1e-9 for e in delta),
                                  prefix+"_worse":sum(e>1e-9 for e in delta),
                                  prefix+"_tie":sum(abs(e)<=1e-9 for e in delta)})
                        for p in (["within_5pct"] if kind=="level" else ["free_sign_ok","common_sign_ok"]):
                            r[p+"_gain"]=sum(int(y[p])-int(x[p]) for x,y in pairs)
                    contrasts.append(r)
    return summary,contrasts


def inverted(t, dt, e, de):
    """W = 3.6 * tokens/s * Wh/1000 tokens. One T for each linear combination."""
    corners=[3.6*u*v for u,v in product((t-dt,t+dt),(e-de,e+de))]
    return (3.6*t*e, min(corners), max(corners))


def diff_triplet(a,b):
    return b[0]-a[0], b[1]-a[2], b[2]-a[1]


def store_triple(row, name, triple):
    for suffix,value in zip(("_W","_lo_W","_hi_W"), triple):
        row[name+suffix]=value


def audit_triple(actual, row, fields, context):
    for x,k in zip(actual,fields):
        close(x,row[k],(context,k))


def orfeo(data):
    q=by([w for w in data["orfeo/windows.csv"] if w["source_id"]=="O5P"], "window_id")
    z=by(data["revision/orfeo/rounding/inputs.csv"],"window_id")
    raw=by(data["revision/orfeo/rounding/points.csv"],"window_id","assumption","component")
    delta=by(data["revision/orfeo/rounding/differences.csv"],"from_key","to_key","assumption","component")
    po=by(data["orfeo/pairs.csv"], "pair_id")
    require(len(q)==8 and set(q)==set(z) and len(po)==5 and len(raw)==32 and len(delta)==20,"O5P")
    points,costs,triples=[],[],{}
    variants=[("subtract","B","B"),("subtract","R","R"),("Other","B","CplusOther"),("Other","R","Other")]
    for k,u in z.items():
        w=q[k]
        t,dt,de,di,n,a,j,c,o=[float(u[x]) for x in ("output_tok_s","T_half_unit","E_half_unit","idle_half_unit","N_Wh",
                                                      "G_act_Wh","G_inactive_Wh","CPU_Wh","R_Wh")]
        inactive=int(u["inactive"])
        require(w["model"]==u["model"] and w["run_id"]==u["table_row"] and w["boundary"]=="IPMI_table"
                and w["active_gpus"]==u["active"] and int(w["installed_gpus"])==inactive+int(u["active"])==8
                and w["eligible_B"]==w["eligible_R"]=="False" and u["unit"]=="Wh/千生成词元"
                and u["T_unit"]=="生成词元/秒" and w["evidence_grade"]=="conditional_inversion",k)
        close(t,w["completed_tok_s"],k)
        require(di==(de if inactive else 0) and dt==de==.005 and (inactive or j==0)
                and u["structural_zero"]==str(not inactive),k)
        # For the error ΔGactive−ΔN, combine A−N first. This avoids
        # duplicating the common throughput or the same rounded Gactive.
        basis={"Gactive":(a,de),"Ginact":(j,di),"N":(n,de),"C":(c,de),"G":(a+j,de+di),
               "B":(n-a-j,2*de+di),"R":(n-a-j-c,3*de+di),"Other":(o,de),
               "CplusOther":(c+o,2*de),"active_minus_N":(a-n,2*de)}
        ts={fld:inverted(t,dt,e,d) for fld,(e,d) in basis.items()}
        triples[k]=ts
        point=dict(window_id=k,host_id=w["host_id"],source_id=w["source_id"],model=w["model"],
                   table_row=u["table_row"],boundary=w["boundary"],active=int(u["active"]),inactive=inactive,
                   output_tok_s=t,kind="conditional_inversion", **X)
        for fld,tr in ts.items():
            if fld not in ("CplusOther","active_minus_N"):
                audit_triple(tr,w,[fld+"_W",fld+"_lo",fld+"_hi"],k)
            if fld!="active_minus_N":
                store_triple(point,fld,tr)
        for assumption,quantity,fld in variants:
            audit_triple(ts[fld],raw[k,assumption,quantity],("W","lo_W","hi_W"),(k,fld))
        close(point["N_W"],point["Gactive_W"]+point["Ginact_W"]+point["B_W"],k)
        # Conditional error if an active-group estimate is used in place of all cards.
        # In ratios the common T cancels exactly.
        point.update(omitted_idle_W=point["Ginact_W"], omission_error_W=-point["Ginact_W"],
                     omission_error_lo_W=-point["Ginact_hi_W"], omission_error_hi_W=-point["Ginact_lo_W"],
                     omission_share=j/n, omission_share_lo=(j-di)/(n+de), omission_share_hi=(j+di)/(n-de),
                     omission_share_G=j/(a+j))
        points.append(point)
    for pair,p in po.items():
        ka,kb=p["from_window"],p["to_window"]
        a,b=q[ka],q[kb]
        require(p["observed_event"]=="False" and p["contrast"]=="card_deployment"
                and a["active_gpus"]==p["from_cards"] and b["active_gpus"]==p["to_cards"]
                and int(p["from_cards"])<int(p["to_cards"])
                and all(a[k]==b[k]==p[k] for k in ("host_id","model"))
                and a["deployment_id"]!=b["deployment_id"], pair)
        r=dict(pair_id=pair,from_window=ka,to_window=kb,model=p["model"],source_id="O5P",host_id=p["host_id"],
               from_cards=p["from_cards"],to_cards=p["to_cards"],kind="deployment_contrast",observed_event=False,**X)
        changes={k:diff_triplet(v,triples[kb][k]) for k,v in triples[ka].items()}
        for fld,tr in changes.items():
            label={"Gactive":"dActive","Ginact":"dIdle","active_minus_N":"active_only_error"}.get(fld,"d"+fld)
            store_triple(r,label,tr)
            if fld in ("N","G","B","C","R"):
                audit_triple(tr,p,["delta"+fld+"_W",fld+"_lo",fld+"_hi"],pair)
        for assumption,quantity,fld in variants:
            audit_triple(changes[fld],delta[ka,kb,assumption,quantity],("delta_W","lo_W","hi_W"),(pair,fld))
        close(r["dN_W"],fsum([r["dActive_W"],r["dIdle_W"],r["dB_W"]]),pair)
        close(r["active_only_error_W"],r["dActive_W"]-r["dN_W"],pair)
        r.update(missing_idle_error_W=-r["dIdle_W"], missing_idle_error_lo_W=-r["dIdle_hi_W"],
                 missing_idle_error_hi_W=-r["dIdle_lo_W"],interval_includes_zero=r["dB_lo_W"]<=0<=r["dB_hi_W"])
        costs.append(r)
    return points,costs


def results(data):
    windows,pairs,ends=endpoint_data(data)
    fixed=budgets(windows)
    folds=holdouts(data,windows,pairs)
    scores=pressure(folds,windows)
    summary,contrasts=summaries(folds,scores)
    points,costs=orfeo(data)
    tables={
        "fixed_B":(fixed,36,("group","alpha","tau")),
        "bw_holdouts":(folds,180,("model","test")),
        "bw_stress":(scores,720,("model","test","alpha")),
        "bw_summary":(summary,360,("model","group","region","alpha")),
        "bw_contrasts":(contrasts,540,("baseline","alternative","group","alpha")),
        "orfeo_points":(points,8,("window_id",)),
        "orfeo_cost":(costs,5,("pair_id",)),
        "endpoints":(ends,16,("pair_id","direction")),
    }
    for name,(rows,n,keys) in tables.items():
        require(len(rows)==n and len(by(rows,*keys))==n,name)
        require(all(isfinite(v) for x in rows for v in x.values() if isinstance(v,float)),name)
    return {k:a[0] for k,a in tables.items()}


def write_csv(path, rows):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("w",encoding="utf-8-sig",newline="") as file:
        fields=list(dict.fromkeys(k for r in rows for k in r))
        wr=csv.DictWriter(file,fieldnames=fields,lineterminator="\n")
        wr.writeheader()
        wr.writerows(rows)

def dictionary(tables):
    """All columns in this module. A shared name has the same calculation or a qualified definition."""
    d={}
    def put(keys, unit, text, missing="不适用或无对应记录"):
        for k in keys.split():
            require(k not in d,k)
            d[k]=(unit,text,missing)
    put("info_mode","类别","X 为已使用观测标签的回查或条件压力试算")
    put("formal","布尔","正式授权，本组始终为 False")
    put("model","键","bw_* 表为原留出方法，其他表为原部署 LLM 名称")
    put("group","键","BWQ、BWG 或 pooled。可行域 pooled 共用同一个 b，误差表 pooled 汇总两部署各自原留出")
    put("alpha","比例","GPU 组绝对误差上限与原报 G 之比，压力情景")
    put("tau","比例","最大允许整机绝差占原报 N 的比例")
    put("n_points","档","参与同一常量约束的原报档位数")
    for prefix,t in (("","原报中心值下，"),("robust_","覆盖每个 N、G 显示舍入矩形的全部顶点时，")):
        for side,expr in (("L","max(0,max(B−τN+αG))"),("U","min(B+τN−αG)")):
            put(prefix+side+"_W","W",t+expr+"，不可行时保留原交叉值")
            put(prefix+side+"_keys","键",t+"确定 "+side+" 的原始窗口键，以 | 分隔")
            put(prefix+"min_tau_"+side+"_keys","键",t+"最小 τ 时决定 "+side+" 的窗口键")
        put(prefix+"feasible","布尔",t+"L≤U")
        put(prefix+"gap_W","W",t+"max(0,L−U)，缺口非可选宽度")
        put(prefix+"negative_budget_keys","键",t+"τN<αG 的换档窗口","没有负预算")
        put(prefix+"reason","文本",t+"可行、单档已超预算或跨档不兼容")
        put(prefix+"min_tau","比例",t+"全体 (i,j) 上 (Bᵢ−Bⱼ+α(Gᵢ+Gⱼ))/(Nᵢ+Nⱼ) 的最大值")
        put(prefix+"minimax_B_W","W",t+"最小 τ 的交点，事后诊断")
        put(prefix+"alpha_cap","比例",t+"全体 (i,j) 上 (τ(Nᵢ+Nⱼ)−Bᵢ+Bⱼ)/(Gᵢ+Gⱼ) 的最小值","即使 α=0 也不可行")
        put(prefix+"feasible_at_alpha_zero","布尔",t+"将 α 设为零时是否存在固定可行值")
    put("test","键","留出单窗键或相邻双端对照键")
    put("deployment","键","BWQ 或 BWG，均为主机 BW")
    put("holdout","类别","level 为留一档的绝对值，adjacent 为留两相邻档的终点减起点差")
    put("region","类别","内插、至少一端外推、或 all 汇总")
    put("train","键","回查用原始标定档键，空格分隔，已排除留出端点")
    put("n_train_means","档","用于同一留出的原报标定均值个数")
    put("n_train_segments","段","原报标定均值背后的名义测量段总数")
    put("nominal_s","s","标定各段名义总时长，非核实有效秒")
    put("channels","域","直接法需 N、G，分项法另需全部 CPU 封装 C")
    put("route","类别","direct 或 split")
    put("from_window to_window","键","原报起点、末点，留一档以末点标识")
    put("observed_B_W","W","原报 N−G 的水平或变化")
    put("predicted_B_W","W","原 folds 直接 B 或预测 C 加预测 R，水平或变化")
    put("g_given_W","W","已知原报 G 或其变化，只作条件对照")
    put("observed_N_W","W","原报整机水平或变化")
    put("center_W","W","原报 G 叠加留出预测 B 的水平或变化中心")
    put("eB_W eC_W eR_W","W","留出分项估计减相应原报分项，adjacent 先做差","该路线未分解此项")
    put("pred_C_W pred_R_W","W","留出分项 C、R 或其变化，沿用原留出结果","直接 B 无分项")
    put("eN_at_given_G_W","W","给定原报 G 时的整机条件误差，与 eB 相同")
    put("cut_error_at_given_G_W","W","给定原报 ΔG 时的削减误差，等于 −eΔB","仅适用双端")
    put("abs_error_W","W","条件误差绝对值")
    put("eB_sq_W2 eC_sq_W2 eR_sq_W2","W²","相应分项留出误差平方")
    put("cross_W2","W²","2 eC eR，分项误差交叉项")
    put("interaction","类别","两误差异号为抵消，同号为强化，绝对值小于 1e−10 W 视为零项")
    put("worst_abs_W","W","运行档最坏绝差 |eB|+αG")
    put("worst_share","比例","运行档最坏绝差除以原报 N")
    put("within_5pct","布尔","最坏运行误差是否≤5%原报 N")
    put("n_level run_n","档","本子集留一档数")
    put("n_adj change_n","对","原向相邻留出对数，回降展示不重复计")
    put("run_pass_count","档","运行档最坏绝差不超过 5%N 的个数")
    put("run_worst_mean_W","W","运行档最坏绝差的等权均值")
    put("run_worst_max_share","比例","各运行档最坏绝差占 N 比值的最大值")
    for prefix,t in (("free_","两端符号自由，半宽 α(Gₐ+Gᵦ)"),("common_","两端相同比例偏差，半宽 α|ΔG|")):
        put(prefix+"lo_W","W",t+"，变化中心减半宽")
        put(prefix+"hi_W","W",t+"，变化中心加半宽")
        put(prefix+"class","类别",t+"，同号稳健、反向、触零跨零或原报零变化")
        put(prefix+"sign_ok","布尔",t+"，区间严格同号且与原报变化同向")
        put(prefix+"worst_abs_W","W",t+"，变化最坏绝差 |eΔB| 加半宽")
        put(prefix+"worst_mean_W","W",t+"，变化最坏绝差等权均值")
        for k,u in (("sign_hits","稳健同向"),("opposite","稳健反向"),("uncertain","跨零或触零"),("zero_truth","原报 ΔN 为零")):
            put(prefix+k,"对",t+"，"+u+"次数")
        put(prefix+"sign_ok_gain","对",t+"，替代法减基准法的稳健同向次数")
    for pre,t in (("run_","运行档"),("change_","变化对")):
        for fld,expr in (("mae","平均绝差"),("bias","有符号均差"),("P90","绝差等权经验 90% 分位"),
                         ("max","最大绝差"),("rmse","均方根误差")):
            put(pre+fld+"_W","W",t+"给定原报 G 的整机条件误差，"+expr)
        put(pre+"worst_key","键",t+"最大绝差所在原报键")
        put(pre+"mse_W2","W²",t+"条件误差均方")
        put(pre+"C_mse_W2 "+pre+"R_mse_W2","W²",t+"封装 C 或剩余项 R 的条件误差均方")
        put(pre+"cross_W2","W²",t+"条件误差交叉项 2mean(eC eR)")
        put(pre+"cancel","次数",t+"分项条件误差异号次数")
        put(pre+"reinforce","次数",t+"分项条件误差同号次数")
        put(pre+"mae_diff_W","W",t+"替代法减基准法的平均绝差变化")
        for suffix,label in (("better","较小"),("worse","较大"),("tie","相等")):
            put(pre+suffix,"次数",t+"替代法绝差较基准法"+label+"次数，1e−9 W 内计平")
    put("baseline alternative","键","两法配对比较的基准与替代方法")
    put("more_C_channels","域数差","替代法减基准法所需的 CPU 封装计量域类型数，同一类别须覆盖所有物理插槽")
    put("within_5pct_gain","档","替代法减基准法的运行稳健命中数")
    put("window_id pair_id","键","原窗口或原始有向对照键")
    put("host_id source_id","键","原报主机与来源，未外推")
    put("table_row","键","表 VI 的输入行")
    put("boundary","计量域","原报 BMC_IPMI 或 IPMI_table，未认定全路交流")
    put("active inactive from_cards to_cards","张","参与、未参与或对照起末参与卡数")
    put("output_tok_s","生成词元/s","原报推理生成吞吐量，假设所有强度共享这一分母")
    put("kind","类别","条件反演或部署差异")
    put("omitted_idle_W","W","漏记未参与卡的绝差 Ginact")
    put("omission_share omission_share_lo omission_share_hi","比例","Ginact/N，分别为名义值、显示精度下界和上界，共同速率约消")
    put("omission_share_G","比例","Ginact/G，分母为全部实装 GPU")
    put("observed_event","布尔","是否有真实动作证据，本表均无")
    put("interval_includes_zero","布尔","差额法 ΔB 的显示取整区间是否含零")
    for name,text in {
        "Gactive":"参与卡组", "Ginact":"未参与卡组，结构零时精确为零", "N":"整机 IPMI",
        "C":"CPU 封装合计", "G":"全卡合计", "B":"N−G", "R":"N−G−C",
        "Other":"直接使用 Other 列", "CplusOther":"C 与 Other 相加的另一种取整解释"}.items():
        for stem,desc in ((name,"同分母换算 3.6TE，"),("d"+{"Gactive":"Active","Ginact":"Idle"}.get(name,name),"部署对照末减初，")):
            for suffix,extra in (("_W",""),("_lo_W","，显示取整下界"),("_hi_W","，显示取整上界")):
                put(stem+suffix,"W",desc+text+extra)
    for stem,expr in (("omission_error","仅漏未参与卡时的绝对点误差 −Ginact"),
                      ("active_only_error","只用参与组变化的误差 Δ(Gactive−N)"),
                      ("missing_idle_error","保留 ΔB，单漏闲卡的变化误差 −ΔGinact")):
        for suffix,extra in (("_W",""),("_lo_W","，取整下界"),("_hi_W","，取整上界")):
            put(stem+suffix,"W",expr+extra)
    put("direction","方向","forward 为低到高，reverse 为同对回降展示")
    put("from_rate to_rate","计划请求/s","两个原报端点的计划到达率")
    put("delay_s","s","动作时延","无真实发令与响应证据")
    put("guaranteed_cut_W","W","保证削减","无正式承诺")
    put("transition_Wh","Wh","过渡电量","无动作轨迹")
    for k in "NGCBR":
        put("from_"+k+"_W","W",k+" 起点原报或推导均值")
        put("to_"+k+"_W","W",k+" 终点原报或推导均值")
        put("delta"+k+"_W","W",k+" 末减初")
        put("cut"+k+"_W","W",k+" 初减末，保留负值")
    put("cut_W","W","N 初减末")
    put("delta_W","W","N 末减初")
    put("cut_lo_W cut_hi_W","W","整机端点削减的显示取整上下界，整数舍入两端各 0.5 W")
    fields={x for rows in tables.values() for r in rows for x in r}
    require(set(d)==fields, ("字段映射",set(d)^fields))
    return [dict(field=k,unit=v[0],calculation=v[1],missing=v[2],
                 use="X 原报条件诊断，不能用于正式规划或承诺削减") for k,v in sorted(d.items())]


def findings(tables):
    summary=by(tables["bw_summary"],"model","group","region","alpha")
    fixed=by(tables["fixed_B"],"group","alpha","tau")
    out=["# 非 GPU 简化的历史压力实验","",
         "同一双卡 RTX PRO 6000 服务器的 S02 v2 论文原报结果仅能回答给定该机这些档位时的问题。BWQ 为 Qwen3.8-27B 双卡参与，BWG 为 gpt-oss-20b 单卡参与。两者 G 都覆盖实装双卡，不再加闲卡。N 为 BMC IPMI，未证明等于全路交流。每档只有三个 300 秒段的合并均值，没有逐段有效时间、校时交集和背景负荷。以下 X 结果无 P、K 权限。", "",
         "## 固定 B 的共同可行区间","",
         "令 i、j 为同组内可重复选择的档位。每个下界都不超过任一上界，等价于 τ 至少达到 (Bᵢ−Bⱼ+α(Gᵢ+Gⱼ))/(Nᵢ+Nⱼ) 的最大值。i=j 同时保证单档预算非负，各档 B≥0。反解 α 取 (τ(Nᵢ+Nⱼ)−Bᵢ+Bⱼ)/(Gᵢ+Gⱼ) 的最小值。负值表示即使 GPU 完全准确也不能满足约束。", "",
         "下表 α=3%，τ=5%。同时按 N、G 各自显示整数的 ±0.5 W 做最坏情形敏感性，同一原报的 B 必随 N−G 改变。线性约束只需遍历不确定矩形的角点。要求同一个 b 对所有角点有效，故同一档的两角也能分别约束上下界。", "",
         "|组|L / U（W）|覆盖全部取整情形的 L / U（W）|最小 τ|取整最小 τ|允许的最大 α|取整最大 α|",
         "|---|---:|---:|---:|---:|---:|---:|"]
    for g in GROUPS:
        v=fixed[g,.03,.05]
        out.append(f"|{g}|{v['L_W']:.2f} / {v['U_W']:.2f}|{v['robust_L_W']:.2f} / {v['robust_U_W']:.2f}|"
                   f"{v['min_tau']:.3%}|{v['robust_min_tau']:.3%}|{v['alpha_cap']:.3%}|{v['robust_alpha_cap']:.3%}|")
    out += ["","合并组下界由 Qwen 8 请求/s 决定，上界由 gpt-oss 4 请求/s 决定，L 比 U 高 12.34 W，取整压力下高 14.34 W。若 α=0，τ=5%，合并组可行区间为 [550.90,572.10] W。全部 36 组的可行判断在计入显示取整后均未翻转。此处用全档位反推，只能给出事后上限。未知机器没有直接可用的固定 B。见[全表](../results/fixed_B.csv)。",
            "","## 原留出误差与方向","",
            "按原 180 行的 model 与 test 逐行回查。单档留出用其余四个档均值，名义 3600 秒；双端留出以其余三个档均值为依据，名义 2700 秒。两种任务各自在方法间共享标定档、标定时长和测试端点。程序额外核对父块、计量通道及固定的均值、中位数、线性、log₂ 权重。每行正式计算使用原预测，未重新训练模型。", "",
            "给定原报 G，整机条件误差即 eB。相邻变化取高档减低档，削减误差为变化误差的负值。两表的 MAE 均对应原报 G。稳健命中另施加 α=3%，运行要求最坏绝差≤5%N，方向要求整段与原报变化严格同号。自由符号与同一比例偏差下的变化半宽分别为 α(Gₐ+Gᵦ)、α|Gᵦ−Gₐ|。", "",
            "|方法|运行 MAE（W）|运行命中 /10|变化 MAE（W）|自由命中 /8|共同命中 /8|",
            "|---|---:|---:|---:|---:|---:|"]
    for m in MODELS:
        r=summary[m,"pooled","all",.03]
        out.append(f"|{m}|{r['run_mae_W']:.3f}|{r['run_pass_count']}|{r['change_mae_W']:.3f}|"
                   f"{r['free_sign_hits']}|{r['common_sign_hits']}|")
    out+=["","B_mean 是各部署各自留出后的均值，pooled 在此处合并统计两组结果。唯一超过运行门槛的是 BWG 16 请求/s，最坏 63.89 W，占 6.07%。BWQ 运行稳健 5/5，但自由方向 0/4。BWG 运行 4/5，方向却为 4/4。共同误差方向 8/8 依赖共同偏差假设，不能推断实际收益。",
          "","相对 B_mean，B_linear 运行误差在 7 档更小、3 档更大；变化误差在 3 对更小、5 对更大。内插时运行、变化 MAE 分别从 13.00、14.75 降至 8.39、12.19 W；外推时从 21.63、15.75 增至 22.89、33.69 W。Qwen 8→16 的原报变化 −21 W，B_linear 估计 +35.86 W，B_mean 中心 −3 W、独立符号区间 [−47.49,41.49] W。不能据运行成绩选择调节方法。",
          "","同支持的均值、线性与对数线性法对响应都是线性映射，直接 B 和 C+R 结果逐行相等。中位数不具可加性。分项需要在 N 与全卡 G 之外同步测量全部 CPU 封装。仅当需归因或预先证明不同分项规律能带来同任务增益时才值得增加这一成本。例如 Cmean_Rlog 运行误差的 C、R 交叉项为 +77.62 W²，变化交叉项为 −37.20 W²。BWG 4→8 的分项变化误差为 −28 和 +8 W，合计 −20 W。较小合计可能来自抵消。缺独立 GPU 误差标签，不能将 eG=0 解释成真实精度。",
          "","单机且每档标称时长相等，按原报档等权汇总。二次量先按行形成，RMSE 最后开根，绝差 P90 为等权经验分布首次达 90% 处。原始有效秒缺失，不生成独立机器外推或有效时长权重。每种方法的误差在 α 各档重复展示以便与压力结果对读，不增加独立样本数。见[留出](../results/bw_holdouts.csv)、[压力](../results/bw_stress.csv)、[分组](../results/bw_summary.csv)、[成对比较](../results/bw_contrasts.csv)。",
          "","## 闲卡与反向对照","",
          "ORFEO 限 O5P 同台变部署。按表 VI 每千生成词元的 Wh 乘生成词元/s，再乘 3.6。参与与未参与均为组总量。假设使用同一生成分母，原显示半单位为 0.005，未参与卡数为零时闲卡项精确为零。先在强度上取差再用共同速率计算区间，另列 Other+CPU 与 N−G 两种取整解释。只用参与卡变化的误差按 Δ(Gactive−N) 计算，避免重复传播共同速率。PUE 不进入原式，O5N 单日数据不拼接。",
          "","5 个有未参与卡的点若只漏闲卡将低估 270.306 至 434.309 W，占原报条件 N 的 7.87% 至 14.77%。首对 ΔN=319.14432 W，Δ参与组=447.64632 W，Δ未参与组=−155.44728 W，ΔB=26.94528 W。只用参与组变化多算 128.502 W，取整区间 [21.20778,235.79622] W。计入 ΔB 但漏掉闲卡变化则多算 155.44728 W。5 对只用参与组变化均名义高估，4 对在取整范围内严格为正，另 1 对跨零。见[8 点](../results/orfeo_points.csv)、[5 对](../results/orfeo_cost.csv)。",
          "","[S02 双向端点](../results/endpoints.csv)的 16 行只有 8 个独立编号。gpt-oss 8→4 的削减为 76 W，G 与 B 分别贡献 45、31 W；Qwen 16→8 的削减为 −21 W，分别贡献 −3、−18 W。所有变化均为端点差，没有实测动作、过渡电量或保证削减。"]
    return "\n".join(out)+"\n"


def build(out):
    out=Path(out).resolve()
    require(out.is_relative_to(STAGE),out)
    data,sources=inputs()
    tables=results(data)
    descriptions=dictionary(tables)
    out.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=out, prefix=".non6_") as tmp:
        tmp=Path(tmp)
        for name,rows in tables.items():
            write_csv(tmp/"results"/(name+".csv"), rows)
        write_csv(tmp/"audit/non_sources.csv",sources)
        write_csv(tmp/"audit/non_dictionary.csv",descriptions)
        (tmp/"audit/non_findings.md").write_text(findings(tables),encoding="utf8",newline="\n")
        for path in sorted(tmp.rglob("*")):
            if path.is_file():
                dest=out/path.relative_to(tmp)
                dest.parent.mkdir(parents=True,exist_ok=True)
                path.replace(dest)
    return {k:len(v) for k,v in tables.items()}


if __name__=="__main__":
    print(build(STAGE/".runtime/work"))

