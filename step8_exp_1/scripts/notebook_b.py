"""Build, execute and export the variable-load research notebook."""
import json
import os
import sys
from pathlib import Path
from sources import ROOT

RUNTIME = ROOT / ".runtime/notebook_B"
RUNTIME.mkdir(parents=True,exist_ok=True)
os.environ.update(PYTHONDONTWRITEBYTECODE="1", MPLCONFIGDIR=str(RUNTIME/"mpl"),
                  JUPYTER_RUNTIME_DIR=str(RUNTIME), IPYTHONDIR=str(RUNTIME/"ipython"),
                  JUPYTER_CONFIG_DIR=str(RUNTIME/"jupyter"))
import nbformat
from nbconvert import HTMLExporter
from IPython.core.interactiveshell import InteractiveShell
from IPython.utils.capture import capture_output
from traitlets.config import Config
import ast
import base64


def main():
    cells = []
    def md(s): cells.append(nbformat.v4.new_markdown_cell(s.strip()))
    def code(s):
        source = s.strip()
        last = ast.parse(source).body[-1]
        if isinstance(last, ast.Expr) and not ast.get_source_segment(source,last).startswith(("display(", "plt.close(")):
            lines = source.splitlines()
            source = "\n".join(lines[:last.lineno-1]+["display("+ "\n".join(lines[last.lineno-1:]) +")"])
        cells.append(nbformat.v4.new_code_cell(source))
    md("""# 变需求情景下的 GPU 稳态功率
**ML.ENERGY V3 · Step 8 Expansion 1 · 任务 B**

充分供应下改变并发上限，可以产生不同的吞吐量和功率。这里逐步复算代理负荷、查看多值现象，再检验对未见具体模型的功率预测。开发集选择了完整 L1 特征与相对吞吐量驱动的 ExtraTrees。在历史保留模型上，引入负荷修正降低了全量代理配对的平均绝对误差。实际接口还有基于开发样本的覆盖检查。""")
    code("""from pathlib import Path
import json
import pandas as pd
import numpy as np
from IPython.display import display
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from io import BytesIO
from IPython.display import Image
root = Path.cwd()
if not (root / '01_data').is_dir():
    root = root.parent if root.name == 'notebooks' else root / 'step8_exp_1'
b = root / '03_task_B_curves'
m = root / '04_task_B_modeling'
stable = pd.read_parquet(root / '01_data/stable_run_master.parquet').set_index('paper_row_id')
pairs = pd.read_parquet(b / 'normalized_pair_master.parquet')
nonself = pairs.loc[~pairs.is_reference_anchor].copy()
source = nonself[['point_paper_row_id', 'ref_paper_row_id']]
for field, ratio in [('Q','rho_request'), ('P','k_power')]:
    reconstructed = source.point_paper_row_id.map(stable[field]) / source.ref_paper_row_id.map(stable[field])
    np.testing.assert_allclose(reconstructed, nonself[ratio], rtol=1e-12)
assert (nonself.C_point < nonself.C_ref).all()
nonself.groupby('split').agg(配对=('pair_id','size'),参考=('reference_curve_id','nunique'),
                              扫描组=('scan_group_id','nunique'),模型=('model_id','nunique'))""")
    md("""## 从两条实测记录构造一个需求情景

在同组内选择一个实际生产参考并发 C_ref，以该并发充分供应时的总功率、估计请求速率为分母。每个较小 C 的运行产生一个点。ρ = Q_point / Q_ref，k = P_point / P_ref。自参考点为 (1,1)，独立留作边界检查。一个源运行可能被多个配对共享。""")
    code("""example = pairs.loc[(pairs.model_id=='openai/gpt-oss-120b') & (pairs.gpu_model=='B200')
                    & (pairs.gpu_count==1) & (pairs.task=='gpqa') & pairs.C_ref.isin([256,3072])]
example.loc[example.C_point.isin([8,256,1024,3072]), ['ref_paper_row_id','point_paper_row_id','C_ref','C_point',
            'Q_ref','Q_point','P_ref_total_W','P_point_total_W','rho_request','k_power']].round(3)""")
    code("""fig, axes = plt.subplots(1,2,figsize=(9,3.8),sharey=True,layout='constrained')
for ax,(cap,g) in zip(axes,example.groupby('C_ref')):
    g = g.sort_values('C_point')
    ax.axhline(1,color='#aaaaaa',lw=0.8)
    ax.axvline(1,color='#aaaaaa',lw=0.8)
    ax.plot(g.rho_request,g.k_power,'o-',color='#276579',ms=4)
    for row in g.itertuples():
        if row.C_point in (8,256,1024,3072):
            ax.annotate(f'{row.C_point}',(row.rho_request,row.k_power),xytext=(0,6),textcoords='offset points')
    ax.set(title=f'Reference C = {cap}',xlabel='Relative request throughput',ylim=(0.62,1.52))
axes[0].set_ylabel('Relative GPU power')
buffer = BytesIO()
fig.savefig(buffer,format='png',dpi=115)
display(Image(data=buffer.getvalue()))
plt.close(fig)""")
    md("""相同硬件与任务，C_ref 改变后读图含义也改变。C_ref=3072 时，较小并发可以取得更高功率，曲线还会沿横轴折回。连线按实际 C 排列。""")
    md("""## 哪些需求范围有数据

下表列出不同负荷区间的分母。每一格只包含真实非自配对点；分位数按配对计，较长扫描贡献更多点。""")
    code("""support = pd.read_csv(b / 'load_support_summary.csv').query("scope == 'all'")
support[['rho_bin','n_pairs','n_curves','n_groups','n_models','rho_min','rho_max','k_median']].round(3)""")
    code("""amb = pd.read_csv(b / 'ambiguity_cases.csv')
amb.loc[(amb.delta_rho_abs<=0.02) & (amb.delta_k_abs>=0.05)].nlargest(5,'delta_k_abs')[
    ['model_id','C_ref','C_a','C_b','rho_a','rho_b','k_a','k_b','delta_P_abs_W']].round(3)""")
    md("""## 同一批配对上的功率修正比较

四个预设候选包括常数 1、全局线性样条、含参考条件交互项的回归、完整部署条件下的 ExtraTrees。候选按具体模型隔离的开发集五折 OOF 选择。均值按模型、扫描组、参考、配对逐层等权。理想参考功率误差使用实测 P_ref，端到端误差使用原 Step 8 L1 的参考功率预测。D1 在端到端预测中额外知道目标并发。""")
    code("""scores = pd.read_csv(m / 'model_results.csv').query("weighting == 'hierarchical'")
scores[['split','method','n_pairs','n_models','k_MAE_pp','oracle_W_MAE','end_W_MAE',
        'end_W_MdAPE_pct','end_W_per_GPU_MAE']].round(2)""")
    md("""## 接口可以在哪些点出数

全量离线表检验相同配对的估计误差。实际接口还要核验参考配置及相对负荷在训练数据中的覆盖。下表在接口会提供数值的相同配对上比较 M0 与锁定方法。""")
    code("""api = pd.read_csv(m / 'api_supported_scores.csv')
api[['split','method','returned_pairs','all_pairs','returned_pct','n_models','k_MAE_pp','end_W_MAE']].round(2)""")
    md("""### 两次实际调用

从保存的部署 JSON 读取事前参数和情景 ρ，调用冻结接口，并与交付的示例结果逐项核对。第二例的参考配置功率低于同组观测峰值。两个例子来自开发样本，展示接口算术。""")
    code("""import sys
sys.path.insert(0,str(root / 'scripts'))
from predict_power import predict_variable_power
calls = []
for filename in ('monotone','reference_below_observed_peak'):
    request = json.loads((m/'examples'/f'{filename}.json').read_text(encoding='utf-8'))
    result = predict_variable_power(**request)
    saved = json.loads((m/'examples'/f'{filename}_result.json').read_text(encoding='utf-8'))
    np.testing.assert_allclose(result['predicted_power_W'], saved['predicted_power_W'])
    calls.append({'C_ref':request['max_num_seqs'], 'rho':request['relative_request_load'],
                  **{k:result[k] for k in ('gpu_count','reference_power_W','power_multiplier','predicted_power_W')}})
pd.DataFrame(calls).round(3)""")
    md("""## 已观测到的自然对照与生产验证

现有 694 份客户端记录的外部请求供应设定均为 inf。筛选同组不同并发、实际 B 与估计 Q 同时接近的配对，可以检查它们的功率差。要识别固定部署的供给效应，还需要在同一 C 下改变外部到达率。""")
    code("""e = pd.read_csv(root / '05_transfer_validation/equivalence_evidence.csv')
screen = json.loads((root / '05_transfer_validation/screening_denominators.json').read_text())
display(pd.Series(screen).to_frame('实测计数'))
display(e.loc[e.meets_5pct,['model_id','C_low','C_high','delta_B_abs','delta_Q_abs','delta_P_abs_W','both_stable']]
          .nlargest(4,'delta_P_abs_W').round(3))""")
    md("""**规划使用边界。** 将 ρ 作为事前给定的相对参考吞吐量情景。若以绝对请求率换算，还需要相应配置下的参考吞吐量，并核查排队、流失与流量平衡。低负荷待机、突发供给和过载状态需通过固定 C 的开放到达率实验验证。具体布置见 reports/production_transfer_validation.md。""")
    nb=nbformat.v4.new_notebook(cells=cells,metadata={"kernelspec":{"name":"python3","language":"python","display_name":"Python 3"}})
    cfg=Config()
    cfg.HistoryManager.hist_file=":memory:"
    shell=InteractiveShell.instance(config=cfg)
    os.chdir(ROOT)
    for i,cell in enumerate((c for c in nb.cells if c.cell_type=="code"),1):
        with capture_output() as captured:
            result=shell.run_cell(cell.source,store_history=False)
        result.raise_error()
        cell.execution_count=i
        for channel in ("stdout","stderr"):
            if getattr(captured,channel):
                cell.outputs.append(nbformat.v4.new_output("stream",name=channel,text=getattr(captured,channel)))
        for rich in captured.outputs:
            data={k:base64.b64encode(v).decode("ascii") if isinstance(v,bytes) else v for k,v in rich.data.items()}
            cell.outputs.append(nbformat.v4.new_output("display_data",data=data,metadata=rich.metadata))
    nbformat.validate(nb)
    dest=ROOT/"notebooks/task_B_variable_load.ipynb"
    dest.parent.mkdir(exist_ok=True)
    nbformat.write(nb,dest)
    exporter=HTMLExporter()
    exporter.exclude_input=True
    exporter.exclude_input_prompt=True
    exporter.exclude_output_prompt=True
    html,_=exporter.from_notebook_node(nb)
    dest.with_suffix(".html").write_text(html,encoding="utf-8")
    print(dest, sum(c.cell_type=="code" for c in nb.cells))


if __name__=="__main__":
    main()

