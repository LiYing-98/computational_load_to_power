# 复现说明

> **发布说明**　以下保留原研究时点的记录。公开版另见[阅读指南](../GITHUB_REVIEW_GUIDE.md)、[逐文件差异](../PUBLIC_SCOPE.csv)和[可读取的表格分片](../web/index.md)。原始缓存与部分轨迹限本地。X09 归档内许可为 CC BY-NC-ND 4.0。

运行位置为 Training/step2。所有命令使用 Windows PowerShell，Python 3.12.14，NumPy 2.3.4、pandas 3.0.1、PyArrow 25.0.1、Matplotlib 3.11.1、Pillow 12.3.0。字体 Microsoft YaHei。节点 PDF 使用本机配套 Python 的 pypdfium2，可由 STEP1_PDF_PYTHON 指向等价环境。环境、基准与协议见[记录](../audit/start.json)。代码设置单线程数值库并禁写字节码。图片和浮点摘要依赖软件和字体版本。

## 离线

```powershell
& '..\..\step4\.venv\Scripts\python.exe' -B -u run.py rebuild
& '..\..\step4\.venv\Scripts\python.exe' -B -u run.py verify
```

重建命令在本阶段 .runtime 下新建以 replay_ 开头的隔离目录，核验上游，按分支读原始记录或已验证缓存，生成分析表、图件及分支报告。另一路直接解析 S01 原始压缩包，复算全部作业。最后按字节与交付副本比较。实际运行见[重建日志](rebuild.log)和[181 项对照](rebuild.csv)。首次全体运行发现两份分支报告的编辑版本差异，定稿重建已消除。事前协议、研究负责人审查稿、人工判读、验收与交付记录不按自动计算结论处理。

核验命令校验输入、成品及重建指纹，执行各分支独立复算、跨表检查、异常测试和正式工具。[日志](verify.log)与[回执](receipt.json)分别保留。离线核验直接检查交付表；完整从原始日志重算用第一条命令。调查独立脚本在新目录生成独立记录，对已有记录只作逐字节比对。图件由 src/figures.py 重绘。结果中的判读、支持补查和验收登记由 src/decisions.py 与 src/signoff.py 导出，交付清单由 src/seal.py 生成。没有将离线验证与网络获取串联。

[输入摘要](upstream.csv)路径相对仓库。新增[缓存清单](cache.csv)路径相对本阶段，不含 Git 临时对象库、重建副本和图形缓存。输出摘要 outputs.csv不包含清单自身、动态核验终端日志和最终摘要，原包另由自身 SHA256SUMS 检查。[CSV 表清单](counts.csv)列行数、字段数及原始字节摘要。超过 450,000 字节的表另建[连续块索引](table_blocks.csv)，每块最多 1,000 条，首末行号从 1 开始，按原 CSV 解析，不按物理换行截断。每块连表头用 Python csv.writer 默认方言、LF、UTF-8 无 BOM 序列化计算摘要。另一路顺序逐行回读至文件末尾比对。受限记录只给本地索引，不生成网页副本。

## 取得数据与补齐条件

- S01 使用 CPU/step2/01_data/raw/dataset.zip 与 step1/.runtime/nlr 中 598 个缓存数组。S15 使用上游 A4 归档及双种子补件，S04 使用本地固定 Git 对象，S02/03 使用历史论文与 KiltHub 表。S05 使用原抽样。当前全部只读。重建还需要历史公开版回读目录、原始研究环境和 本地执行包 `Training_step2_kit`。缺历史对象时从原项目备份按指纹恢复到隔离副本；不要从公开脱敏版回填读数。
- 本次补件的 [访问台账](../sources/search.csv) 记录访问和替代路径。下面是独立的抓取入口，仅用于授权的空白副本，不要在本轮冻结的目录重取。某些实时页面、公开项目提交和网络状态可能改变，重新取得无法保证字节相同。节点部分 GitHub 树接口不可用时，用公开页面对应的确切提交查树；不能执行下载的代码。

```powershell
$python = '..\..\step4\.venv\Scripts\python.exe'
& $python -B src/boards_fetch.py
& $python -B src/node_fetch.py --phase roots
& $python -B src/node_fetch.py --phase trees
& $python -B src/node_fetch.py --phase sample
& $python -B src/survey_fetch.py index
& $python -B src/survey_fetch.py website more public_index
& $python -B src/survey_fetch.py bundles h200 figshare
& $python -B src/survey_fetch.py figzip
```

以上为取证路径，不是对任何缺件的下载授权。受限记录、主机标识、上游缓存、代码归档和许可证分别按[来源说明](../sources/context.md)保留。当前版本仅供本地审查。
