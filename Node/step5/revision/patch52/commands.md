# Node_step5.2 复现命令与执行记录

## 版本及起点

工作根始终为 Node/step5。正式文件均写在该目录中。临时解压位置为 .runtime/patch52/kit，不随清单分发。执行包是 Node_step5.2_小范围程序修正执行包.zip，11 个列名文件逐一比对 checksums.csv，校验文件本身另记摘要。[现场记录](start.json)给出 ZIP、两套清单、HEAD、分支、状态、未提交差异摘要、24 项起点摘要和时间。[集成检查](integration.json)含原包文件散列及测试源码快照。包与外部脚本均未修改。

本地 HEAD 为 fff442288570957431b7394fbb74d5a543d927fd，分支 codex/mlenergy-phase6-step8，当前阶段在本地 Git 中显示未跟踪，已暂存与未暂存的跟踪差异为空。以 0c3b2fd2af149bf08c84ee1ab890592f69b810b7 的 467 条公开清单记录核对本地文件，全部匹配。额外保留清单本身组成隔离基线。上游复核按既有 freeze5r.py 的目录排除规则只读比对 94,728 个文件，[前](history_before.json)和[后](history_after.json)均无差异，缓存、环境和符号链接等排除项列于回执。未切换或重置分支。

Windows，Python 3.12.14，NumPy 2.3.4，pandas 3.0.1，PyMuPDF 1.27.2.3。使用已有 step4/.venv/Scripts/python.exe，开启 UTF-8，禁写字节码，优化级别 0。隔离副本无法从相对位置找到本机已有 .deps 时，在创建子进程前给 PYTHONPATH 添加项目父目录下的 .deps。未安装或下载新库。

## 外部核查

在原解压目录运行，STEP5_PATH 指向被测目录，OUT 指向仓库外新建的空临时目录。先在任何源文件修正前运行第一条，修正后运行后两条。输出 JSON 先在仓库外生成，核对标准输出、退出码后按字节复制，不复用已有文件名。

```text
python -B -X utf8 verify52.py --step5 "STEP5_PATH" --out "OUT/before_52.json"
python -B -X utf8 verify52.py --step5 "STEP5_PATH" --out "OUT/after_52.json"
python -B -X utf8 evidence/Node_step5_v51_独立审查.py "STEP5_PATH"
```

|程序|修正前退出码|修正后退出码|依据|
|---|---:|---:|---|
|verify52.py|1|0|[前](before_52.json)与包内原始结果一致，正好 9 项失败、10 项正控通过；[后](after_52.json)19 项通过。两次修后内容一致。|
|旧独立审查|1|0|[原版](review51_before.json)、[修订版](review51_after.json)，从 9 项失败到 0。旧脚本运行时清单为含当时测试和源码的候选，后续补入的是本轮回执、说明和复核维护文件。|
|原版全部方法|0|见下|[5.1 回执](unittest_51.json)原有 24 方法全部通过，说明旧测试不能检出本轮反例。|

## 阶段内单独复现

从 5.1 隔离基线各复制一份，先只加入相应的新测试运行并留证，再对修订程序执行相同测试。四组前置失败数含新原因字段、新边界和对照，不与 F01 至 F09 合计。旧测试断言的 AST 比对见[原有 168 处断言](assertions.csv)。

|相对于 Node/step5 的命令|原版退出|修订版退出|独立证据|
|---|---:|---:|---|
|python -B -X utf8 tests/test_admission52.py|1|0|[321 个四入口变体、25 项磁盘检查](approval.json)，原版 281 项不合预期，修后 346 项通过。|
|python -B -X utf8 tests/test_arithmetic52.py --evidence|1|0|[84 项核算](arithmetic/README.md)，原版 33 项不合预期。并行修正后以最终 lookup.py 再运行，逐行与 after.csv 完全一致。|
|python -B -X utf8 tests/test_events52.py|1|0|[48 个区间、动作和计数子例](events/README.md)，原版 25 个不合预期。|
|python -B -X utf8 -m unittest discover -s tests -p test_sum52.py -v|1|0|[7 个诊断方法](mask/README.md)，原版含子例 6 次失败和 9 次异常，修后均通过。|
|python -B -X utf8 revision/patch52/mask/replay.py|本轮增设|0|[原始缓存隔离重放](mask/replay.json)，24 份输出摘要不变。|
|python -B -X utf8 src/bridge5.py|本轮复算|0|原始四份 GPU 契约文件按 audit/gpu_contract.csv 逐份验签后只读复制。审计、参数、验证、结果共 [63 份表](bridge_tables.json)逐项比对，只有字段字典变化。|

审批回归在开发时发现起点 B=60 W 恰为合格值，初拟反例不成立。新增 60 W 合法正控，改用 61 W 做独立冲突，并按同一最终测试重新核对原版与修订版。未调整原有或随包断言。新增独立复核还覆盖 queued、warm、pass_NG、negative_s_NGC、deltaR_W、端点前缀等冗余字段。5.1 的 262 条审批原测试复跑，期望和状态均不变。25 条只改变评分与交接明细，5 条也更新拒绝说明，232 条全列相同，见[对照](approval_legacy.csv)。原夹具和旧输出归档照旧，两个变动的测试输出转入 .runtime/tests52。

## 完整候选隔离回归及封存

用原 manifests() 生成清单，复制全部候选文件及两个清单到独立 Node/step5 副本。逐一验证副本 SHA-256 后在副本根目录运行，测试工作区的生成物不覆盖正式目录。完整复核[回执](regression.json)含命令、退出码和输出。

```text
python -B -X utf8 -m unittest discover -s tests -v
python -B -X utf8 reproducibility/review.py --tables
python -B -X utf8 src/compressed5.py --check
python -B -X utf8 src/trace5_compute.py --verify
python -B -X utf8 reproducibility/review.py
```

- 五项均退出 0。原 24 个方法与新增 2+2+3+7 合计 38 个，无跳过。原包 42、扩展 110、查询 32 条全过。单测标准输出中的 unverified 1536 是无历史数据合成例，真实回放按键验证 10,752 行，无缺口。
- CompressedCoT 核查 170 个 X 窗、1,700 个掩码。Trace 核查 25 个窗、21 对、4 份 PDU 记录和 11 组 KIT 向量对照。完整副本测试后已列入清单的文件无变化。
- 初次在未复制上游材料的副本运行 bridge5.py 退出 1，因缺 step8/README.md。按原清单补齐四件后独立脚本执行还发现 lookup 模块路径问题，退出 1。已在 bridge5.py 增加阶段根路径并重跑成功。早期隔离副本 Trace 首次因找不到 fitz 退出 1，指定上述已有依赖后单独复跑、整套复跑均为 0。均未删减检查。
- 全部说明和证据就位后在阶段根运行 python -B -X utf8 reproducibility/seal.py，按 5.1 既有规则刷新两个清单，执行隔离解释器的默认复核。再次在无缓存的完整发布副本运行默认复核。files.csv 跳过既定发布辅助文件及自身，两清单均不计算自己的散列。变更清单对自身和两个摘要索引只标明角色。默认核验日志不包含自身散列。
- 本轮只复算受影响路径，未重新运行覆盖所有旧研究模块的 run.py --replay。其 309 项新旧比较逻辑已用现行目录核对，旧的全量双轮回执按历史版本保留。未从零下载、训练、新增物理实验、联网发布或执行下一阶段。
