# 复现条件、取证来源和验收边界

[专项步骤与公开复核](../revision/README.md) · [原版重放记录](../revision/baseline/replay.json) · [本轮重放记录](replay.json) · [公开清单](public_manifest.csv) · [独立复算](public_check.json)。新增两张根目录汇总可单独用 `python -B -X utf8 src/analysis4.py` 重建。

[环境](environment.json)记录本机 Python 和库版本。输入包使用原始 Git 对象校验。报告比较依赖本机历史与公开对照物，**只克隆远程仓库不能保证从原始数据完整重建**。当前阶段目录的父目录依次为 Node 和研究仓库根目录，common4.py 还兼容仓库同级 .deps 依赖目录。主流程从本地路径离线工作，写入仅在 Node/step4。完整和派生模式实跑命令及耗时分别见 [full_run](full_run.csv) 与 [fast_run](fast_run.csv)。研究用 Python 版本为 3.12，输入包的最低要求仅针对自带检查器。

## 输入恢复

- [原项目清单](input_manifest.csv)路径相对研究仓库，覆盖 20 个指定输入、不同版本的对应归档、CPU 原始记录、历史来源与关键参考。具体 Git 对象见 [audit/upstream](../audit/upstream.csv)，历史查错回执见 [check_inputs](../audit/check_inputs.json)。缺失本机发布归档时，须先按原对照提交取回对应对象并核对标识。不要覆盖修订后文件。三份专题的源清单按各自路径解释。
- NLR 312 [公开入口](https://data.nlr.gov/submissions/312)与[使用条款](https://data.nlr.gov/node/312/license)。需要 [kestrel/inputs](../kestrel/inputs.csv) 对应数据 ZIP 及 CPU_step2 既有时间审计和派生表，按 [kestrel/members](../kestrel/members.csv) 的组与 CRC 核对。完整计算从原始能量和日志开始。--fast 保留原已重建窗口和中间记录，不替换为另一版压缩包。
- 空闲数值由原表人工核对和程序提取共同构成。[idle/sources](../idle/sources.csv)标明来源、定位与授权。[idle/evidence](../idle/evidence.json)含提取结果及原件指纹。对照 Java 论文的双路数值来自正文和镜像，原 PDF 直接下载未成功，无原始计数时序。该项只能复核表值及算术。受控策略柱图按原 PDF 的矢量坐标还原。
- 公开代码仓库与 RepairTax-530 的 140 个资料对象分别按 [newpairs/input_manifest](../newpairs/input_manifest.csv)定位。Newpairs 只解析原始数据，不执行外部代码。所有采集缓存仅供本机查证。没有明确再分发授权的原始日志和文献不放入派生结果。第三方文献与程序版权仍属原作者。
- ORFEO 使用 [Zenodo 19468082](https://doi.org/10.5281/zenodo.19468082) 所列数据。[turbostat](https://doi.org/10.5281/zenodo.19458325)、[NVIDIA](https://doi.org/10.5281/zenodo.19455902)及 [API 表结构](https://doi.org/10.5281/zenodo.19462222)按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 署名，原作者与数据版本见各条目的 creators。已按 dgx005 筛选、从列块汇总、按共同时间积分并变换单位。下载清单与接收范围见 [orfeo/fingerprints](../orfeo/fingerprints.csv)。从文件尾读 schema 和 row group，使 HTTP 206 只覆盖需要的列，不要求完整下载多 GB 日文件。API 无节点键，仅读文件尾。断传重试以最后通过长度、Content-Range 和 SHA-256 三项检查的记录为准。
- 检索静态记录来自 [web_search.json](../inputs/web_search.json)、[GitHub 源码记录](../inputs/github_checks.json)、[芯片规格](../inputs/cpu_spec.json)及两个专题的查询表。检索排序本身不具确定性。训练清单、指纹和保留的转录能复核此次分析，无法承诺外部网址永久有效。未替换消失的资料，也未将搜索摘要当作正式功率标签。

仅在本地缺少新增缓存且拥有相应使用许可时，可按固定来源补取。运行目录为本阶段根目录。

~~~powershell
python -B -X utf8 src/idle4_fetch.py
python -B -X utf8 src/idle4_extract.py
python -B -X utf8 src/newpairs4_fetch.py
python -B -X utf8 src/orfeo_fetch.py --catalog --samples --additional
~~~

获取后应先核查原有指纹，避免用新数据无说明替换旧结果。若读到的来源版本不同，应先将差异另立记录。本机工作区中 .runtime 内有原始取证缓存和历史指纹，audit/start_status.txt 是本机状态，仅供审计，不应公开。

## 回放与审查

在 Node/step4 运行 python -B -X utf8 run.py --replay。首次从本机原件重算，第二次从 Kestrel 派生窗和已核实空闲提取值重放，其他资料仍离线解析。程序对两次生成后的数据、回执和图片逐个检查，表见 [replay_files](replay_files.csv)，[首轮字典处理说明](../audit/replay_note.md)保留过渡记录。重放范围也含少量不变的锁定表，不能解释为每个文件都从互联网重新取得。PDF、文字报告、执行时长、原始缓存、机器相关清单不作为重放一致性的判据。

[独立复核](../tests/independent.md)包括 3 份原始 RAPL 窗复算、全部逐窗和候选对照、论文原表、训练测试隔离与接口回连。程序验收见 [acceptance](acceptance.json)，交付检查见 [delivery](delivery.json)。历史指纹覆盖研究仓库内 step1 至 step8、两次 GPU 拓展、CPU 及 Node/step1 至 step3 的常规文件，不含缓存、虚拟环境、软链接和 public 等目录，详见 [history](../audit/history.json)。有引用的历史缓存另按输入表核对。分析只对当前已取证材料和所列行为成立。
