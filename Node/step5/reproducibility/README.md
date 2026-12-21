# 复现与审查说明

## 5.2 程序复核

先读[本轮命令与依赖](../revision/patch52/commands.md)。默认 review.py 会对照 5.1 的 public_check.json 核验科研结果，再检查 5.2 的原始回执、审批和交接、补丁矩阵、真实缓存复算、38 个方法与现行摘要。--tables 仅执行表与程序证据检查，不依赖本轮封存后的自身回执。完整候选应在隔离副本执行。seal.py 按原规则生成 files.csv 和 public_manifest.csv，保留历史 5.1 验收与 30 组记录。run.py --replay 在具备原有全部缓存时使用，5.2 的程序日志归入 .runtime/replay52，旧的两套 309 项摘要和历史日志不被覆盖。309 项中仅 results/field_dictionary.csv 使用本次摘要，其他 308 项仍与原版比对。

## 5.1 专项修订

[版本、指纹、重放和隔离审查说明](../revision/README.md)适用于本次增量。下列初版记录仍用于查找原输入，初版摘要见[归档](../revision/tests/original/acceptance.json)。本轮冻结范围见[复查](../revision/tests/final_history.json)。

## 输入版本

本轮日期为 2026 年 12 月 20 日，执行包 v1.0，归档名 Node_step5_研究执行包.zip。保留原始解压副本于本机 .runtime/kit。归档、任务书和输入清单的指纹见 [kit.json](kit.json)。在开始分析前运行原包 check_inputs.py 和 benchmark.py，使用实际仓库根作为 --repo。原包程序要求新输出路径，历史回执保持不覆盖。

[输入检查](../audit/check_inputs.json) 的 review_needed 源于 7 个历史快照差异。经 [逐项回查](../history/versions.csv) 和 [修订回执](../history/receipt.json) 解释。仓库现场为本地分支 codex/mlenergy-phase6-step8，HEAD fff442288570957431b7394fbb74d5a543d927fd，既有变动较多，未切换分支。Git 状态摘要在 [start.json](../audit/start.json)，原始状态表仅在本机保存。与历史回读快照不能用同一提交号替换。

[冻结核对](../audit/final_history.json) 用逐文件 SHA-256 核对 Step1–8、两项 GPU 扩展、CPU、Node1–4 共 94,728 个普通文件，排除缓存、虚拟环境、构建和嵌套仓库目录及符号链接。上游 .runtime 输入按实际读取的对象另查 SHA、原表校验和及字节范围，不声称逐文件遍历上游缓存。原始交接里已暴露的历史确认集未当作盲测。

## 三种核验

1. 历史检查。本次重跑 Step4 的只读检查，另在本阶段临时副本重跑准入、插槽检查。见 [历史说明](../history/report.md) 和 [原始输入指纹](../history/cache_inputs.csv)。对照片段依赖本机留存的 Step4 公共回读目录和 Step3 的旧公开 mixed.md，后者在 .runtime/mixed_public.md。
2. 完整计算。按 [调用清单](commands.csv) 运行两轮 run.py --replay。各轮包含所有分析模块、图、模板、查询及测试。程序从缓存重建，读取原始 Parquet 和已核验的分块。meters5.py 的中间提速表只在输入文件指纹、生成程序指纹和中间表字节摘要三者均匹配时复用。要从 Parquet 强制重建这层，可先执行 python -B -X utf8 src/meters5.py。范围下载、研究方案预登记、原件读取权限申请、文档撰写不由重放脚本重新触发。
3. 派生表审查。运行 python -B -X utf8 reproducibility/review.py。仅用 Python 标准库，支持移出上游目录后的离线复核。重建均值、中位数和回归预测、绝差分位点、共同窗口、资格和关联。核对 [结果摘要](public_check.json) 与 [文件清单](files.csv)。清单排除自身、本机缓存与临时文件。独立复核检验已交付表的内部一致性，无法代替电表校准、原件来源真实性或独立主机实验。

## 数据恢复

本地原件用于本轮研究，未经许可不再分发。真实网络请求在本轮分批进行，未在空白计算机完整重建。资料站可能限流、改版或删除对象。精确版本优先于同名最新稿，SHA 不符需重新审查。不得调用或信任外部仓库中的可执行脚本。复取程序都在本阶段 src 下，网络调用与默认重放分离。

- 论文、归档元数据、厂商页面及 MLPerf。原始 URL、时间、响应和哈希见 [acquired.csv](../inputs/acquired.csv)、[候选回读](../audit/field_readback.csv)。使用 acquire5.py，可显式指定 ml6、ipmi、cotZen、coPaper、unmeas、cooling、cooling_ieee、atlas、ascend。旧版本 MLPerf 同名 summary 路径失败不等于没有功率结果。
- ORFEO。以 [Zenodo 目录](https://zenodo.org/records/19468082) 为准。先保留 Step4 的 .runtime/h100 下 nv、sensor、turbo、api 和 index 元数据、infra.pdf 与前 3 个 turbostat 行组缓存。执行 range5.py ipmi nv sensor 后调用 extend5.py。完整日文件校验 Zenodo MD5 和 SHA-256，抽取列按字节范围、分块 SHA-256 及 Parquet 页结构核对。只读 turbostat 的 31 个行组部分列，未取得整个 8 GB 文件。原始时间格、插值和交集算法见 [orfeo5.py](../src/orfeo5.py)，判据在 [补充登记](../scope/cpu_extension.md)。采样时间与实际传感器内部刷新率的差别仍未校准。
- 压缩推理。按 github5.py green cot tp 回取三个固定提交的选定 Git 对象，核对 inputs 目录下三个 files.csv。执行 range5.py cotZen，再调用 cotzip5.py --fetch --sample --metric。只读 ZIP 中央目录和预定的首组样本，核文件名、长度、CRC；不把 2,000 个目录项宣称为 2,000 条逐帧重建。[归档对象](../compressed/archive_objects.csv)
- Team37、Utilidata、KIT。trace5_fetch.py --core 复取核心原件，trace5_compute.py --core 从本地材料重算。--recover 用于附加可变检索页面，记录见 [原件表](../trace/inputs.csv)。只有网页摘要时保留限制，不把失败下载算作确认。
- Blackwell、J3、S08、其他历史表和协议依赖既有的只读仓库对象。逐入口分别查 [原文对照](../audit/bw_pdf.json)、[桌面文件](../extra/inputs.csv)、[冷却资料](../cooling/artifacts.csv)、[历史目录索引](../history/directory.csv)、[GPU 契约](../audit/gpu_contract.csv)。网络搜索日志的组内命中仅用于定位。保留原始单位、归属、条件以及失败原因。论文和同源归档不可分别抽样。

## 复核时的常见误读

开发折的同一个原报值可多次出现。Blackwell 的训练点、调档两端以及七机同日各预算的多条预测并非独立样本。七台是七个主机名，一个来源族，一天。外层支持只说明可见传感器相交。本轮未形成正式 P/K 记录，重放验收不等于审批。追加合格事件需建立新审查版本并更新验证预期。
