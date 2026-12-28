# JointPower_step1 本地执行入口

本包包含任务书、固定输入、独立检查工具和交付要求。**请在已有算电协同研究仓库中实现联合模型。** 上游源码仍由本地项目提供。包内没有已计算好的混合日结果。

## 执行前

1. 将本包解压到独立目录。找到同时含 `cluster/step1/`、`Training/step7/revision/`、`External/` 的项目根目录，读取适用的 AGENTS.md，记录现有文件与本地版本。注意 cluster 的大小写。
2. 先读[研究任务书](Codex_JointPower_step1_研究任务书.md)、[接口与版本](docs/API.md)及[验收与交付](docs/ACCEPTANCE.md)。Word 版与 Markdown 版同源。固定情景以随包数据为准，不能据此设定通用默认值。
3. 记独立解压目录为 KIT，仓库根为 ROOT，成果目录为 STEP 即 ROOT/JointPower/step1。以下命令中的尖括号及内容须整体替换成真实路径。建议以 Python 3.12 运行检查与设施模块，推理实调沿用原兼容环境。指令为跨平台示例，无需联网或外发研究数据。

```text
python -B -X utf8 "<KIT>/check_kit.py"
```

自检核对摘要、96 窗输入、三份作业请求及两份状态表。输出 ok 为 true 后继续。可加 `--out "<STEP>/review/kit_01.json"` 保存回执，先建父目录且使用新文件名。清单不符时先核对未修改的原包和换行符，不改摘要来规避检查。

## 实现和执行

依次完成推理基准、训练池逐机核算、共享设备、单区风冷、辅助、供配电和 E7 对照。将输入预检放到模型调用前。无需等待年度业务模块。下列 study.py、example.py 和 tests 由本地 Codex 新建，目录已有结果时用新编号。不要在 KIT 产生输出。

从 STEP 目录运行。所有研究计算都能看作接收一个外部输入目录，不得导入随包验收器。

```text
python -B -X utf8 example.py --root "<ROOT>" --data "<KIT>/data"
python -B -X utf8 -m unittest discover -s tests -v
python -B -X utf8 study.py --root "<ROOT>" --data "<KIT>/data" --out "results/run_01"
python -B -X utf8 study.py --root "<ROOT>" --data "<KIT>/data" --out "results/run_02"
python -B -X utf8 "<KIT>/accept_results.py" --run "results/run_01" --repeat "results/run_02" --out "review/accept_01.json"
```

若遇上游限制，记录失败输入、日志和未验项，完成其他可算部分。模型调用记录与验收表都要交付。回传前核查上游文件未变化。不要自动提交、推送、发布、冻结或开始下一阶段。
