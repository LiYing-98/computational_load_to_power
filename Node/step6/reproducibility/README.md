# 只读复核与重建

## v6.1 复现入口

[复算和环境说明](../revision_6_1/report.md)区分标准库回放、部分工件推理、完整工件和遥测重建。[逐项可用性](../revision_6_1/availability.csv)按本地和公开两列登记。公开表 N02 可按键核对七个 AC 均值，未获得缺失的追踪及对时证据。rebuild.py 会先列缺件并返回 2。--skip-raw 只省掉原始遥测，不能替代权重及其他版本匹配。

```text
python -I -B -S -X utf8 Node/step6/revision_6_1/replay61.py
python -B -X utf8 -m unittest discover -s Node/step6/tests -v
python -B -X utf8 -m unittest discover -s Node/step6/revision_6_1 -v
python -B -X utf8 Node/step6/revision_6_1/compute61.py --out Node/step6/.runtime/recompute61
python -I -B -S -X utf8 Node/step6/revision_6_1/compare61.py Node/step6/revision_6_1 Node/step6/.runtime/recompute61
```

原 139 条清单逐字节保存在 [manifest60.csv](../revision_6_1/manifest60.csv)。新版沿用 review.inventory()。seal61.py 只供维护者在核对预期旧摘要、改动及证据后生成新清单，复核时无需运行。以下内容保留上版的执行环境说明，历史命令中的输出目录需使用新的独立路径。

本交付分四种检查。先查文件完整性与计算，再查数据来源和环境，最后单独判断研究结论。[验收矩阵](../audit/acceptance.csv)保留 20 个原编号及原期望。程序通过不直接赋予科学许可。

## 一条离线命令

在仓库根执行。也可单独携带整个 Node/step6 目录，在其根将下列路径缩为 reproducibility/review.py。无需上游、网络、虚拟环境或第三方包。

```text
python -I -B -S -X utf8 Node/step6/reproducibility/review.py
```

[review.py](review.py) 读取 [manifest.csv](manifest.csv)，逐一重算 SHA-256，检查输入、权限、批量、计量交集、图和逐表字段。清单不包含自身、缓存及 .runtime。它用于检测与本批交付的差异，不是外部签名。[check_metrics.py](check_metrics.py) 用独立的层级计算与双父关系检查 GPU 评分。[check_non.py](check_non.py) 从端点和源表恢复十个原报档，独立做角点、二分容限、留出、方向、同分母取整、场景和台数复算。二者都不调用研究实现。离线核验不能凭派生 CSV 验证原始表计。

## 完整研究环境

- Windows，Python 3.12.14。使用项目已有的 Node/step4/.venv/Scripts/python.exe，无软件安装。numpy 2.3.4、pandas 3.0.1、pyarrow 25.0.1、scikit-learn 1.7.2、joblib 1.6.0、scipy 1.18.1、matplotlib 3.11.1、Microsoft YaHei。精确版本见[启动记录](../audit/start.json)。原生模型另从已有 step5/.packages 读 CatBoost 1.2.8、XGBoost 3.0.5，见 [backends.json](../audit/backends.json)。不要加载未经核验的外来序列化工件。
- [739 个唯一研究来源](../audit/sources.csv)按相对仓库路径、字节摘要、用途和原键记录。包括 33 个固定输入及 Step5 公开 504 项，后者由 public_manifest.csv 重核，计数部分重叠。enters_prediction 为是否参与预测通路或工件加载，不代表文件中全部列进入模型。模型契约、推理与评分分开。原始缓存只用于 X，未将原档复制进交付。124 个实际读取文件包括两张 Parquet、122 个 CPU 片段。额外核验 turbo.json，合计 125 个缓存文件见 [缓存初核](../audit/cache_before.csv) 与 [最终复查](../audit/trace.json)。
- [冻结前](../audit/frozen_before.json)与[冻结后](../audit/frozen_after.json)针对上游 16 个目录树的常规研究文件，忽略列表见回执，未将这些缓存、虚拟环境或符号链接计入 95,233。起始 HEAD fff442288570957431b7394fbb74d5a543d927fd，与任务书发布基线 5d9a027f913754f84802c02f3bb2ea8d66ca38c8 不同，按文件核实，未回退。上游目录的内容摘要、Git 工作区状态摘要、暂存与分支及预登记均核对一致。详细逐路径基线保留在本地 .runtime/upstream.json。依赖和模型来自本地冻结环境，未声称从零重建 Step8。
- [核算入口](../audit/engine.md)与 [单测日志](../audit/units.json)。随机种子 62026、62027、62028 用于三类程序性质测试。工件只调用 predict，不执行拟合。报告和决策摘要是人工编排的固定文档，由摘要保护，不在重建时重新生成。

## 可复制的研究命令

```text
python -B -X utf8 Node/step6/reproducibility/rebuild.py
python -B -X utf8 Node/step6/reproducibility/check_metrics.py --upstream
python -B -X utf8 Node/step6/reproducibility/trace.py
python -B -X utf8 -m unittest discover -s Node/step6/tests -v
```

完整重建在独立空目录依次执行 GPU 组合、非 GPU 留出、物理核查、逐行交接、工件调用、整机情景、绝对评分与测量计划、绘图、原始遥测和字典。再执行两套独立检查及 7 张冻结 Parquet 数值回核。按字节与交付对比，不覆盖成果。初次生成用 produce.py，只允许不存在旧输出时调用。[构建](../audit/build.json)与[第二次重建](../audit/repeat.json)记录 81 个文件。若无原始缓存，使用 rebuild.py --skip-raw，只比较非原始复算的结果，略过含原始缓存摘要的总源表。缺其他工件时仍可执行离线检查。跨平台字体、渲染库、浮点或依赖版本可能影响逐字节一致性，出现差异时须分别定位。

## 执行包的原样检查

执行包来自用户 ZIP。解压到独立缓存后按指定顺序阅读。每次外部调用用系统临时目录中的未改动副本，以下 ../node6_kit 可换成其绝对路径，均在研究仓库根执行。包与 zip 摘要见 [kit](../audit/verify6_kit.json) 和 [包内清单](../audit/kit_checksums.csv)。

```text
python -B -X utf8 ../node6_kit/verify6.py kit
python -B -X utf8 ../node6_kit/verify6.py before --repo .
python -B -X utf8 Node/step6/run.py batch --input ../node6_kit/checks/inputs.jsonl --output Node/step6/tests/kit_outputs.jsonl
python -B -X utf8 ../node6_kit/verify6.py after --repo .
```

[before](../audit/verify6_before.json) · [Step5 离线复核](../audit/review_step5.json) · [批量回执](../audit/batch.json) · [53 条输出](../tests/kit_outputs.jsonl) · [after](../audit/verify6_after.json)。原脚本仅作外部验收，不读取其答案和投影构造研究结果。日常重复运行时请将个人输出写至 .runtime，正式测试文件保留原样。
