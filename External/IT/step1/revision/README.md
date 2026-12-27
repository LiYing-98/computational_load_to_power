# External IT Step 1 · v1.0.1 独立复审入口

本次修订处理服务器状态冲突、光模块缺项和服务器功率与电量一致性。专项诊断从 19/51 提高到 **51/51**。原 714 次函数检查、21 项原单测、10 项新增单测均通过。七情景和 V0.2 对照结果不变。验收覆盖程序逻辑和指定数据，现场精度尚未验证。

[修订说明](回传提纲.md) · [下载轻量复审包](External_IT_step1_v1.0.1_专项修订独立复审包.zip) · [复审包核验与摘要](复审包核验.json) · [原始 v1.0.0 快照](https://github.com/LiYing-98/computational_load_to_power/tree/e184a13152bca16b4c96aa38330cf41b400a8f2e/External/IT/step1)

## 先看最终结果

| 核对项 | 修订前 | 最终 v1.0.1 |
|---|---|---|
| 专项汇总 | [基线 19/51](run_01/before/summary.json) | [最终 51/51](run_01/after_02/summary.json) |
| 逐项检查 | [修前 CSV](run_01/before/checks.csv) | [修后 CSV](run_01/after_02/checks.csv) |
| 逐项实返 | [修前 JSON](run_01/before/observations.json) | [修后 JSON](run_01/after_02/observations.json) |
| 原始回归 | [原版验收记录](run_01/before/original/audit/验收记录.json) | [修订验收记录](run_01/after_02/original/audit/验收记录.json) |

- [单窗入口](../external.py)、[批量入口](../batch.py)和[新增测试](../tests/test_revision.py)是本次代码复审重点。检查 [B01](run_01/after_02/batch/B01)、[B04](run_01/after_02/batch/B04)、[B10](run_01/after_02/batch/B10) 时可逐行比对输入、输出及各自汇总。
- [历史结果对照](run_01/对照核查.json)、[七情景](run_01/after_02/original/results/scenarios.csv)、[V0.2 完整日](run_01/after_02/original/results/v02_model_it.summary.json)和[缺项日](run_01/after_02/original/results/v02_gap_it.summary.json)用于确认历史数值及覆盖边界。
- [解压复验](run_01/zip_recheck/summary.json)使用轻量包中的程序及原专项检查器。[公开复算记录](run_01/public_after.log)对应上级目录的 70 项静态清单。新增原始回执单独保存在本目录。

## 版本和复算

原研究报告、上级目录的 `audit/` 和 `results/` 均保留首版内容。`run_01/after/` 是首轮修后记录，`round_1/` 保存随后发现的 CSV 长小数反例。修正后按首次基线重新验收，**正式结论以 `run_01/after_02/` 为准**。[回传提纲](回传提纲.md)保留交付时的发布状态，后续根据项目安排将复审材料上传到此目录。上传供独立复审，尚未冻结研究版本。

在 `External/IT/step1` 运行以下命令即可核验公开静态文件、执行单测并复算历史请求和典型情景。

```sh
python -B public_review.py
```

专项 51 项黑盒检查需配合原专项执行包，复现命令见回传提纲。公开目录不含原始任务包、本地工作区状态快照或无关模块的文件清单。`baseline/` 中的旧代码和清单只供历史对照。
