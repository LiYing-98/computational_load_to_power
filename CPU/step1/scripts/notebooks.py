"""Execute the two self-contained review notebooks against frozen tables and embed real charts."""
import os
import sys
import base64
from pathlib import Path
import asyncio
import re
from io import BytesIO
from history import ROOT, save, REP
from PIL import Image

if sys.platform=='win32':
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
SCRATCH=ROOT/'.runtime'/'jupyter'
for name in ['JUPYTER_RUNTIME_DIR','IPYTHONDIR','MPLCONFIGDIR','JUPYTER_CONFIG_DIR','JUPYTER_DATA_DIR']:
    path=SCRATCH/name
    path.mkdir(parents=True,exist_ok=True)
    os.environ[name]=str(path)
os.environ['PYTHONDONTWRITEBYTECODE']='1'
os.environ['PYTHONUTF8']='1'
import nbformat as nb
from nbclient import NotebookClient
from nbconvert import HTMLExporter

OUT=ROOT/'notebooks'
md=nb.v4.new_markdown_cell
code=nb.v4.new_code_cell
initial="""from pathlib import Path
import pandas as pd
import numpy as np
import json, hashlib
from IPython.display import display, Image
root = Path.cwd().resolve()
if not (root/'01_data').is_dir():
    root = root.parent
read = lambda name: json.loads((root/name).read_text(encoding='utf-8'))
def table(folder, name):
    return pd.read_csv(root/folder/(name+'.csv'), float_precision='round_trip')
def plot(name):
    display(Image(filename=str(root/'figures'/(name+'.png')), width=1040, embed=True))
gate = read('01_data/measurement_gate.json')
ledger = root/'01_data/paired_run_master.parquet'
assert hashlib.sha256(ledger.read_bytes()).hexdigest() == gate['data_sha256']
all_runs = pd.read_parquet(ledger)
stable = all_runs.loc[all_runs.eligible_proxy].copy()
assert set(stable.run_id) == set(gate['eligible_run_ids'])
assert gate['proxy_status'] == 'proxy_only' and gate['n_verified'] == 0
B, C, D = '02_cpu_contribution', '03_cpu_gpu_association', '05_evaluation'
pd.options.display.float_format = '{:,.4f}'.format
print(f'proxy_only | {len(stable)} 次稳定运行 | {stable.model_id.nunique()} 个模型 | {stable.scan_group_id.nunique()} 个扫描组')"""


def fig(name,desc):
    return [md(desc),code(f"plot('{name}')")]


def measurement():
    return [
      md("""# 01　从原始测量到功率贡献

**本次只能估计 zone 0+2 的代理量。** 采用官方稳态窗口，每行对应一次真实的文本推理运行。H100 样本中该代理功率相对集中，而它在代理加 GPU 中的份额随配置变化很大。缺少主机级域名和拓扑，真实 CPU package 功率仍待核实。

## 数据与方法

读取 01_data 中的测量裁决与 Parquet 账本，经哈希校验后复算。这里的 GPU 功率是可见卡的聚合实测值。后续全样本描述在开发选择与历史评分冻结后生成。"""),
      code(initial),
      md("### 身份与覆盖\n\n以十字段运行键和原始路径进行一对一检查。两批数据的采集日期没有重叠，不能单独归因于 GPU 型号。"),
      code("""assert all(all_runs[k].is_unique for k in ['run_key','metadata_path','results_path','run_id'])
display(all_runs.groupby(['gpu_model','is_stable']).agg(
    运行=('run_id','size'),模型=('model_id','nunique'),有记录=('P_proxy_W','count'),
    纳入主集=('eligible_proxy','sum'),日期起=('date_day','min'),日期止=('date_day','max')))
print('原始 GPU 与冻结标签最大偏差 (W)',all_runs.max_gpu_diff_W.max())"""),
      *fig('01_coverage','覆盖流程中 V 和 P 代表不同的证据等级。B200 的缺失值保留为空，非稳定记录单列。'),
      md("### 窗口和测量域\n\nZeus 的同一个 Measurement 内，各域共用经过时间。能量以 J 表示，单位时间内的平均功率为 W。轻量记录缺少原始时间线，无法审核亚秒级读数错位。下表可按证据 ID 回查版本与源码行号。"),
      code("""ev = table('01_data','zone_evidence_matrix')
display(ev[['evidence_id','domain','decision','evidence']])
z = all_runs.loc[all_runs.steady_paired]
display(z[['steady_zone0_W','steady_zone1_W','steady_zone2_W','P_proxy_W','steady_three_zone_diag_W','steady_dram_diag_W']].median().rename('中位数 W').to_frame())"""),
      *fig('02_zones','这张图覆盖所有有读数的运行。索引 1 没有相应 DRAM 子区，功率量级也突出。量级本身无法识别物理域。'),
      md("## 主集结果\n\n按运行先计算两个比值，再取分位数。代理/GPU 可以超过 100%。代理/(代理+GPU) 的分母只包括这两个观测量。"),
      code("""p = (stable.steady_zone0_J + stable.steady_zone2_J) / stable.steady_duration_s
g = stable.steady_gpu_J / stable.steady_duration_s
for actual,expected in [(p,stable.P_proxy_W),(g,stable.P_GPU_W),
                        (p/g,stable.proxy_to_gpu),(p/(p+g),stable.proxy_share)]:
    np.testing.assert_allclose(actual, expected, rtol=1e-10)
summary = table(B,'distribution_summary').query("split=='all' and weighting=='run_equal'")
display(summary[['metric','unit','n_valid','mean','sd','p10','median','p90','min','max']])"""),
      *fig('03_distribution','横向比较功率与比值的离散程度。分母 GPU 总功率跨度较大，固定比例可能失真。'),
      *fig('04_by_gpu','卡数增加时，GPU 分母的变化幅度远大于代理功率中位数的移动。不同部署的构成会影响这个比较。'),
      md("### 同组并发与补充口径\n\nC 是服务配置的并发上限。组内极差和 CV 描述不同运行窗口均值的差异。改变重复次数可能影响缓存和窗口时长，故保留同 C 的独立记录。"),
      code("""variability = table(B,'scan_group_variation')
display(variability.groupby('tier').agg(组数=('scan_group_id','size'),代理极差中位_W=('proxy_range_W','median'),
    代理相对极差中位=('proxy_relative_range','median'),GPU相对极差中位=('gpu_relative_range','median')))
supp = table(B,'supplemental_summary').query("metric=='P_proxy_W' and weighting=='run_equal'")
display(supp[['cohort','window','unstable_reason','n_runs','n_models','p10','median','p90']])"""),
      md("## 研究判断\n\n相同配置内的变化通常小于跨配置差异。用全局固定值、按卡数分别取固定值，以及引入实测 GPU 功率的映射作配对对照，可以区分配置自身和 GPU 功率提供的信息。第二册给出外折及历史留出结果。")
    ]


def association():
    return [
      md("""# 02　部署间差异与简单映射

**按卡数分层的固定代理基载 M4a 是当前优先基线。** 总体负相关在同部署内大幅减弱。以下评价仅覆盖 H100 批次的 zone 0+2 代理量，历史留出只有 5 个模型，未覆盖 4 卡组合。

## 数据与方法

对同一批主要扫描组分别比较原始点、组均值和组内偏差。重复运行归入同一扫描组，组均值只用于描述性分析。映射评价复用已冻结的外折与历史预测。"""),
      code(initial),
      *fig('09_measured','### 总体与按卡数的散点\n\n单点表示一次实测，图中 GPU 功率的宽量程与卡数分层同时出现。'),
      md("### 保持组的构成一致\n\n主要证据要求至少四个不同并发上限且 GPU 有效跨度达到协议要求。对每组分别减去两个功率的组均值，重新计算组内相关。"),
      code("""points = table(C,'scan_points').query("tier=='primary'")
kw = ['P_GPU_W','P_proxy_W']
avg = points.groupby('scan_group_id')[kw].mean()
center = points[kw] - points.groupby('scan_group_id')[kw].transform('mean')
corr = lambda df: df[kw].corr().iloc[0,1]
result = pd.Series({'global':corr(stable), 'matched_pooled':corr(points),
                    'between':corr(avg), 'within':corr(center)})
ci = table(C,'model_cluster_bootstrap').query("split=='all' and metric=='pearson'").set_index('level')
np.testing.assert_allclose(result,ci.loc[result.index,'estimate'])
display(ci.loc[result.index,['n_runs','n_models','n_scan_groups','estimate','p025','p975']])"""),
      *fig('10_within_between','组间每个点对应一个扫描组，组内每个点对应一次运行。按具体模型整簇抽样的描述区间未涵盖平台偏差。'),
      *fig('12_scan_examples','### 同一部署随并发上限的实测曲线\n\n示例由组内 CV、正相关、弱相关和误差选出。曲线沿 C 排序。Q 为估计请求吞吐量，不能据这些实验判定固定部署下外部到达率变化的结果。'),
      md("## 锁定和逐条复算\n\n按 model_id 继承五折。先锁定开发集候选，再将各候选用全开发集拟合。读取无标签历史预测，核对 SHA-256 和时间，最后核对评分表。"),
      code("""M = root/'04_mapping_modeling'
lock = read('04_mapping_modeling/candidate_lock.json')
receipt = read('04_mapping_modeling/confirmatory_prediction_receipt.json')
frozen = M/receipt['file']
assert receipt['lock_sha256'] == hashlib.sha256((M/'candidate_lock.json').read_bytes()).hexdigest()
assert receipt['sha256'] == hashlib.sha256(frozen.read_bytes()).hexdigest()
assert lock['frozen_utc'] < receipt['frozen_utc']
assert not set(['P_proxy_W','error_W','delta']).intersection(pd.read_parquet(frozen).columns)
sc = pd.read_parquet(root/D/'scored_predictions.parquet')
assert not sc.duplicated(['candidate','run_id']).any()
sc['AE'] = (sc.prediction_W-sc.P_proxy_W).abs()
np.testing.assert_allclose(sc.AE/(sc.P_proxy_W+sc.P_GPU_W),sc.delta)
recheck = sc.groupby(['split','candidate','model_id']).AE.mean().groupby(level=[0,1]).mean()
score = table(D,'metrics').query("weighting=='model'").set_index(['split','candidate']).sort_index()
np.testing.assert_allclose(recheck.sort_index(),score.mae_W)
print('开发集外折最低误差候选',lock['lowest_oof'])
display(score[['n_runs','n_models','mae_W','bias_W','rmse_W','delta_mean','delta_p95','in_range_coverage']])"""),
      *fig('13_model_comparison','M0 为全局常数，M1 过原点，M2 有截距，M3 允许一个折点，M4a 仅用卡数，M4b 再加入一条共同斜率。固定比例的误差最大。'),
      *fig('14_delta','δ 为绝对误差除以实测代理量与实测 GPU 功率之和。阈值用于敏感性分析，不能当作整机验收精度。'),
      *fig('17b_actual_vs_predicted_development','### 开发集外折\n\n排除量程特别大的 M1 后展示五个候选的全部点，按相同尺度检查系统性偏差。M1 的对照见目录中 17 主图。'),
      *fig('18b_actual_vs_predicted_confirmatory','### 历史留出\n\n历史样本已经参与过早期研究，不能视为首次盲测。数值相近的 M4b 仍作为预设对照。'),
      *fig('19_residuals','### 残差与失败工况\n\n误差取预测减实测代理。负值表示低估。检查高功率条件及大误差在配置中的集中情况。'),
      code("""fail = sc.query("candidate=='M4a' and split=='confirmatory'").nlargest(5,'AE')
display(fail[['paper_row_id','model_id','num_gpus','max_num_seqs','P_GPU_W','P_proxy_W','prediction_W','error_W','delta']])"""),
      md("## 研究判断\n\n按卡数估计代理基载降低了跨模型平均误差。给定卡数后，增加实测 GPU 功率并未带来可重复的增益。两卡下仍有持续低估，需要补齐原始主机拓扑和独立平台证据，再决定是否研究其他事前变量。")
    ]


def execute(name,cells):
    book=nb.v4.new_notebook(cells=cells,metadata={'kernelspec':dict(name='python3',display_name='Python 3',language='python')})
    nb.validate(book)
    NotebookClient(book,kernel_name='python3',timeout=180,resources={'metadata':{'path':str(OUT)}}).execute()
    nb.validate(book)
    nb.write(book,OUT/(name+'.ipynb'))
    exporter=HTMLExporter(template_name='lab')
    exporter.exclude_input_prompt=True
    exporter.exclude_output_prompt=True
    exporter.require_js_url=''
    exporter.mathjax_url=''
    text,_=exporter.from_notebook_node(book)
    text=re.sub(r'<script\b[^>]*>.*?</script>','',text,flags=re.I|re.S)
    text=re.sub(r'<link\b[^>]*href="https?://[^>]*>', '',text,flags=re.I)
    style='<style>body{max-width:1160px;margin:0 auto;padding:2rem 4%;color:#20374b}p,li{font-size:16px;line-height:1.8}img{max-width:100%;height:auto}h1,h2,h3{color:#173c52}table{font-variant-numeric:tabular-nums}</style>'
    text=text.replace('</head>',style+'</head>')
    (OUT/(name+'.html')).write_text(text,encoding='utf8')
    outputs=[o for c in book.cells if c.cell_type=='code' for o in c.outputs]
    assert not any(o.output_type=='error' for o in outputs)
    assert all(c.execution_count for c in book.cells if c.cell_type=='code')
    imgs=[o.data['image/png'] for o in outputs if 'image/png' in o.get('data',{})]
    for img in imgs:
        Image.open(BytesIO(base64.b64decode(img))).verify()
    assert len(imgs)==text.count('src="data:image/png;base64,') and imgs
    assert not re.search(r'<(?:img|script)[^>]+src="(?!data:)',text)
    return dict(name=name,executed_cells=sum(c.cell_type=='code' for c in book.cells),embedded_png=len(imgs),
                html_bytes=(OUT/(name+'.html')).stat().st_size,errors=0)


if __name__=='__main__':
    receipt=[execute('01_measurement_and_contribution',measurement()),execute('02_association_and_mapping',association())]
    save(REP/'notebook_checks.json',receipt)
    print(receipt)
