# 上轮独立审查答复与试验履历

原版只读全检通过，仍能用新增反例复现四项问题。[旧检查原始输出](../audit/baseline111/oldfull.out)只证明原 40 条命令所覆盖的条件。本页将原缺陷与本轮开发中发现的问题分开。各条款最终状态由[联合矩阵](../acceptance_matrix111.csv)、[逐例观测](../audit/observations111.csv)和外层解压结果确定。

## 一　参数的间接作用

|条款|核对与答复|证据|
|---|---|---|
|DEP-01|按各部署组的 L、B 实际选列追溯。候选查表、覆盖、检验、说明及未触发单列。循环、断链与不唯一来源各有反例。|[预期](../audit/plan_dep111.json)、[逐例结果](../audit/dep111/cases.json)|
|DEP-02|原版搜索错误的来源键，漏掉 L4+B0 至 B5 的三列 KV。按实际消费路径判定精度是否入模，保留不使用 KV 的 30 组对照。|[旧复演](../audit/baseline111/ledger.out)、[实选投影](../audit/kv_projection.json)|
|DEP-03|分别处理缺省、显式、自动精度及覆盖，独立检查共享父量的选列关系。截顶使结果相同也不擦除入模事实。|[专业专项报告](dep111.md)、[真实调用](../audit/dep111/live.json.gz)|
|DEP-04|原版遗漏了 GPU 档案与实选列的映射。16 轨 20 条组记录逐一检查，每条均有五个档案供值关系。|[原反例](../audit/baseline111/gpu.out)、[执行包检查](../logs/roles111.json)|
|DEP-05|补核多部署、缓存、逐秒查询和跨进程恢复，核对接口台账与导出，检查新旧参数口径。|[查询](../audit/dep111/query.json)、[参数复核](../audit/par/check.json)、[口径](../contracts/par_changes.md)|

## 二　命令与报错必须来自同一次执行

[原版复演](../audit/baseline111/oldcli.out)只改最后的 0 为 1，保留原拒绝文本和退出码。在旧派生表尚未生成时，该伪证据可被原验收程序接受。旧包原始 23 条命令本身仍符合其定义。

|条款|核对与答复|证据|
|---|---|---|
|CMD-01|逐条登记 18 个破坏查询和 5 个错误选项，保留完整顺序、同名选项及动态路径。|[预登记](../audit/plan_cmd111.json)、[23 条实参表](../audit/cmd111/command_plan.csv)、[独立 23 条](../logs/cli23_111.json)|
|CMD-02|按工作目录、准确入口、父命令、时序、脚本摘要、解释器与子记录绑定。|[原始批次](../logs/damage.json)、[关联校验](../tests/cmd111_linked.py)|
|CMD-03|另实际运行合法一秒查询。正常返回的首秒、run_id 和功率均有独立来源。|[实测](../logs/cmd111_legal.json)、[逐例](../audit/cmd111/cases.json)|
|CMD-04|分别篡改单项、身份、路径和有序实参，确认即使保留表面正常的错误文本也会语义拒绝。|[变异清单](../tests/cmd111_mutations.py)、[命令报告](cmd111.md)|
|CMD-05|对待生成、已有旧汇总及复原状态分别用独立副本运行。重做 74 个原变异检查和六组 CPU 反例。|[原变异回执](../audit/evd11/faults.json)、[本次记录](../logs/cmd111/)|

## 三　跨平台生成回执

|条款|核对与答复|证据|
|---|---|---|
|SER-01|旧版 JSON 内容相同，默认换行改变 5,361 字节，导致下游聚合摘要失效。系统登记版本、真实运行、重写件、计划和原始外件。|[原复演](../audit/baseline111/lf111.json)、[全件登记](../audit/serialization_index111.csv)|
|SER-02|确定性回执按二进制原子替换。格式、压缩与原件策略单列。|[格式及验真](../contracts/serialization111.md)、[写入自检](../audit/ser111/selftests.json)|
|SER-03|Windows 原生解释器，分别模拟 LF 和 CRLF 默认值。每条进程先实读字节探针。核对初始、干净、局部、连续重写两次和最终只读状态。|[逐命令](../audit/ser111/replays.json)、[逐文件](../audit/ser111/rewrite_audit.csv)|
|SER-04|单独改变数值、数字类型、字段、单位、退出码、重复键和换行。恢复原字节后再次验证。|[逐例](../audit/ser111/cases.json)|

## 四　完成回执与首次封存

|条款|核对与答复|证据|
|---|---|---|
|LOG-01|按六字段严格对象、真实 JSON 类型与运行身份交叉检查。普通、诊断、恢复及离线入口共同执行。|[读取守卫](../src/guard.py)、[专项记录](../audit/log111/cases.json)|
|LOG-02|旧版误接受布尔 true 变整数 1。新版逐项覆盖同值异型、重复键、合法未核定和热态失效。|[旧样本](../audit/baseline111/reference.out)、[专项报告](log111.md)|
|LOG-03|封存前将已提交事实与待登记计时逐段对照。同进程与跨进程恢复保留各自依据。|[执行凭据](../src/telemetry.py)、[断点约定](../contracts/recovery.md)|
|LOG-04|旧版可把 dummy=999 的假调用计数封存。新版核对计数的形状、值和区间，另核进程与游标，覆盖三个写入时机。|[旧样本](../audit/baseline111/combined.out)、[故障现场](../audit/log111/raw.json.gz)|
|LOG-05|末指针已提交但计时未写时只补导出，已经封存而缺完成回执时只补完成回执。原始历史保留，未发生的预测和积分不计入。|[恢复检查](../audit/rec/check.json)、[逐例明细](../audit/log111/cases.json)|

## 五　共同回归

CHK-01 以[分段和状态对照](../audit/restart.json)、[跨作业三秒](../audit/core/change3.json)与[七组部分计量](../audit/partial_windows.json)核验。CHK-02 对照[事件积分](../audit/physical111/check.json)和[逐表差异](../logs/compare16_111.json)。CHK-03 合并原断言 ID 与本版预登记用例。CHK-04 先形成[预审样本](../audit/delivery/preflight.json)，再以外层真实压缩包实施独立检查。详见[完整命令](procedure.md)。

## 六　本轮新增发现及处理

1. 首批实算将整机物理卡数与部署实例宽度混淆。B 的 8 张卡与单实例 4 张、C/D 的 4 张与单实例 2 张可分辨这项错误。保留[失败证据](../audit/dep111/first_width_diagnostic.json.gz)和[补充规则](../audit/dep111/plan_width_addendum.json)，回查登记、绑定与实际槽位。按选中公式拆分 F6、F14、F42、F43 共享父量。本轮重新启动全部受影响实算。前一批[失效清单](../audit/trial1/history.json)不用于本次判定。
2. Windows 虚拟环境启动器与工作进程可能不同。首轮发现仅凭工作进程 PID 无法识别被篡改的启动记录。补入父进程身份与跨记录比对，增加布尔值、原 PID 加一和发起者 PID 三种注入。旧版 REC 试验也发现未提交尾断点带新进程凭据，按提交事实复核，详见[首次诊断](../audit/log111/initial_checks.json)和[进程补充计划](../audit/plan_log111_identity.json)。
3. 早期故障试验试图用严格 JSON 写入非法浮点输入，写入器先拒绝。修正为在隔离数据中显式生成原非法字节，正常写入器仍拒绝非有限值。另有并行试跑早于交叉输入、业务验真文件及参数索引生成，补齐前置条件后重跑。见[初次失败](../audit/trial1/first_failures/)及[重跑历史](../logs/history/)。
4. Windows 文本模拟初测 LF 模式实际得到十六进制 610d0a620d0a，原因是 Path.open 以位置参数传递 newline。补足位置参数和关键字两条路径，LF 探针为 610a620a，CRLF 探针为 610d0a620d0a。先做[阶段复验](../audit/trial1/ser_stage.json)，正式结果只计完整重演。期间更新测试源码登记的旧日志保留于 history，不作为额外断言。

