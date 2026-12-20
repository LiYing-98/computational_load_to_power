# B1 审核清单与证据复核

`reviews.csv` 只存有依据的审核决定。此次仅复核原有 IJAVA_0。IJAVA 文献 §3、§4 与表 1 对应同一台双路服务器，十分钟裸空闲的两路均值为 10.31 和 10.54 W，合计 **20.85 W/台**。这里沿用原报两路编号，不把 DRAM 列加入封装功率。策略未披露，原机值不能充当另一台机器的参数，也不能据此核算节点或余项。证据与来源见 `evidence/sources.csv` 的 IJAVA 及 `evidence/socket_readings.csv` 的 IR0000、IR0002。本轮复核依据已保存的原文核读记录，没有新增测量。

## 授权范围

| scope | 授权对象 | 还需核实的证据 |
|---|---|---|
| original | 原机对指定单态窗口的 CPU 查询，限一台 | 同机、原报或核实实测、已确认状态、背景、时长、端口、逐路满覆盖和全机合计。仅 S0 原机可接受窗口与主机均未记录策略，如指定策略则查不到 |
| planning | 指定 `target_id` 的事前命中 | 必须有独立迁移依据，来源与目标的平台、CPU、路数、策略、部署、目标状态和计量范围一致。仅有原机授权不增加覆盖 |
| delta | 指定配对的正式增量 | 两窗均须通过证据门，另核同机、策略、背景、端口、时序和对照控制。按后窗减前窗重算，S1→S2 和 S2→S2 还需同部署，后者还需不同请求档 |
| node | 指定状态的节点核算 | 另需同窗同权整机 AC、全部实装 GPU、无重复计量、独立余项依据 |
| residual | 指定状态可作为余项核账基准 | 另需同窗同权整机、全卡与封装资料，不得把倒算余项当作独立实测 |

五项各自评定。目标批准不创建原机授权，正式配对也不随单态授权自动开放。`evidence/windows.csv` 保留证据事实，`parameters/approved.csv` 只导出原机单态资格，`parameters/coverage.csv` 按不同目标计数。`results/step5_interface.csv` 分列原机、节点、余项与四种差值资格。一个目标下有多个支持记录时只计一次命中，查询按支持记录分列。

## 新增、审核与撤销

1. 先在源资料中核实来源、版本、主机实装、运行状态与策略，再重建 `evidence/{sources,hosts,windows,socket_readings,pairs}.csv`。不得直接修改派生表取得资格。逐路合计仅支持已核实 W 均值，累计能量须先另行核实有效时段和换算。其他计量口径暂留缺口。
2. 建立唯一 `review_id`。按 `record_id + scope + target_id` 维护递增正整数 `revision`。单态和整机、余项授权使用 `window_id` 及对应 C0/C1/C2，增量使用 `pair_id` 及 dC01、dC12、dC02、dC22。仅 planning 需填写 `target_id` 及 `transfer_basis`，其余的这两项留空。填妥审核者、日期、来源版本、主机、依据与拓扑证据。拓扑 JSON 的 installed_ids 是经核实的物理插槽集合，aliases 是通道到插槽的映射，须和同主机 package 域对应。
3. 对完成审核的独立候选决定，填写 `state=approved` 后，按 `src/approval4.py` 的 `load_register(阶段目录).fingerprint(候选行字典)` 计算 `evidence_sha256`。用 CSV 字符串值传入，不包含任何额外临时字段。指纹绑定完整非空审核字段（指纹自身除外）、来源、主机、相关窗口、逐封装读数；配对和指定规划目标还包括相应证据行。字典键排序，逐路按 row_id 排序，使用 UTF-8 紧凑 JSON。摘要用来识别版本变动，审核权限及来源真实性须另行管理。
4. 将决定追加至清单。撤销时追加同一授权键、更高版本、不同审核号且 `state=revoked` 的决定，保留撤销原因。最高版本未批准、冲突、证据不全或摘要过期时不使用旧批准。完全相同记录重复导入按一条处理。重放不会自动补写指纹。缺少清单或存在无法区分的主键冲突，整份清单暂停准入。
5. 查询与覆盖都使用 `load_register`。缓存按七份输入文件的实际字节识别变化。查询使用 `python -B -X utf8 lookup.py --input examples/planning_cases.csv`。事前迁移查询另须提供 target_id、platform、cpu_model、sockets、policy、deployment，mode 取 P，不能混入原机 host_id 或 record_id。S0 的 deployment 是拟部署配置标识，窗口仍须是裸空闲。测试用的显式 db 参数只用于内存夹具，命令行不会读取外部批准值。
6. 重新生成阶段接口和覆盖，查 `revision/b1_outcomes.csv` 的 effective、reason。当前没有完备的整机及余项证据，相关字段契约只在隔离夹具验证。任何新增真实来源仍需独立核实物理边界、映射和迁移适用性。

## 复核边界

从阶段目录运行 `python -B -X utf8 tests/test_b1.py`。真实快照断言留在测试中。合成主机、通过和未通过的决定均位于临时目录，实际覆盖函数只把试验结果写入内存，临时目录退出后删除。逐项预期、实际结果见 `revision/b1_regression.csv`。

`revision/b1_before.csv` 为旧版独立副本的现场记录，使用旧表格式和内存清单探针，验证旧代码没有读取新增或撤销决定、保留过期缓存、在新增窗口时触发断言。B1d 是清缓存后的对照。仅本地留存旧副本时可用 `--before` 复做该诊断。插入的旧版探针不具备新清单所需的证据签核，当前版另用完整的独立合成证据通过正向验证。
