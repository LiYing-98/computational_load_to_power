# S8R2.1 · GPU 参考功率接口与 JointPower 交接

> **GitHub 审查版**　[精度分析](analysis.md) · [验收回执](evidence/acceptance.json) · [公开文件清单](evidence/github_manifest.json) · [检索与工作区摘要](evidence/publication_summary.json)
>
> 本页的运行命令适用于保有冻结权重的本地工作区。公开版省略模型二进制、缓存及本机路径明细，保留原始研究数据摘要及回执。原交付清单记录本地文件，核对本次上传请使用公开文件清单。

**新版六层统一输出单部署 GPU 卡组稳态平均功率。** 仅 L3 换为预测卡组平均每卡功率的随机森林，其他五层的原权重和预处理保持冻结。原科研 L3-T 保留。

在已被既往研究使用的 107 条固定确认工况上，L3 的总功率 MAE 从 127.58 W 升到 164.79 W，平均绝对相对误差从 8.69% 升到 10.55%。8 卡组 17 条的绝对误差均变大。单卡化解除固定总量上限的同时，现有观测范围内误差增大。生产规划应优先复测 Qwen3-235B 的 8 卡高估和 gpt-oss-120b 在 B200 上的低估。16～64 卡仅做合成计量检查。参见 [研究报告](analysis.md)、[分组指标](analysis/metrics.csv)、[专项审查](review.md) 和 [总验收回执](evidence/acceptance.json)。

## JointPower 如何接入

从本地仓库根目录运行。保留 `step8` 的包结构，以便 joblib 找到冻结流水线的类。当前环境为 Python 3.12.14，使用 `step4/.venv`，冻结引擎将 `step5/.packages` 追加到搜索路径。依赖版本逐项记录在 [预注册文件](model/prefit.json) 的 `environment`，与 [原版本表](../12_reproducibility/modeling_package_versions.json) 一致。核心版本为 scikit-learn 1.7.2、pandas 3.0.1、NumPy 2.3.4、joblib 1.6.0、XGBoost 3.0.5、CatBoost 1.2.8。复算图表还需本地 Matplotlib 与中文字体。使用已核对的本地环境，无须安装或下载数据。

```powershell
$py = '.\step4\.venv\Scripts\python.exe'
& $py -B -X utf8 -m step8.revision_2.predict --level L3 --input step8/revision/examples/L3.json
```

```python
from pathlib import Path
import pandas as pd
from step8.revision_2.predict import ReferencePower, load_input

row = load_input(Path("step8/revision/examples/L3.json"))
model = ReferencePower("L3")
result = model.predict(row)
print(result[["level", "fit_id", "target", "native", "total_w", "physically_positive"]])
batch = model.predict(pd.concat([row, row], ignore_index=True))
if not batch.physically_positive.all():
    raise ValueError("请核查输入和原始模型响应，禁止将非正值作为参考功率")
reference_w = batch["total_w"]
```

本地双卡示例返回 `L3`、`F_50745942c01f83988fbb2ce1`、`G-perGPU`、`510.17046869785804` W/GPU、`1020.3409373957161` W、`True`。两行重复输入分别得到相同的 1020.3409373957161 W，索引与顺序保留。旧版 `from step8.revision.predict import ReferencePower` 仍把 L3 绑定到 `F_95000eccb96da47b4fe1d005`，其 `native` 已经是总 W。新旧导入路径不能混用。

- 每行是同一部署在需求充分供应时的 GPU 侧稳态均值，不含实例数量、CPU、机外设备或损耗。`native` 表示总 W 除以卡数的预测量，无法反映各卡之间的不均衡。**JointPower 直接取 `total_w`，不要再次乘卡数。**
- 同一层只传标准事前字段。`load_input` 读取一个 JSON 对象，批量调用传具名 DataFrame。可乱序，不能缺列、重复或增加字段。不要传样本编号、功率标签、实测吞吐、需求比例、实例数或上限。各层输入由外部构造。未知值按原契约保留 `null` 或 `NaN`，不适用结构的零和适用标记成对保留。新类别按冻结编码器处理。卡数为正整数。
- 出错时按异常原因处理，不切层、不回退、不补零。非有限值报错。零或负值原样返回并标 `physically_positive=False`，应追查字段、单位和工件。正值只表示数值为正，不代表已有外推验证或满足设备限值。
- **JointPower 负责逐实例计量。** 每个实例先用未截顶 `total_w` 与该实例的变负荷系数组合，允许系数大于 1。之后才应用该实例有效功率上限，最后汇总各实例。单卡上限优先取已知实际功率限制，缺少时取 TDP 作为规划上限。同型同限卡组上限为卡数乘以单卡上限。不要在乘系数前压低参考功率。本接口不实现系数选择、端点策略、限功或调度。

## 六层输入和示例

[字段索引](feature_index.csv) 含 219 个层内位置，列明名称、顺序、数据类型、单位、计算式、结构性不适用和未知规则。定义以 [原契约](../02_feature_engineering/feature_contract.json) 的 `levels` 及 `features` 为准，B5 沿用的 L3 契约没有改动。硬件额定 W、十进制 GB、GB/s、权重字节、十亿参数、tokens/request 和 FLOP/request 不能混用。下表为 [六个原双卡示例实算](evidence/examples.json)，点层级可查看完整输入。

| 输入 | 算法 | 数值＋类别 | 主要信息 | 每卡 W | 合计 W |
|---|---|---:|---|---:|---:|
| [L0](../revision/examples/L0.json) | XGBoost | 10+3 | 硬件与模型基础信息 | 799.21 | 1598.42 |
| [L0A](../revision/examples/L0A.json) | CatBoost | 13+3 | 增加激活参数及权重 | 725.70 | 1451.40 |
| [L1](../revision/examples/L1.json) | CatBoost | 23+3 | 增加并行、并发和分摊 | 633.52 | 1267.04 |
| [L2](../revision/examples/L2.json) | Random Forest | 40+5 | 增加结构及适用标记 | 591.17 | 1182.35 |
| [L3](../revision/examples/L3.json) | Random Forest | 51+5 | 增加工作量分布 | 510.17 | 1020.34 |
| [L4](../revision/examples/L4.json) | XGBoost | 58+5 | 增加计算及 KV 代理量 | 551.54 | 1103.09 |

## 复核、构建与恢复

**日常复核只运行这一条命令**，从仓库根目录启动，断开构建模块、禁止拟合，更新本目录的数值证据及分析图表。需要完整本地原件，运行时间包括八万多个原文件的 SHA-256 复检。失败时看 [验收日志](evidence/validation) 和总回执。若冻结原件或原工作区改动状态与基线不一致，应先定位原因，不要改写清单。

```powershell
& .\step4\.venv\Scripts\python.exe -B -X utf8 -m step8.revision_2.verify
```

**权重查找和补建仅用于维护。** 此处已经完成。首次在空的专项输出目录准备环境时，保留本目录源代码和 [任务书](S8R2.md)，按如下顺序操作。`core` 与 `locate` 都会拒绝覆盖已有基线。检索结果须先核实，尤其是其他工作区是否已有合格完整工件、同目标三折终选或部分缓存。只有本次已经确认缺件的原始场景，才适用已签明搜索摘要的 [检索裁决](evidence/search_decision.json)。不同工作区的检索结果需要重新审查，不可复用不匹配的裁决。`build` 不加参数时只检查前置条件或核对已冻结模型，不发起拟合。

```powershell
$py = '.\step4\.venv\Scripts\python.exe'
# 仅在首次建档时执行
& $py -B -X utf8 -m step8.revision_2.core
& $py -B -X utf8 -m step8.revision_2.locate
# 有本次有效搜索裁决后检查协议和输入
& $py -B -X utf8 -m step8.revision_2.build
# 仅首次获准缺件补建，或同指纹未完成断点接续
& $py -B -X utf8 -m step8.revision_2.build --build
```

[新版绑定](pins.json) 逐层登记目标、来源、fit_id、路径和权重摘要。L3 本地完整流水线位于 `step8/revision_2/model/F_50745942c01f83988fbb2ce1/full_fit/model_pipeline.joblib`，文件 9,163,774 字节，SHA-256 为 `37e67bd69edab243d6b760db5ba7f5d6d23f982479cd3c254074c80c9144ef42`。其他五层仍从各自 `step8/07_final_fit/unique_fits` 目录加载。不要单独移动 joblib 或从来源不明的副本反序列化。

已发布模型缺失时，从受信本地备份恢复相同版本的 `model/`、`pins.json` 和对应源代码，原五层和旧 T 的工件也须按原回执恢复。以 [新冻结回执](model/freeze.json)、[完整拟合记录](model/F_50745942c01f83988fbb2ce1/full_fit/training_manifest.json) 和 [原登记](../07_final_fit/final_fit_registry.json) 交叉核验。缺少可信副本时应报错，不能通过改 pins 或重新拟合冒充原版本。跨环境重建即便预测相同，二进制和带时间的回执也可能不同，须作为独立版本审查。未上传二进制，GitHub 审查快照无法代替本地模型。

## 研究证据

- [本地与备份检索摘要](evidence/publication_summary.json) · [预先固定的方法与版本](model/prefit.json) · [全部 8 组排名](model/ranking.csv) · [三折成员](model/F_50745942c01f83988fbb2ce1/final_cv_fold_assignments.csv) · [零新增拟合复用回执](evidence/reuse.json)
- [无标签预测封存](evidence/replay/seal.json) · [独立逐层比对](evidence/independent/status.json) · [新 L3 的逐行差异](evidence/independent/new/L3_comparison.parquet) · [原 3 个漏检场景](evidence/input/before.json) · [全部输入回归](evidence/input/summary.json)
- [确认集逐行误差](analysis/confirmatory_pairs.csv) · [按模型与卡数](analysis/model_cards.csv) · [原超额定案例](analysis/P0144_P0147.csv) · [规模响应与变动字段](evidence/scale.csv) · [原件完整性](evidence/integrity.json)
