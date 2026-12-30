"""Outcome-only audit. Run after both weights and label-free predictions are sealed."""
from hashlib import sha256
import io
import json
from pathlib import Path
import os

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / "revision_2"
OUT = HERE / "analysis"
REPLAY = HERE / "evidence/replay"
ID = ["run_key", "paper_row_id", "diag_model_id"]
N = "x_hardware_num_gpus"
FEATURES = {
    N: "n_gpus", "x_hardware_gpu_model": "gpu", "x_hardware_aggregate_rated_power_w": "rated_w",
    "x_hardware_rated_power_w": "rated_per_gpu_w", "x_deployment_max_num_seqs": "max_seqs",
    "x_deployment_tensor_parallel": "tp", "x_deployment_data_parallel": "dp",
    "x_deployment_expert_parallel": "ep", "x_workload_benchmark_input_tokens_mean": "input_mean",
    "x_workload_max_output_tokens": "output_cap",
}
HASHES = {
    "development": ("58d3e268939d2d2430b4ce6ece34f1ee84329048341f1d0d3a2beb584b306f8b",
                    "6271ad609702a61f3266b8c25c3badfb699ef396954f7963b0fc3ba867aea300"),
    "confirmatory": ("6be9bca15464339771e1ac4a8fa457c619d870ad896a3083c8cba400c105453e",
                     "6468a887237fbf6a56638acb85d7dc8a2f56ebe283f3f60b36e5c6bdd69283a3"),
}
T_ID = "F_95000eccb96da47b4fe1d005"
G_ID = "F_50745942c01f83988fbb2ce1"
SOURCES = {}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def raw(path, expected=None):
    payload = path.read_bytes()
    digest = sha256(payload).hexdigest()
    check(expected is None or digest == expected, f"hash mismatch {path.name}")
    SOURCES[path.relative_to(ROOT).as_posix()] = digest
    return payload


def load(path, expected=None):
    return json.loads(raw(path, expected))


def parquet(path, expected):
    data = pd.read_parquet(io.BytesIO(raw(path, expected)))
    check(data.columns.is_unique and not data[ID].isna().any().any()
          and data.run_key.is_unique and data.paper_row_id.is_unique, f"nonunique or missing key {path.name}")
    return data.sort_values("run_key").reset_index(drop=True)


def same(a, b, what="numeric"):
    check(np.isfinite(a).all() and np.isfinite(b).all()
          and np.allclose(a, b, rtol=1e-12, atol=1e-10), f"mismatch {what}")


def compare_keys(a, b):
    check(a[ID].astype(str).equals(b[ID].astype(str)), "run key, model or paper ID mismatch")


def checked_predictions():
    # Do not touch outcomes before checking the new immutable raw prediction artifact.
    seal = load(REPLAY / "seal.json")
    g = parquet(REPLAY / "new/L3.parquet", seal["files"]["new/L3.parquet"])
    check(not any(c in g for c in ("y_true_total", "P_total", "y_true_per_gpu"))
          and g.fit_id.eq(G_ID).all() and g.level.eq("L3").all() and g.target.eq("G-perGPU").all()
          and len(g) == 107 and g.diag_model_id.nunique() == 5 and g.sha256.nunique() == 1,
          "invalid new label-free predictions")
    same(g.native * g[N], g.total_w, "G native × N")
    check(g.physically_positive.eq(g.total_w.gt(0)).all(), "G physical flag")
    folder = ROOT / "08_confirmatory/predictions"
    receipt = load(folder / "Candidate_L3.receipt.json")
    t = parquet(folder / "Candidate_L3.parquet", receipt["prediction_sha256"])
    compare_keys(t, g)
    check(t.fit_id.eq(T_ID).all() and t.level.eq("L3").all() and t.target_strategy.eq("T-total").all()
          and t.algorithm.eq("RandomForest").all() and t.diag_model_id.eq(t.model_id).all(), "invalid old T")
    same(g[N], t.num_gpus, "G vs T counts")
    same(t.y_pred_native_target, t.y_pred_total, "T native")
    return t, g


def measured(split):
    hx, hy = HASHES[split]
    x = parquet(ROOT / f"01_data/04_model_inputs/{split}/L3/X_L3.parquet", hx)
    y = parquet(ROOT / f"01_data/03_targets/{split}/y_total.parquet", hy)
    r = x[ID+list(FEATURES)].merge(y[ID+["P_total", N]], on=ID, validate="1:1", how="left",
                                   suffixes=("", "_y"))
    same(r[N], r.pop(N+"_y"), "feature vs label counts")
    same(r[N] * r.x_hardware_rated_power_w, r.x_hardware_aggregate_rated_power_w, "N × rated")
    check(r.P_total.gt(0).all() and np.isfinite(r.P_total).all() and r[N].isin([1,2,4,8]).all()
          and r.x_hardware_gpu_model.isin(["H100", "B200"]).all(), "invalid measured rows")
    r[N] = r[N].astype(int)
    return r.rename(columns={**FEATURES, "P_total": "actual_w"})


def historical():
    d = measured("development")
    check(len(d) == 341 and d.diag_model_id.nunique() == 15, "wrong OOF support")
    for target in ("T-total", "G-perGPU"):
        folder = ROOT / "05_development/random_forest/L3" / target
        receipt = load(folder/"completion_receipt.json")
        p = parquet(folder/"oof_predictions.parquet", receipt["files"]["oof_predictions.parquet"])
        compare_keys(p, d)
        check(p.level.eq("L3").all() and p.algorithm.eq("RandomForest").all()
              and p.target_strategy.eq(target).all() and p.model_id.eq(p.diag_model_id).all()
              and p.outer_fold.nunique() == 5 and p.groupby("model_id").outer_fold.nunique().eq(1).all(),
              "OOF identity or grouping")
        same(p.y_true_total, d.actual_w, "OOF labels")
        same(p.num_gpus, d.n_gpus, "OOF counts")
        same(p.y_pred_per_gpu * p.num_gpus, p.y_pred_total, "OOF restore")
        if "outer_fold" in d:
            check(d.outer_fold.eq(p.outer_fold).all(), "different OOF folds")
        d["outer_fold"] = p.outer_fold
        d[target[0]+"_total_w"] = p.y_pred_total
        d[target[0]+"_candidate"] = p.selected_candidate_id
    return detail(d)


def detail(d):
    for p in ("T", "G"):
        total = d[p+"_total_w"]
        residual = total-d.actual_w
        d[p+"_per_gpu_w"] = total/d.n_gpus
        d[p+"_bias_w"] = residual
        d[p+"_ae_w"] = residual.abs()
        d[p+"_ape_pct"] = residual.abs()/d.actual_w*100
        d[p+"_above_rated"] = total.gt(d.rated_w)
        d[p+"_nonpositive"] = total.le(0)
    d["delta_ae_w"] = d.G_ae_w-d.T_ae_w
    d["delta_ape_pp"] = d.G_ape_pct-d.T_ape_pct
    d["actual_above_rated"] = d.actual_w.gt(d.rated_w)
    return d.sort_values("paper_row_id").reset_index(drop=True)


def metrics(d, p):
    err = d[p+"_bias_w"]
    ae = err.abs()
    ape = d[p+"_ape_pct"]
    result = dict(mae_w=ae.mean(), rmse_w=np.sqrt((err**2).mean()), mdape_pct=ape.median(),
                  mape_pct=ape.mean(), bias_w=err.mean(), model_equal_mae_w=ae.groupby(d.diag_model_id).mean().mean(),
                  per_gpu_mae_w=(ae/d.n_gpus).mean(), above_rated=int(d[p+"_above_rated"].sum()),
                  nonpositive=int(d[p+"_nonpositive"].sum()))
    # Recalculate against the original metric definitions, without using any stored summary.
    from step8.scripts.metrics import metrics_from_predictions
    v = metrics_from_predictions(pd.DataFrame(dict(model_id=d.diag_model_id, y_true_total=d.actual_w,
                                y_pred_total=d[p+"_total_w"], num_gpus=d.n_gpus)))
    for key, orig in (("mae_w", "mae_total_w"), ("rmse_w", "rmse_total_w"), ("mdape_pct", "mdape_pct"),
                      ("bias_w", "bias_total_w"), ("model_equal_mae_w", "mae_model_equal_w"),
                      ("per_gpu_mae_w", "mae_per_gpu_w")):
        same(result[key], v[orig], key)
    same(result["mape_pct"], (ae/abs(d.actual_w)).mean()*100, "MAPE")
    return result


def summary(d, split, field="all"):
    entries = []
    for key, sub in ([("all",d)] if field=="all" else d.groupby(field,sort=True)):
        t,g = metrics(sub,"T"),metrics(sub,"G")
        r = dict(split=split, grouping=field, group=key, n=len(sub), n_models=sub.diag_model_id.nunique(),
                 improved=int(sub.delta_ae_w.lt(0).sum()), worsened=int(sub.delta_ae_w.gt(0).sum()),
                 unchanged=int(sub.delta_ae_w.eq(0).sum()), contribution_to_mae_change_w=sub.delta_ae_w.sum()/len(d))
        for name in t:
            r["T_"+name],r["G_"+name],r["delta_"+name]=t[name],g[name],g[name]-t[name]
        entries.append(r)
    result=pd.DataFrame(entries)
    check(result.n.sum()==len(d), "incomplete group")
    same(result.contribution_to_mae_change_w.sum(), d.delta_ae_w.mean(), "attribution")
    return result


def scale():
    series = pd.read_csv(io.BytesIO(raw(HERE/"evidence/scale.csv")))
    series = series.loc[series.level.eq("L3")].sort_values("n_gpus").reset_index(drop=True)
    check(series.n_gpus.tolist()==[1,2,4,8,16,32,64] and np.isfinite(series.old_total_w).all(), "synthetic card counts")
    same(series.native*series.n_gpus, series.total_w, "scale restore")
    same(series.total_w/series.n_gpus, series.total_div_n, "scale round trip")
    check(series.above_rated.eq(series.total_w.gt(series.rated_w)).all(), "rating marker")
    return series


def save_table(data, name):
    data.to_csv(OUT/(name+".csv"), index=False, encoding="utf-8-sig", float_format="%.17g",lineterminator="\n")


def draw(cards, series, ceiling):
    cache = HERE/".runtime/accuracy_mpl"
    cache.mkdir(parents=True,exist_ok=True)
    os.environ["MPLCONFIGDIR"]=str(cache)
    os.environ["MPLBACKEND"]="Agg"
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    from matplotlib.lines import Line2D
    from matplotlib.ticker import MaxNLocator
    import warnings
    warnings.filterwarnings("error",message="Glyph .* missing from font")
    fonts={f.name for f in font_manager.fontManager.ttflist}
    font = next((n for n in ("Microsoft YaHei","Noto Sans SC","DengXian","SimHei","Noto Sans CJK SC",
                           "PingFang SC","WenQuanYi Zen Hei") if n in fonts),None)
    check(font is not None,"CJK font required")
    ink,muted,line="#102D46","#496478","#DCE6EE"
    colors=["#33578F","#007D74"]
    plt.rcParams.update({"font.family":font,"axes.unicode_minus":False,"font.size":12,
        "text.color":ink,"axes.labelcolor":ink,"xtick.color":muted,"ytick.color":muted,
        "axes.spines.top":False,"axes.spines.right":False,"axes.spines.left":False,
        "axes.spines.bottom":False,"xtick.major.size":0,"ytick.major.size":0,
        "grid.color":line,"grid.linewidth":.8,"axes.axisbelow":True})
    def canvas(title,subtitle,foot,synthetic=False):
        fig=plt.figure(figsize=(14,7),facecolor="white")
        fig.text(.052,.90,title,weight="bold",size=20)
        fig.text(.052,.834,subtitle,color=muted,size=12)
        fig.text(.052,.055,foot,color=muted,size=11)
        handles=[Line2D([],[],marker=("o","D")[i] if synthetic else "s",
                markersize=8,linestyle="none",color=colors[i],label=label)
                for i,label in enumerate(("T  直接预测总功率","G  预测单卡后还原"))]
        fig.legend(handles=handles,loc="upper right",bbox_to_anchor=(.962,.963),
                   frameon=False,ncols=2,handletextpad=.3,columnspacing=1.0,fontsize=12)
        return fig
    def finish(fig,name):
        fig.savefig(OUT/(name+".png"),dpi=170,facecolor="white")
        plt.close(fig)
    fig = canvas("L3 参考功率预测误差随卡数的变化",
                 "历史固定确认集  /  107 个工况，5 个大模型  /  同一批工况逐行配对，保留原始预测",
                 "两项指标均越低越好。4 卡组只有 6 个工况，不宜据此推断全部 4 卡部署的误差水平。")
    pos=np.arange(4)
    for j,(key,title) in enumerate([("mae_w","总功率平均绝对误差  MAE（W）"),
                                    ("mape_pct","平均绝对相对误差  MAPE（%）")]):
        ax=fig.add_axes([.125+j*.469,.177,.366,.51])
        ax.set_title(title,loc="left",fontsize=14,pad=18,weight="bold")
        top=cards[["T_"+key,"G_"+key]].to_numpy().max()
        ax.set_xlim(0,top*1.27)
        ax.set_ylim(3.5,-.5)
        ax.grid(axis="x")
        ax.xaxis.set_major_locator(MaxNLocator(nbins=5))
        ax.set_yticks(pos,labels=[f"{r.group} 卡  ({r.n} 条)" if j==0 else f"{r.group} 卡" for r in cards.itertuples()])
        for idx,p in enumerate(["T","G"]):
            yy=pos+(-.163 if idx==0 else .163)
            vals=cards[p+"_"+key]
            ax.barh(yy,vals,height=.267,color=colors[idx])
            for y,value in zip(yy,vals):
                ax.text(value+.024*top,y,f"{value:.2f}",va="center",fontsize=11,color=colors[idx],weight="bold",
                        bbox={"facecolor":"white","linewidth":0,"pad":.6})
    finish(fig,"by_gpu_count")
    fig = canvas("L3 合成部署的规模响应",
                 "合成工况，无实测标签  /  同一双卡参考示例调整并行度、并发上限及派生量  /  相邻点卡数翻倍",
                 "连线仅连接已计算的离散工况。旧 T 版水平虚线为开发集总功率标签最大值。16～64 卡的实测精度尚未验证。",True)
    x=np.arange(len(series))
    for j,title in enumerate(["单部署 GPU 总功率（kW）","平均单卡功率（W/GPU）"]):
        ax=fig.add_axes([.084+j*.479,.193,.388,.506])
        ax.set_title(title,loc="left",fontsize=14,pad=18,weight="bold")
        ax.set_xticks(x, labels=[f"{n} 卡" for n in series.n_gpus])
        ax.grid(axis="y")
        ax.set_xlim(-.15,6.99)
        ax.tick_params(pad=7)
        totals=series[["old_total_w","total_w"]].to_numpy()
        values=totals/1000 if j==0 else totals/series.n_gpus.to_numpy()[:,None]
        ax.set_ylim(0,max(values.max(),ceiling/1000 if not j else 0)*1.15)
        if not j:
            ax.axhline(ceiling/1000,ls=(0,(4,3)),lw=1.4,color=muted,zorder=1)
            ax.text(.05,ceiling/1000+.035*ax.get_ylim()[1],f"开发集最大值  {ceiling/1000:.2f} kW",color=muted,fontsize=10,
                    bbox={"facecolor":"white","linewidth":0,"pad":.6})
        for k in [0,1]:
            y=values[:,k]
            ax.plot(x,y,color=colors[k],lw=2.6,marker=("o","D")[k],ms=6.5,zorder=3)
            ax.text(6.14,y[-1],f"{y[-1]:.2f}" if not j else f"{y[-1]:.1f}",
                    va="center",color=colors[k],fontsize=11,weight="bold")
    finish(fig,"synthetic_scale")


def table(header,rows):
    return "\n".join(["| "+" | ".join(header)+" |","|"+"|".join(["---"]*len(header))+"|"]+
                     ["| "+" | ".join(str(v) for v in row)+" |" for row in rows])


def short(model):
    return str(model).split("/")[-1]


def grouped(df, label):
    return table([label,"工况","T MAE (W)","G MAE (W)","G−T (W)","T MAPE","G MAPE","对整体 ΔMAE 贡献 (W)"],
                 [[short(r.group),r.n,f"{r.T_mae_w:.2f}",f"{r.G_mae_w:.2f}",f"{r.delta_mae_w:+.2f}",
                   f"{r.T_mape_pct:.2f}%",f"{r.G_mape_pct:.2f}%",f"{r.contribution_to_mae_change_w:+.2f}"]
                  for r in df.itertuples()])


def report(all_scores, cards, models, cases, impact, peak, series, conf):
    o,c = all_scores.iloc[0],all_scores.iloc[1]
    direction = "上升" if c.delta_mae_w>0 else "下降"
    leader = models.iloc[0]
    by_cards = cards.sort_values("contribution_to_mae_change_w",ascending=False).iloc[0]
    n_beyond = int((series.total_w>peak).sum())
    count = int(c.n)
    q8 = conf.loc[conf.diag_model_id.str.contains("Qwen3-235B",regex=False) & conf.n_gpus.eq(8)]
    gpt = conf.loc[conf.diag_model_id.str.endswith("gpt-oss-120b") & conf.gpu.eq("B200")]
    eight = conf.loc[conf.n_gpus.eq(8)]
    single = conf.loc[conf.n_gpus.eq(1)]
    double = conf.loc[conf.n_gpus.eq(2)]
    check(len(q8) and len(gpt), "missing diagnostic slices")
    lines = [
        "# L3 单卡化的精度代价与适用范围",
        f"**历史固定确认集上，总功率 MAE 由 {c.T_mae_w:.2f} W 变为 {c.G_mae_w:.2f} W，{direction} "
        f"{abs(c.delta_mae_w):.2f} W（{abs(c.delta_mae_w/c.T_mae_w*100):.1f}%）。** "
        f"平均绝对相对误差由 {c.T_mape_pct:.2f}% 变为 {c.G_mape_pct:.2f}%。"
        f"同一批 {count} 个工况中，{int(c.improved)} 个绝对误差减小，{int(c.worsened)} 个增大，{int(c.unchanged)} 个持平。"
        "此次切换消除了原模型对大卡组固定总量上界的限制，但在现有实测样本上付出了精度代价。",
        "两版都用随机森林。旧 T 版的训练标签是单部署 GPU 总功率，新 G 版的训练标签是卡组平均每卡功率。"
        "G 的总功率等于单卡预测乘以实际卡数。两版均使用未截顶原始预测，保留超额定和非正值。"
        "该确认集在既往研究中已使用，本次只评价预先确定的切换方案，不根据结果重选或调整模型。",
        "## 原开发阶段与本次确认集分开评价",
        f"原开发集的 341 条配对外折预测覆盖 15 个大模型。T 与 G 的总功率 MAE 分别为 "
        f"{o.T_mae_w:.2f} W 和 {o.G_mae_w:.2f} W，MdAPE 分别为 {o.T_mdape_pct:.2f}% 和 {o.G_mdape_pct:.2f}%，"
        f"MAPE 分别为 {o.T_mape_pct:.2f}% 和 {o.G_mape_pct:.2f}%。这些数值来自原五折嵌套交叉验证，"
        "与本次使用全部 341 条训练后对 107 条历史固定确认工况预测的成绩分列。两个阶段均按 run_key 配对，核对模型、行号和卡数。",
        table(["确认集指标","旧 T","新 G","G−T"],[
            [name,f"{c['T_'+k]:.2f}",f"{c['G_'+k]:.2f}",f"{c['delta_'+k]:+.2f}"]
            for k,name in (("mae_w","总 MAE (W)"),("rmse_w","总 RMSE (W)"),
                ("mdape_pct","MdAPE (%)"),("mape_pct","MAPE (%)"),("bias_w","有符号偏差 (W)"),
                ("model_equal_mae_w","等模型 MAE (W)"),("per_gpu_mae_w","每卡 MAE (W/GPU)"))]+[
            [name,int(c["T_"+k]),int(c["G_"+k]),f'{int(c["delta_"+k]):+d}']
            for k,name in (("above_rated","高于额定合计 (条)"),("nonpositive","非正预测 (条)"))]),
        "有符号偏差按预测减实测计算。MdAPE 与 MAPE 分别取逐条绝对相对误差的中位数与平均数，差值单位为百分点。"
        "等模型 MAE 先按模型计算总 W 的 MAE，再对模型等权平均。每卡 MAE 为每行总绝对误差除以卡数后取均值。"
        "超额定按预测总功率大于卡组静态额定功率合计判断，仅用于风险诊断，不代表实测越限。",
        "## 误差变化集中在哪里",
        "![按 GPU 卡数比较确认集 MAE 和 MAPE](analysis/by_gpu_count.png)",
        grouped(cards,"GPU 卡数"),
        grouped(models,"大模型"),
        f"各组对整体 MAE 变化的贡献等于该组绝对误差变化之和除以 {count}。"
        f"{int(by_cards.group)} 卡组贡献 {by_cards.contribution_to_mae_change_w:+.2f} W，"
        f"{short(leader.group)} 贡献 {leader.contribution_to_mae_change_w:+.2f} W。"
        "卡数和模型是对同一批观测的两种分组，不能相加或归因于单一因素。"
        "多卡工况的单卡预测偏差乘以卡数后才进入总 W 误差，故应同时考察绝对指标和相对指标。",
        "### 各模型绝对误差增加最多的工况",
        table(["行号","模型","部署","TP/DP/EP","并发上限","实测 (W)","T (W)","G (W)","Δ绝对误差 (W)"],
              [[r.paper_row_id,short(r.diag_model_id),f"{r.gpu}×{int(r.n_gpus)}",
                f"{int(r.tp)}/{int(r.dp)}/{int(r.ep)}",int(r.max_seqs),f"{r.actual_w:.2f}",
                f"{r.T_total_w:.2f}",f"{r.G_total_w:.2f}",f"{r.delta_ae_w:+.2f}"] for r in impact.itertuples()]),
        "每个存在局部退化的大模型取增幅最大的一行。其余工况见 [逐行对照](analysis/confirmatory_pairs.csv)，"
        "含输入均长、输出上限、两版残差和额定功率。分组只用于定位误差，样本数小的分组不能证明普遍规律。",
        f"**8 卡偏高。** {len(eight)} 个 8 卡工况中有 {int(eight.delta_ae_w.gt(0).sum())} 个绝对误差增大。"
        f"其中 Qwen3-235B 的 {len(q8)} 个工况有 {int(q8.G_bias_w.gt(0).sum())} 个高估，"
        f"平均高估 {q8.G_bias_w.mean():.2f} W，即 {q8.G_bias_w.mean()/8:.2f} W/GPU。"
        f"这一子组单独贡献整体 MAE 增量中的 {q8.delta_ae_w.sum()/count:.2f} W。"
        "与之相对，4 卡组的 6 行都来自同一款 Qwen3 模型在 B200 上的部署，其改善不能代表其他模型或硬件。",
        f"**1、2 卡偏低。** 新 G 的单卡组和双卡组平均有符号偏差分别为 {single.G_bias_w.mean():+.2f} W、"
        f"{double.G_bias_w.mean():+.2f} W。以 B200 上的 gpt-oss-120b 为例，{len(gpt)} 行中有 "
        f"{int(gpt.G_bias_w.lt(0).sum())} 行低估，G 的平均有符号偏差为 {gpt.G_bias_w.mean():+.2f} W。"
        "这些负偏差抵消了部分 8 卡高估，导致整体平均偏差接近 0，同时 MAE 仍然上升。"
        "后续应优先复测这两类配置，记录并行方式、并发上限及输入长度分布，以区分配置差异和目标表示的影响。",
        "## 原超额定案例",
        table(["行号","卡数","额定合计 (W)","实测 (W)","T (W)","G (W)","G 仍超额定","Δ绝对误差 (W)"],
              [[r.paper_row_id,int(r.n_gpus),f"{r.rated_w:.2f}",f"{r.actual_w:.2f}",f"{r.T_total_w:.2f}",
                f"{r.G_total_w:.2f}","是" if r.G_above_rated else "否",f"{r.delta_ae_w:+.2f}"] for r in cases.itertuples()]),
        f"上述 4 个 H100 单卡工况均来自 gpt-oss-120b。新版超额定工况共 {int(cases.G_above_rated.sum())} 个，"
        f"低于实测值的工况共 {int(cases.G_bias_w.lt(0).sum())} 个，绝对误差增大的工况共 {int(cases.delta_ae_w.gt(0).sum())} 个。"
        "误差始终基于原始值计算，未以额定值替代任何预测。",
        "## 规模响应与工程判断",
        "![合成规模响应，无实测标签](analysis/synthetic_scale.png)",
        f"原 T 版的 341 个开发标签最大值为 {peak:,.2f} W。绝对误差损失下，回归树叶节点输出是训练目标的中位数，"
        "森林再对树取均值，故 T 的预测不会高于开发集标签最大值。G 的原生输出仍受单卡训练标签范围约束，"
        "乘回 N 后，总量上界随卡数改变。N 也进入输入向量，原生输出不必恒定，不能由乘法推出单调或严格线性增长。",
        table(["合成卡数","T 总 W","T 总 W/N","G 原生 W/GPU","G 总 W","G 总 W/N","G 超额定"],
              [[int(r.n_gpus),f"{r.old_total_w:.2f}",f"{r.old_total_w/r.n_gpus:.2f}",f"{r.native:.2f}",
                f"{r.total_w:.2f}",f"{r.total_div_n:.2f}","是" if r.above_rated else "否"] for r in series.itertuples()]),
        f"7 个合成工况中有 {n_beyond} 个 G 总功率预测超过旧 T 的开发标签最大值。"
        "合成试验只核对接口和计量关系，未纳入任何精度指标。实测数据仅覆盖 H100、B200 与 1、2、4、8 卡。"
        "对更大卡组或新硬件，应先采集同口径实测功率，再作独立评价。",
        "**工程建议。** 工程选择沿用事先确定的 G 版。旧 T 版和原研究结论保留。"
        "参数选择与最终拟合只使用开发集，确认集完整保留。分组变化及超额定工况是后续实测复核的优先对象。",
        "[全指标汇总](analysis/metrics.csv) · [开发折外配对](analysis/development_pairs.csv) · "
        "[按卡数](analysis/card_groups.csv) · [按大模型](analysis/model_groups.csv) · [模型、卡数与硬件交叉表](analysis/model_card_gpu.csv) · "
        "[按模型及卡数](analysis/model_cards.csv) · [合成规模](analysis/synthetic.csv) · [自检回执](analysis/receipt.json)"
    ]
    return "\n\n".join(lines)+"\n"


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    t,g = checked_predictions()
    x = measured("confirmatory")
    compare_keys(x,g)
    same(x.n_gpus,g[N],"confirmatory counts")
    x["T_total_w"],x["G_total_w"] = t.y_pred_total,g.total_w
    x["T_fit_id"],x["G_fit_id"] = t.fit_id,g.fit_id
    x["G_native_w_per_gpu"] = g.native
    conf=detail(x)
    dev=historical()
    check(not set(conf.diag_model_id)&set(dev.diag_model_id) and not set(conf.run_key)&set(dev.run_key),
          "development and confirmatory overlap")
    check(conf.n_gpus.value_counts().sort_index().to_dict()=={1:52,2:32,4:6,8:17}, "wrong confirmatory card groups")
    aggregates=pd.concat([summary(dev,"development_oof"),summary(conf,"confirmatory")],ignore_index=True)
    for row, column, expected in [(0,"T_mae_w",224.91),(0,"G_mae_w",268.87),
                                  (0,"T_mdape_pct",10.99),(0,"G_mdape_pct",11.35),
                                  (1,"T_mae_w",127.58),(1,"T_mdape_pct",6.55)]:
        check(abs(aggregates.loc[row,column]-expected)<.01, f"historical metric {column}")
    cards=summary(conf,"confirmatory","n_gpus")
    models=summary(conf,"confirmatory","diag_model_id").sort_values("contribution_to_mae_change_w",ascending=False)
    joint=summary(conf,"confirmatory",["diag_model_id","n_gpus"])
    joint[["model_id","n_gpus"]]=pd.DataFrame(joint.pop("group").tolist(),index=joint.index)
    cross=summary(conf,"confirmatory",["diag_model_id","n_gpus","gpu"])
    cross[["model_id","n_gpus","gpu"]]=pd.DataFrame(cross.pop("group").tolist(),index=cross.index)
    impact=conf[conf.delta_ae_w.gt(0)].sort_values("delta_ae_w",ascending=False)
    worst=impact.drop_duplicates("diag_model_id")
    cases=conf[conf.paper_row_id.isin([f"P{i:04d}" for i in range(144,148)])]
    check(len(cases)==4 and cases.T_above_rated.all(),"historical above-rating cases not recovered")
    synthetic=scale()
    peak=dev.actual_w.max()
    check(abs(peak-7582.71)<.01,"training maximum")
    check(max(conf.T_total_w.max(),synthetic.old_total_w.max())<=peak+1e-10,"T exceeds development labels")
    native=dev.actual_w/dev.n_gpus
    check(np.all((g.native>=native.min()-1e-10)&(g.native<=native.max()+1e-10)) and
          synthetic.native.between(native.min()-1e-10,native.max()+1e-10).all(),"G outside per-GPU labels")
    outputs=dict(metrics=aggregates,card_groups=cards,model_groups=models,model_cards=joint,model_card_gpu=cross,
                 development_pairs=dev,confirmatory_pairs=conf,worsened=impact,by_model_worst=worst,
                 P0144_P0147=cases,synthetic=synthetic)
    for name,df in outputs.items():
        save_table(df,name)
    draw(cards,synthetic,peak)
    md=report(aggregates,cards,models,cases,worst,peak,synthetic,conf)
    (HERE/"analysis.md").write_text(md,encoding="utf8")
    evidence=dict(status="PASS",sources=SOURCES,history_exposed=True,clipping=False,synthetic_used_in_scoring=False,
                  confirmatory_rows=len(conf), paired_historical_oof_rows=len(dev),n_synthetic=len(synthetic),
                  original_t_fit_id=T_ID, g_fit_id=G_ID, g_sha256=g.sha256.iloc[0],
                  historical_total_ceiling_w=float(peak),per_gpu_training_range_w=[float(native.min()),float(native.max())],
                  checks=["label-free seal","pinned X and targets","OOF receipts and archived T receipt",
                          "one-to-one membership","model and card alignment","split disjointness","same OOF folds",
                          "original metric function","historical rounded reference values","MAE group decomposition",
                          "N times native","synthetic and observed kept separate"],
                  metrics=aggregates.to_dict("records"))
    files=[OUT/(name+".csv") for name in outputs]+[OUT/"synthetic_scale.png",OUT/"by_gpu_count.png",HERE/"analysis.md"]
    evidence["files"]={p.relative_to(HERE).as_posix():sha256(p.read_bytes()).hexdigest() for p in files}
    (OUT/"receipt.json").write_text(json.dumps(evidence,indent=2,ensure_ascii=False,allow_nan=False)+"\n",encoding="utf8")
    print("PASS",aggregates[["split","n","T_mae_w","G_mae_w","T_mape_pct","G_mape_pct"]].to_dict("records"))


if __name__=="__main__":
    main()
