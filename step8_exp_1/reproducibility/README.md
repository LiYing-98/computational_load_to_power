# 复现与核验

在原项目布局中运行，从仓库根目录进入 PowerShell。数值环境复用本地 `step4/.venv` 和原 `step5/.packages` 中的冻结 CatBoost。无需训练 Step 8 或加载任何 LLM 权重。Step 8 冻结的 Candidate_L1 预处理与模型、对应开发 OOF 和历史确认结果是本地依赖。查看工具使用已登记的 bundled Node + @oai/artifact-tool，以及原 Step 8 运行环境中的 Playwright 和本机 Edge。后端版本见 [环境快照](environment.json)，原模型依赖见 [Step 8 的版本清单](../../step8/12_reproducibility/modeling_package_versions.json)。

## 直接核验本地交付

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
$env:PYTHONIOENCODING='utf-8'
& .\step4\.venv\Scripts\python.exe -B step8_exp_1/reproducibility/run.py verify
```

该命令检验来源指纹、标签、主键、重复并发与曲线、双端模型隔离、主要误差、接口边界、Notebook 实际执行输出、图与工作簿，并运行全部单测。读取报告可直接打开两份 Notebook 的 HTML。工作簿逐格比对在生成时执行，验收引用每册生成回执和实际文件指纹。浏览器回执、图片与工作簿预览分别保存在 [HTML 预览](html_previews)、[可视复核](visual_review)和[工作簿预览](workbook_previews)。[验收回执](acceptance.json) · [测试日志](test_log.txt)

## 分阶段复算

```powershell
& .\step4\.venv\Scripts\python.exe -B step8_exp_1/reproducibility/run.py prepare
& .\step4\.venv\Scripts\python.exe -B step8_exp_1/reproducibility/run.py coverage
& .\step4\.venv\Scripts\python.exe -B step8_exp_1/reproducibility/run.py curves
& .\step4\.venv\Scripts\python.exe -B step8_exp_1/reproducibility/run.py model
& .\step4\.venv\Scripts\python.exe -B step8_exp_1/reproducibility/run.py views
& .\step4\.venv\Scripts\python.exe -B step8_exp_1/reproducibility/run.py render-html
& .\step4\.venv\Scripts\python.exe -B step8_exp_1/reproducibility/run.py verify
```

`all` 依上述顺序生成与核验。正式副本已保存候选锁、预测和查看版；若要重新拟合拓展的修正模型，请在保留同级历史目录关系的独立研究副本中执行，以保留本次回执与锁定时间。重算时 Python 从仓库根目录或当前脚本定位本地源。输入或训练代码变化后，既有协议的 SHA-256 检查会显式报告差异。生成表格的 Node 路径可以用 `STEP8_EXP_NODE` 指定为带 @oai/artifact-tool 的 bundled Node，Edge 可通过 `EXP_EDGE` 指定。无头浏览器只为离线排版验收，本地沙箱可能要求单独的进程启动权限。

- **输入。** 来源表的冻结 revision、官方处理源码的 commit/blob、基准客户端 commit 见 [source_versions.json](../00_protocol/source_versions.json)。201 个关键历史文件的工作前后 SHA-256 对照见 [history_before.json](history_before.json)。694 份有界结果元数据在 prepare 中另逐份对照原 Step 2 清单。
- **模型。** 训练代码哈希与固定参数见 [model_protocol.json](../04_task_B_modeling/model_protocol.json)，开发选定的模型对象、权重与参考预测出处见 [候选锁](../04_task_B_modeling/candidate_lock.json)及同目录 CSV/Parquet。开发全量、历史确认、可出数子集有单独分母。
- **独立数值复核。** 验收通过原始两父行复算所有比值。将同参考内绝对误差逐层取算术均值，独立核对 8 行全量层级加权 k MAE 与端到端 W MAE。接口实际覆盖另以开发折内、历史确认全开发的训练范围核验。真实固定 C 的开放到达率实验待外部验证。

