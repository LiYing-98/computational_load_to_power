# 训练池的证据、调用和库存核账

本轮直接调用 Kestrel 在运模型。训练池日电量取决于给定日程和非作业时段的设备状态。以 E3 为例，8 台机共 192 台时。原训练模块只计算 32 台时的在运作业，其余 160 台时由联合层按明确断电记录补齐。模型输出中的 `UNASSIGNED_INVENTORY` 和 `scenario_inventory_kWh=null` 保持原样。断电为零、启停过渡忽略和在运差额为零均为人工假设。

## 历史依据

以下路径以仓库的 `Training/` 为起点。历史研究只用于选择方法和核对适用条件。

| 阶段及核查入口 | 继承结论与边界 |
|---|---|
| `step1/reports/executive_summary.md` | 工作量、时间和功率分开。功率较低未必对应完工电量较低。 |
| `step2/revision/reports/revision_report.md` | LoRA 从 8 卡至 64 卡时，观察到平均每台四卡功率下降 221.56 W。采样缺口会改变低谷时长的判断。 |
| `step3/revision/reports/revision_report.md` | 规模、阶段驻留和开工时刻会影响负荷。没有足够的活动日志证明跨任务的通用周期。 |
| `step4/revision/reports/main.md`、`step4/revision_2/reports/main.md` | 根据外部资源计划估算在运 GPU。扩散作业分段方案对代表选择敏感，保留同档常值 F。 |
| `step5/revision/reports/main.md` | CPU 采用双路 RAPL 顶层 0 和 2 的合计代理。C1 在 SD、LoRA 各为 241.56、260.30 W/台，只用业务类别确定。 |
| `step6/revision/reports/main.md`、`step6/exp_1/revision/reports/main.md`、`step6/exp_2/revision/reports/main.md` | 46 次目标作业缺少同台、同窗全部交流进线与分项的有效标签。未确定通用机内差额。由预算反求的容许差额不应作设备实测值。 |
| `step7/reports/main.md`、`step7/revision/reports/{main,history,interface}.md` | 修订版保留分项和部署边界，另修正部分信息下的判限。历史 K 回放覆盖 19 次完成作业、103 个完整相对刻钟。LoRA-04 仅有 4 次完成作业、13 格，SD-04 未进入联合前序回放。历史充分性见 `step7/revision/results/configuration.csv`。 |

本地修订版 166 件文件的 SHA-256 均与工作区 `.tmp_publish_step7rev_c905d6690c/verified_download.json` 清单一致。只读发布副本 `.runtime/aux1_c68e/publish_01/read.git` 中，基准提交 `3b94d5d093c862cdc8e8295f147050f0ae02b9fc` 下该目录树为 `7f4382a530dd16cd6b503719f32dd4045a1a0adc`，与训练修订提交 `932dd7dfcb5b5137d5b0bf7d49bad7d0e98f60f5` 的目录树一致。16 件运行文件还与 `step7/revision/audit/runtime_files.csv` 逐件一致。运行时复核七张模型表的 SHA-256。研究数据归属与许可见原目录 `audit/NOTICE.md` 和 `audit/rights.md`。

## 时序接口和证据位置

- 外部指定作业、机器、起止秒和槽位。各作业在独占双路 EPYC 9554、每台 4 张 H100 SXM 80 GB 的条件下运行。该适配器接收自然刻钟边界的 F+C1、M0、不限功输入。分段、限功及其他供电情景仍可在原训练接口中使用；联合接入这些分支前需先让热过程按事件推进。外部时长没有验证作业收敛或完成。
- `training.preflight` 先核对日界、时差、库存、档位、作业和状态表。部署与状态按设备和半开时段展开。错位或同机重叠会拒绝，缺项传递给缺失处理。状态表的 `schedule` 区分版本，`host` 对应实物。只有作业外且明确为 `off` 的状态计零。扩展状态 `idle` 需要正的单台整机交流有功 `idle_kW` 和非空 `source`，不得另加机内差额。
- `training.predict` 用原始请求字节调用 `step7/revision/prototype/run.py - --out <新目录> --case-id <情景>`。记录实际程序、参数、退出码、版本、警示、输入和导出摘要。进程退出码 0 仍需检查业务状态。若收到 `reject`，保留原因，整批训练功率留空。若收到 `partial`，受影响时段保留其他已知主机贡献。
- 以 `raw/hosts.csv` 为计算依据。G 为单机四卡合计，Cp 每台一次，K 为两者之和，N 为 M0 下的 K 加 Rp。先按事件和刻钟交集覆盖时长积分 N，再求同窗各台合计。当前每段边界恰为刻钟，交集长度只可能为 900 秒或 0 秒。仅以 `raw/q15.csv` 核对在运分项覆盖和功率，绝不二次叠加。主情景每台在运 Rp 为 0 W，E6 为 200 W，均不另补机内风扇或电源损耗。
- 每个训练调用目录的 `request.json`、`stdout.json`、`stderr.txt`、`raw/` 和 `call.json` 保留上游证据。`inventory.csv` 逐机逐窗记录电功率及异常。`windows.csv` 保留联合训练值、已知贡献、有效台数和原因。`coverage.json` 对照原始未分配秒数、联合层台时、库存覆盖率和有完整训练功率的秒数。已知贡献仅供追踪，缺失时不补入完整结果。
- 若要减少模型偏差，应先取得同一主机、同一时间的全部交流进线功率、四卡功率与 CPU 代理，再分运行状态计算差额。其次补充实际开关机时程、空闲功率、SD-04 真实开工日志及功率片段。E6 只用于测量假设变化对设施入口的影响。

## T03、T04 变更试验

在独立临时目录读入变更后的完整请求和状态表。除预检直接拒绝的用例外，均直接调用修订版。断言见 `tests/test_training.py`，首次留痕见 `audit/dev_train/test_01.log`。以下十项全部符合预期。

| 变更与判据 | 实际观察 |
|---|---|
| T03 删除 T01 首段断电，预期前 8 小时无完整库存电量 | 8 台时未知，训练有效 57,600 秒，全天库存电量空 |
| T03 改为有来源的 0.30 kW 开机空闲，预期多 2.4 kWh | 仅前 32 窗增加，台时为在运 32、断电 152、空闲 8，增量 2.4 kWh |
| T03 空闲无来源，预期功率空 | 8 台时未知，返回 IDLE_POWER_OR_SOURCE_MISSING |
| T03 空闲指定 0 kW，预期拒绝 | 预检拒绝，仅明确断电可计零 |
| T04 S1 少一台，预期不完整且同时段 L1 仍保留 | 训练有效 79,200 秒，同时段保留 10.295449 kW 已知贡献 |
| T04 S1 一台少一个槽位，预期整组缺项 | 返回 UNSUPPORTED_STATE，训练有效 79,200 秒，同时段 L1 保留 |
| T04 L1 与 S1 同占 T01，预期拒绝 | 预检定位 T01 第 36 窗冲突 |
| T04 把 S2 移到 S1 结束时接续，预期台时和日量不变 | 在运 32 台时，日电量 79.491532 kWh，交界两侧各 8 台在运，无重复 |
| T04 同机两作业给不同硬件，预期拒绝结果不被状态表补全 | 原进程退出码 0、返回 HARDWARE_CONFLICT，训练有效 0 秒 |
| T04 作业晚 300 秒起，预期拒绝本适配器尚不支持的输入 | 刻钟边界预检拒绝，无模拟调用 |

