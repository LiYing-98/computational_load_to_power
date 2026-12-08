# 复现和独立验收

整个数值研究使用原项目的 `step4/.venv`。冻结的配对、参考特征、模型级划分和原外折必须位于相同的仓库相对路径。依赖版本见 [实际环境](environment.json)，11 项上游文件指纹见 [来源清单](../00_protocol/frozen_sources.json)。已保存的本阶段相对功率模型由 NumPy、pandas、scikit-learn 与 joblib 加载。

## 核验交付

从仓库根目录运行：

```powershell
& .\step4\.venv\Scripts\python.exe -B step8_exp_1_2/reproducibility/run.py verify
```

验收从双父记录复算 ρ/k，并核对冻结输入、各层 X/y、原划分、实际训练和评价权重，以及锁定时间与候选工件。逐条功率复核使用实测参考 W。指标检查独立以参考、扫描组、模型逐层取均值，测试覆盖接口可选 W 和不同范围条件。[验收回执](acceptance.json) · [测试输出](test_log.txt)

## 分阶段复算

```powershell
& .\step4\.venv\Scripts\python.exe -B step8_exp_1_2/reproducibility/run.py data
& .\step4\.venv\Scripts\python.exe -B step8_exp_1_2/reproducibility/run.py curves
& .\step4\.venv\Scripts\python.exe -B step8_exp_1_2/reproducibility/run.py model
& .\step4\.venv\Scripts\python.exe -B step8_exp_1_2/reproducibility/run.py evaluation
& .\step4\.venv\Scripts\python.exe -B step8_exp_1_2/reproducibility/run.py views
& .\step4\.venv\Scripts\python.exe -B step8_exp_1_2/reproducibility/run.py verify
```

`all` 按相同顺序运行。复算会在当前研究目录写入新生成的阶段结果。为保留本次候选锁的原时间与哈希，重新拟合时可将本阶段目录放在有同级上游数据布局的独立副本中。建模脚本验证已登记的协议和数据哈希。变更协议或输入属于另一次研究。工作簿用 bundled Node 和 `@oai/artifact-tool`，可通过 `STEP8_EXP_NODE` 指定对应的 Node 路径。Notebook 用内存 IPython 逐格执行，导出的 HTML 可离线打开。

可读性检查实际在离线 Edge 打开导出 HTML，检查了开头的分母、指标表和嵌入反例曲线的轴及图例。两册工作簿的预览与逐格核查回执保存在 [工作簿预览](workbook_previews)。[Notebook 开头截图](visual_review/html_opening.png) · [反例曲线截图](visual_review/html_example.png)

[独立接口说明及样例](../reports/prediction_api.md) · [研究总报告](../reports/final_research_report.md)
