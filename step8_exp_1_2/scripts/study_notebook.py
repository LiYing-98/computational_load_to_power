"""Execute the relative-power study notebook locally, preserving tables and images."""
import base64
import os
from pathlib import Path
from html.parser import HTMLParser

import nbformat
from nbconvert import HTMLExporter

ROOT = Path(__file__).resolve().parents[1]


def notebook_cells():
    md = nbformat.v4.new_markdown_cell
    code = nbformat.v4.new_code_cell
    return [
        md("# 较低请求吞吐量下，GPU 功率如何响应？\n\n"
           "给定一条充分供给的参考部署，以较小并发上限、较低吞吐量的同组实验作为需求代理。"
           "模型预测功率比 k；以参考运行的实测 GPU 总功率乘回 k，可衡量给定参考功率条件下的瓦特误差。"),
        code("""from pathlib import Path
import json
import numpy as np
import pandas as pd
from IPython.display import display, Markdown, Image

root = Path.cwd()
if root.name == 'notebooks':
    root = root.parent
data = root / '01_data'
review = root / '04_evaluation'
read_json = lambda f: json.loads(f.read_text(encoding='utf-8-sig'))
lock = read_json(root / '03_modeling/candidate_lock.json')
method = lock['primary']
pairs = pd.read_parquet(data / 'pair_master.parquet')
anchors = pd.read_parquet(data / 'reference_anchors.parquet')
pred = pd.read_parquet(review / 'predictions.parquet')
metrics = pd.read_csv(review / 'metrics.csv')
weighted = metrics.query("weighting == 'hierarchical'")
primary = pred[(pred.candidate_id == method) & (pred.support == 'full')]
outcome = weighted[(weighted.candidate_id == method) & (weighted.support == 'full')].set_index('split')
development, confirmation = (outcome.loc[s] for s in ['development','confirmatory'])
display(Markdown(f'**开发集选定 {method}。** 五折跨模型折外 k-MAE 为 {development.k_MAE_pp:.2f} 个百分点，'
                 f'历史确认的 k-MAE 为 {confirmation.k_MAE_pp:.2f} 个百分点。以实测参考功率恢复后，'
                 f'两者的总功率 MAE 分别为 {development.W_MAE:.1f} W 和 {confirmation.W_MAE:.1f} W。'))"""),
        md("## 1　从扫描实验构造需求坐标\n\n"
           "令 ρ = Qᵢ / Qᵣ，k = Pᵢ / Pᵣ。两端均为同组冻结实验，P 是 GPU 侧聚合稳态平均功率（W），"
           "Q 是基于输出 token 速率和实际输出长度得到的请求吞吐量估计值（req/s）。"
           "正式配对要求 Cᵢ < Cᵣ、0 < Qᵢ < Qᵣ 和两端实测功率为正。参考锚点 (1,1) 单独保留。"),
        code("""excluded = pd.read_csv(data / 'excluded_pairs.csv')
assert pairs.pair_id.is_unique and pairs.C_point.lt(pairs.C_ref).all()
assert pairs.Q_point.lt(pairs.Q_ref).all() and pairs.Q_point.gt(0).all()
assert (pairs[['P_ref_total_W','P_point_total_W']] > 0).all().all()
np.testing.assert_allclose(pairs.rho_request, pairs.Q_point/pairs.Q_ref)
np.testing.assert_allclose(pairs.k_power, pairs.P_point_total_W/pairs.P_ref_total_W)
assert anchors[['rho_request','k_power']].eq(1).all().all()
assert not set(pairs.pair_id).intersection(anchors.pair_id)
display(Markdown(f'从 {len(pairs)+len(excluded):,} 个非自配对中保留 **{len(pairs):,}** 个，'
                 f'按吞吐量方向排除 {len(excluded)} 个。另存 {len(anchors)} 个锚点。'))
def denominators(g):
    return {'配对':len(g), '父运行':len(set(g.ref_paper_row_id)|set(g.point_paper_row_id)),
            '有效参考':g.reference_curve_id.nunique(),'扫描组':g.scan_group_id.nunique(),
            '具体模型':g.model_id.nunique(),'k>1 配对':int(g.k_power.gt(1).sum())}
sizes = {label:denominators(group) for label,group in [('全部',pairs),*list(pairs.groupby('split'))]}
display(pd.DataFrame(sizes).T)
display(Markdown(f'实测 ρ 范围为 {pairs.rho_request.min():.2%} 至 {pairs.rho_request.max():.2%}，'
                 f'实测 k 范围为 {pairs.k_power.min():.2%} 至 {pairs.k_power.max():.2%}。'))"""),
        md("## 2　同一需求区间中的功率差异\n\n"
           "按 ρ 分箱后比较测点的功率比分布。这里每个合规配对贡献一次，分箱表内的模型数与扫描组数分别去重。"
           "代表曲线按原并发上限顺序连线，便于识别吞吐量回折、功率超过参考值以及相近 ρ 对应不同 k 的情形。"),
        code("""dist = pd.read_csv(root/'02_curve_analysis/k_distribution_by_load.csv').query("split=='all'").copy()
dist[['k_median','k_p10','k_p90']] *= 100
display(dist[['rho_bin','n_pairs','n_references','n_groups','n_models','k_p10','k_median','k_p90','k_above_one']].rename(
    columns={'rho_bin':'相对需求','n_pairs':'配对','n_references':'有效参考','n_groups':'扫描组','n_models':'模型',
             'k_p10':'k P10 (%)','k_median':'k 中位数 (%)','k_p90':'k P90 (%)','k_above_one':'k>1 配对'}).round(1).set_index('相对需求'))
def figure(name):
    display(Image(filename=str(root / 'figures' / (name + '.png')), width=1010))
figure('observed_curves')"""),
        md("## 3　哪些参考部署信息改善了跨模型预测？\n\n"
           "B0 恒取 k=1，B1 只输入 ρ，B2 加参考并发上限，B3 加基本模型和硬件信息，"
           "B4 使用 ρ 与完整 L1 参考特征，B5 使用 ρ 与完整 L3 参考特征。"
           "同一具体模型的所有派生配对均在同一个开发外折或历史确认集。候选和层级赢家按开发集结果锁定。"
           "按模型、组、参考曲线、配对逐层等权衡量误差。"),
        code("""assert pairs.groupby('model_id').split.nunique().max() == 1
assert pairs.query("split=='development'").groupby('model_id').outer_fold.nunique().max() == 1
display(Markdown('**开发集五折组成**'))
folds = pairs.query("split=='development'").groupby('outer_fold')
display(folds.agg(具体模型=('model_id','nunique'),扫描组=('scan_group_id','nunique'),
                  有效参考=('reference_curve_id','nunique'),非自配对=('pair_id','size')))
method_table = weighted[(weighted.split=='development') &
                        weighted.algorithm.isin(['constant','extra_trees'])].sort_values(['support','level'])
display(method_table[['support','candidate_id','k_MAE_pp','W_MAE','per_GPU_MAE_W']].round(3).set_index(['support','candidate_id']))
figure('level_comparison')
within = weighted.set_index(['support','split','candidate_id'])
def kmae(support,split,candidate):
    return within.loc[(support,split,candidate),'k_MAE_pp']
full_dev = lambda cand:kmae('full','development',cand)
display(Markdown(f"仅用 ρ 的 B1 Ridge 相对不修正基线，开发折外 k-MAE 降低 "
                 f"**{full_dev('B0_constant')-full_dev('B1_ridge'):.2f} 个百分点**。"
                 f"固定 ExtraTrees 和全量支持，B2 加入参考并发后比 B1 降低 "
                 f"{full_dev('B1_extra_trees')-full_dev('B2_extra_trees'):.2f} 个百分点，"
                 f"B3 加入基本模型及硬件信息后再降 {full_dev('B2_extra_trees')-full_dev('B3_extra_trees'):.2f} 个百分点。"))
display(Markdown(f"在 L3 参考支持上，同为 ExtraTrees，加入详细架构与工作负载后 B5 相对 B4 的"
                 f"开发 k-MAE 变化为 {kmae('L3_reference','development','B5_extra_trees')-kmae('L3_reference','development','B4_extra_trees'):+.2f}"
                 f" 个百分点，历史确认为 {kmae('L3_reference','confirmatory','B5_extra_trees')-kmae('L3_reference','confirmatory','B4_extra_trees'):+.2f}。"
                 "详细特征的增益随样本而异。"))"""),
        md("## 4　相对误差与独立绝对功率误差\n\n"
           "对同一条配对，独立功率预测是实测 Pᵣ × k̂。正偏差表示高估。"
           "绝对百分比误差的分母是目标点实测功率，平均每卡误差先按该实验 GPU 数归一化。"),
        code("""np.testing.assert_allclose(primary.P_hat_independent_W, primary.P_ref_total_W*primary.k_hat)
np.testing.assert_allclose(primary.error_W, primary.P_ref_total_W*(primary.k_hat-primary.k_power), atol=1e-9)
comparison = weighted[(weighted.support=='full') & weighted.candidate_id.isin(['B0_constant',method])]
display(comparison[['split','candidate_id','k_MAE_pp','k_RMSE_pp','k_Bias_pp','W_MAE','W_RMSE','W_Bias',
                    'W_MAPE_pct','W_MdAPE_pct','per_GPU_MAE_W','per_GPU_RMSE_W']].round(3).set_index(['split','candidate_id']))
cross = pd.crosstab(primary.k_power.gt(1),primary.k_hat.gt(1))
cross.index.name='实测 k>1'
cross.columns.name='预测 k>1'
display(cross)
figure('locked_predictions')
overs = primary.query("split=='confirmatory' and k_power>1")
display(Markdown(f"历史确认中，{len(overs)} 个目标点实测功率高于参考，锁定模型将其中 "
                 f"{(overs.k_hat>1).sum()} 个预测在参考之上。总体误差下降与这一类特殊工况的识别率需要分别阅读。"))"""),
        md("## 5　典型曲线与高误差反例\n\n"
           "下图把实测与预测放在同一参考部署下比较。圆点位置来自已有目标实验。"
           "通过并发及负荷坐标、功率比和总瓦数，可检查预测过峰、漏峰或把相邻点的差异估得过小的情况。"),
        code("""for name in ['case_typical','case_above_reference','case_high_error']:
    figure(name)
examples = pd.read_csv(root/'figures/source_data/example_index.csv')
display(examples[['example','reference_curve_id','C_ref','P_ref_total_W','Q_ref','W_MAE']].round(2))
shape = pd.read_csv(review/'shape_summary.csv').set_index('split').loc['confirmatory']
display(Markdown(f"历史确认有 {int(shape.n_shape_curves)} 条参考曲线满足形态诊断的点数要求。"
                 f"其中 {int(shape.n_measured_drop)} 条实测末端明显低于峰值，模型检出 {int(shape.n_detected_drop)} 条。"
                 "这些曲线共享原始运行和模型，计数按参考曲线解释。"))"""),
        md("## 6　适用范围\n\n"
           "模型输出是相对于给定参考部署的功率比。只在提供同一部署、同类工作负载实测参考功率时，"
           "独立瓦特误差才与此处的评价口径一致。固定生产并发上限、改变外部请求供给的迁移状态为 "
           "`not_yet_validated`。接近零需求、待机及未观测的参考配置需要独立测量。\n\n"
           "可筛选的数据见 `01_data/pair_data.xlsx`，锁定预测及逐候选指标见 "
           "`04_evaluation/prediction_results.xlsx`。完整协议、候选锁和逐点预测分别保存在 "
           "`00_protocol/model_protocol.json`、`03_modeling/candidate_lock.json` 和 `04_evaluation/predictions.parquet`。"),
    ]


def main():
    runtime=ROOT/".runtime/notebook"
    runtime.mkdir(parents=True,exist_ok=True)
    os.environ["IPYTHONDIR"]=str(runtime/"ipython")
    os.environ["JUPYTER_RUNTIME_DIR"]=str(runtime)
    from IPython.core.interactiveshell import InteractiveShell
    from IPython.utils.capture import capture_output
    from traitlets.config import Config
    config=Config()
    config.HistoryManager.hist_file=":memory:"
    shell=InteractiveShell.instance(config=config)
    nb=nbformat.v4.new_notebook(cells=notebook_cells(),metadata={
        "kernelspec":dict(name="python3",language="python",display_name="Python 3")})
    original=Path.cwd()
    os.chdir(ROOT)
    try:
        for count,cell in enumerate((c for c in nb.cells if c.cell_type=="code"),1):
            with capture_output() as captured:
                execution=shell.run_cell(cell.source,store_history=False)
            execution.raise_error()
            cell.execution_count=count
            for name in ("stdout","stderr"):
                stream=getattr(captured,name)
                if stream:
                    cell.outputs.append(nbformat.v4.new_output("stream",name=name,text=stream))
            for result in captured.outputs:
                payload={k:base64.b64encode(v).decode("ascii") if isinstance(v,bytes) else v for k,v in result.data.items()}
                cell.outputs.append(nbformat.v4.new_output("display_data",data=payload,metadata=result.metadata))
    finally:
        os.chdir(original)
    target=ROOT/"notebooks/relative_power_response.ipynb"
    target.parent.mkdir(exist_ok=True)
    nbformat.validate(nb)
    embedded=[base64.b64decode(out.data["image/png"]) for cell in nb.cells for out in cell.get("outputs",[])
              if "image/png" in out.get("data",{})]
    figure_names=["observed_curves","level_comparison","locked_predictions","case_typical","case_above_reference","case_high_error"]
    assert embedded==[(ROOT/"figures"/(name+".png")).read_bytes() for name in figure_names]
    nbformat.write(nb,target)
    exporter = HTMLExporter()
    exporter.exclude_input=True
    html,_=exporter.from_notebook_node(nb,resources={"metadata":{"name":"较低请求吞吐量下的 GPU 相对功率"}})
    html=html.replace('<html lang="en">','<html lang="zh-CN">')
    target.with_suffix(".html").write_text(html,encoding="utf-8")
    class EmbeddedFigures(HTMLParser):
        def __init__(self):
            super().__init__()
            self.count = 0
        def handle_starttag(self, tag, attrs):
            if tag=="img" and dict(attrs).get("src","").startswith("data:image/png;base64,"):
                self.count += 1
    parser=EmbeddedFigures()
    parser.feed(html)
    images=parser.count
    assert images==6
    print(f"{sum(c.cell_type=='code' for c in nb.cells)} code cells executed; {images} embedded figures")


if __name__=="__main__":
    main()
