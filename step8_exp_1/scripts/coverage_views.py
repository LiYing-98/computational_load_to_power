"""Generate the one-way Task A viewing workbook and execute the read-only notebook."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"02_task_A_coverage"


def workbook():
    from research_workbook import write_workbook
    names={
        "覆盖统计":"coverage_summary","主分类与形态":"scan_group_classification",
        "直接工况点":"saturation_point_membership","相邻并发":"adjacent_C_metrics",
        "阈值敏感性":"sensitivity_summary","同并发多次运行":"repeated_cap_sensitivity",
        "末端与峰值":"basic_scan_summary","填充率":"fill_summary","图件索引":"figure_index"}
    frames={tab:pd.read_csv(OUT/(name+".csv")) for tab,name in names.items()}
    overview=frames["覆盖统计"]
    key=["all_groups","strong_group","strong_near_peak","strong_decline_point","direct_evidence"]
    face=overview[overview.dimension.isin(["all","split"])&overview.category.isin(key)].copy()
    face.category=face.category.map(dict(zip(key,["全部冻结样本","强证据组","强组近峰点",
                                                 "强组峰后低点","直接证据点"])))
    face.value=face.value.map({"all":"全部","development":"开发","confirmatory":"历史确认"})
    face=face[["value","category","groups","total_groups","models","total_models","rows","total_rows"]]
    face.columns=["数据范围","工况","组数","总组数","模型数","总模型数","运行数","总运行数"]
    write_workbook(OUT/"coverage_summary.xlsx",{"覆盖概览":face,**frames})


def notebook():
    import nbformat
    from nbconvert import HTMLExporter
    md,code=nbformat.v4.new_markdown_cell,nbformat.v4.new_code_cell
    cells=[
        md("# 并发扫描中的经验功率覆盖\n\n"
           "在 72 个扫描组中，32 组覆盖平台或有多个测点支持的峰后下降。"
           "归入这些组的 302 条记录包含低并发工况，直接的近峰或下降证据来自 158 个测点。"
           "下面复核组和测点两种分母，并展示现有预测模型能否反映这些形态。"),
        code("""from pathlib import Path
import json
import numpy as np
import pandas as pd
from IPython.display import display, Image
root = Path.cwd()
if root.name == 'notebooks': root = root.parent
data = root / '01_data'
results = root / '02_task_A_coverage'
def csv(name): return pd.read_csv(results / (name + '.csv'))
runs = pd.read_parquet(data / 'run_master.parquet')
stable = pd.read_parquet(data / 'stable_run_master.parquet')
groups = csv('scan_group_classification')
points = csv('saturation_point_membership')
assert set(stable.paper_row_id) == set(points.paper_row_id)
assert np.allclose(stable.P, stable.steady_state_energy_joules / stable.steady_state_duration_seconds)
print(f'文本 {len(runs)} 行；冻结 {len(stable)} 行；官方排除 {len(runs)-len(stable)} 行')
display(stable.groupby('split').agg(冻结运行=('paper_row_id','size'), 具体模型=('model_id','nunique'), 扫描组=('scan_group_id','nunique')))"""),
        md("## 配置分组与并发填充\n\n"
           "每组固定模型、GPU、数量、精度、并行设置、任务和 seed，组内按 C 扫描。多个 C 可能有不同请求重复次数；保留同 C 原始记录。"
           "B/C 表示平均运行序列数与配置上限之比。实测总功率 P 从官方 GPU 稳态能耗除以窗口时长得到。"),
        code("""display(csv('basic_scan_summary').T.rename(columns={0:'计数'}))
display(csv('fill_summary').query("dimension=='all'")[['minimum','p05','median','mean','maximum','below_99_rows','below_95_rows','below_85_rows']].round(5))
print('同一 C 有多条冻结记录的组')
display(stable[stable.duplicated(['scan_group_id','C'],keep=False)][['scan_group_id','paper_row_id','C','num_request_repeats','P','B','Q']].round(3))"""),
        md("## 从实测曲线识别覆盖区\n\n"
           "平台要求较高并发段有连续三点达到组内峰值 95%，并发跨度至少 2 倍，功率极差比例不超过 5%，端点弹性绝对值不超过 0.075。"
           "强下降要求内部峰后至少两个测点低于或等于峰值 95%，其中包括最大 C 的末端。少于 4 个不同 C 时保留有限证据。"),
        code("""summary = csv('coverage_summary')
tab = summary[summary.dimension.isin(['all','split'])]
display(tab.pivot(index='category',columns='value',values='groups'))
display(tab[tab.category=='direct_evidence'][['value','rows','total_rows','groups','total_groups','models','total_models']].set_index('value'))
display(Image(filename=str(root/'figures/task_A/coverage_by_split.png'),width=730))"""),
        md("## 同一类填充水平可以出现不同功率形态\n\n"
           "以下用 H100 平台与 B200 峰后下降展示六个指标。共享横轴为真实数值的对数刻度。虚线是冻结 Candidate_L1，"
           "实线是进入 Step 8 的测点；空心点为排除样本。观察吞吐量在功率趋缓或下降时是否同步变化。"),
        code("""cases = ['SG_aa7effde7621','SG_68425777ae57']
for gid in cases:
    g = groups.set_index('scan_group_id').loc[gid]
    print(g.model_id, g.gpu_model, g.split, '| 实测', g.primary_class, '| L1', g.L1_primary_class)
    display(Image(filename=str(root/f'figures/task_A/{gid}.png'),width=940))
display(points[points.scan_group_id.isin(cases) & points.C.isin([128,192,256,3072])][
    ['scan_group_id','paper_row_id','C','P','p','Q','B','r_B','L1_total_W','prediction_scope']].round(3))"""),
        md("## 对识别阈值的依赖\n\n"
           "每次改变一个工程判据，三个功率阈值同步作用于近峰带、区间极差和尾降。"
           "真实平台和峰值位置的判定还受并发扫描范围和步长限制。"),
        code("""display(csv('sensitivity_summary').query("population=='all'")[['scenario','strong_groups','plateau_flags','strong_decline_flags','strong_direct_rows']])
ex = runs.loc[~runs.is_stable,'unstable_reason'].str.split(':').str[0]
display(ex.value_counts().rename('排除行数').to_frame())
display(pd.crosstab(groups.primary_class, groups.L1_primary_class))"""),
        md("## 怎样使用这些证据\n\n"
           "训练数据里有 131 条直接证据，历史确认数据有 27 条。1×B200 的 GPT-OSS-120B 在功率从峰值下降的同时请求速率仍可上升。"
           "固定上限的生产供给行为、具体瓶颈和绝对硬件极限均需额外观测。"
           "所有组图见 `02_task_A_coverage/figure_index.csv`，重算规则与阈值在 `00_protocol/coverage_rules.json`。"),
    ]
    runtime=ROOT/"reproducibility/.runtime_task_A_notebook"
    runtime.mkdir(parents=True,exist_ok=True)
    os.environ["IPYTHONDIR"]=str(runtime/"ipython")
    os.environ["JUPYTER_RUNTIME_DIR"]=str(runtime)
    from IPython.core.interactiveshell import InteractiveShell
    from IPython.utils.capture import capture_output
    from traitlets.config import Config
    import base64
    config=Config()
    config.HistoryManager.hist_file=":memory:"
    shell=InteractiveShell.instance(config=config)
    nb=nbformat.v4.new_notebook(cells=cells,metadata={"kernelspec":dict(name="python3",language="python",display_name="Python 3")})
    # Execute every cell in one local IPython session. This avoids kernel discovery
    # and localhost ports while preserving the original notebook's rich MIME output.
    prior=Path.cwd()
    os.chdir(ROOT)
    try:
        for count,cell in enumerate((c for c in nb.cells if c.cell_type=="code"),1):
            with capture_output() as captured:
                execution=shell.run_cell(cell.source,store_history=False)
            execution.raise_error()
            cell.execution_count=count
            for name in ("stdout","stderr"):
                value=getattr(captured,name)
                if value:
                    cell.outputs.append(nbformat.v4.new_output("stream",name=name,text=value))
            for rich in captured.outputs:
                payload={k:base64.b64encode(v).decode("ascii") if isinstance(v,bytes) else v for k,v in rich.data.items()}
                cell.outputs.append(nbformat.v4.new_output("display_data",data=payload,metadata=rich.metadata))
    finally:
        os.chdir(prior)
    target=ROOT/"notebooks/task_A_coverage.ipynb"
    target.parent.mkdir(exist_ok=True)
    nbformat.validate(nb)
    nbformat.write(nb,target)
    html,_=HTMLExporter().from_notebook_node(nb)
    target.with_suffix(".html").write_text(html,encoding="utf-8")
    assert html.count("data:image/png;base64,")>=3


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--view",choices=["notebook","workbook","both"],default="both")
    choice=parser.parse_args().view
    if choice in ("notebook","both"): notebook()
    if choice in ("workbook","both"): workbook()
