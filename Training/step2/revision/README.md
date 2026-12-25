# Training_step2 专项修订　｜　待科研复审

**网页版 ChatGPT 分析入口**　[阅读指南](GITHUB_REVIEW_GUIDE.md) · [大表分片](web/index.md) · [公开文件校验](PUBLIC_MANIFEST.csv) · [与本地逐件对照](PUBLIC_SCOPE.csv)

公开目录可直接运行 `python -B review.py`，无需联网或安装第三方库。原始回执保留研究完成时的状态。公开版仅对 8 项受限原始对象摘要留空，研究数值未改。完整重建需要原始环境和缓存。

**核心修订**　每节点四卡的规模差保留。最长严格低谷受短缺测影响，不能据此断言真实事件缩短。保留长谷对分钟误差的改善更普遍。评估末尾、配置联动和样本有效范围需分别解释。

[完整中文研究报告](reports/revision_report.md)　·　[逐题修订表](reports/changes.csv)　·　[验收](audit/acceptance.csv)　·　[独立复核](audit/rechecks.csv)　·　[字段说明](FIELDS.md)

![分钟与刻钟的共同时间比较](figures/F03.png)

## 阅读顺序

1. 先看[比较协议](audit/protocol.md)、[方法补充](audit/method_changes.csv)、[公开版及本地范围](audit/scope.csv)和[历史验收原件](audit/original_acceptance.csv)。任务书中的示例路径由本次用户指定的 `Training/step2/revision` 取代。旧目录未被修订程序覆盖。
2. [S01 位置、连续性、分解及 CPU](results/z12/report.md) · [分时简化及 X04 联动](results/z35/report.md) · [ML61 原始复算](results/z04/report.md) · [图件索引](figures/index.csv)。
3. [11 个目标](results/targets.csv)对应[输入长表](results/inputs.csv)、[来源映射](results/input_map.csv)、[分母和离散](results/input_evidence.csv)。新表与 src/z06.py 取代原 inputs 和 decisions 中相应生成段。原判断、原引用保留供追查。
4. [历史修订总表](prior/corrections.csv)及 src/z07.py 取代旧表 R01 数量解释和 R02 路径生成。R03–R05 延用原证据。核对[端口四类计数](prior/hardware_counts.csv)、[双版本路径](prior/paths.csv)与[按旧行号验证](prior/row_checks.csv)。
5. [重建对照](reproducibility/rebuild.csv) · [核验记录](reproducibility/verify.log) · [输出清单](reproducibility/outputs.csv) · [运行回执](reproducibility/receipt.json)。原 H02、H03 缺少实装全卡、整机与完整 CPU 封装同步证据，未解除。专项执行完成与负责人批准冻结分别判断。

## 原研究环境内完整复现

以下为历史操作说明。原始执行包、缓存及受限输入需在本地就位。公开版独立检查使用 [review.py](review.py)。

从本目录在 PowerShell 运行。先做空目录重建，再独立核验。两条命令均不联网、不改原研究，不重写正式结果。

```powershell
& '..\..\..\step4\.venv\Scripts\python.exe' -B run.py rebuild
& '..\..\..\step4\.venv\Scripts\python.exe' -B run.py verify
```

若只检查交付格式，可以运行 `python -B Training_step2_revision_kit/tools/check.py --handoff .`。另有 `python -B run.py handoff` 同查原公开基线。格式工具不作科研判定。勿在原 Step2 调用原封存脚本重新扫描上级目录，本项目的修订数据与历史清单分开管理。

- 环境记录见 [start.json](audit/start.json)。同字节重建使用 Windows 下 Python 3.12、NumPy、Matplotlib、Pandas、Pillow 及 Microsoft YaHei，程序指定单线程与固定 SVG 哈希盐，字体可由 REVISION_FONT 定位。路径和工具均在本机验证。换平台重绘的字体与图片摘要可能不同。
- 原项目按既有相对层级就位。需要两个历史阶段本地表与 .runtime/release_step1、release_step2 的只读 readback，原 Step2 缓存含 .runtime/node/obj 下指定 20 个对象及 .runtime/survey 下作者目录和论文，历史输入与 795 个缓存均按原摘要逐件验证。仅有公开文件不能替代全部本地核查。新结果不含原始日志副本或私有缓存。执行包放在本目录的 Training_step2_revision_kit，仅作任务依据、参考对照和正式工具。
- `rebuild` 在 .runtime 中新建临时空目录，用 src/z12.py、z35.py、z04.py、z06.py、z07.py、figures.py 的 `--out` 参数依次写入，随后运行同名分支测试、tests/z67.py 和 tests/other.py。重算所有分析表、分支报告、图件、复核量，逐字节比对；可执行副本用后自动清理。审查表仅在独立复核阶段读取。主报告、逐题判断、协议和验收是人工研究判读，列入清单，不归入自动再生范围。
- `verify` 重新核对输入、原有 Git 状态、两次公开版本、结果字节及 CSV、正式格式与独立测试。执行时不访问网络。程序内部的 prepare、seal 和 --record 用于首次制备记录，日常复算只需上面两条命令。
- [输入清单](audit/inputs.csv)包括历史清单之间的重复见证，按层核对。输出清单按文件 SHA-256 登记，不递归包含自身、核验日志、最终回执、原始执行包及 .runtime 临时产物。回执另登记清单、日志和研究报告摘要。原包校验清单在原研究环境内核验，执行包摘要见[原回执](reproducibility/receipt.json)。原始数据归属与授权边界沿用[来源说明](https://github.com/LiYing-98/computational_load_to_power/blob/978734189a949dd1f5b8818704c35c9ecef48bfe/Training/step2/sources/context.md)及 [DOE/NLR/ALLIANCE 声明](sources/NLR_NOTICE.md)。
