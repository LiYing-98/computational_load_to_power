# CPU 规划查询与验算

查询和覆盖共读[逐项审核](../approval/README.md)。原机授权不含事前迁移。按最新有效审核、证据摘要和可信拓扑核查，撤销即失效。示例与真实覆盖分开。

在 Node/step4 中运行。程序只读本地表，使用 Python 3.12 标准库。指定 --output 时写 CSV，省略时打印 JSON 数组。数字字段用约定单位的纯数值。示例可在 PowerShell 中执行。

~~~powershell
python -B -X utf8 lookup.py --input examples/planning_cases.csv --output results/planning_answers.csv
python -B -X utf8 lookup.py --json '{"case_id":"demo","target":"C0","cpu_model":"EPYC 9554","sockets":2,"mode":"P"}'
python -B -X utf8 lookup.py --json '{"target":"C0","mode":"P","record_id":"IJAVA_0"}'
python -B -X utf8 lookup.py --json '{"target":"C0","mode":"P","cpu_model":"EPYC 9554","sockets":2,"gpu":"H100 SXM","gpu_installed":4,"nodes":100,"allow_scenario":true}'
python -B -X utf8 tests/test_ledger.py
python -B -X utf8 tests/test_lookup.py
~~~

## 怎样构造问题

- 从 [18 个原始输入](../examples/planning_cases.csv)复制一行，结果见[逐条回答](planning_answers.csv)。case_id 只供回连，不参与条件判断。question 为自由说明。目标 target 支持 C0、C1、C2、dC01、dC12、dC02、dC22、cut21、cut20、cut22、N。from_state 与 to_state 要符合调节方向。dC22 用后档减前档，cut22 反向。cut21 指排空后保留服务，cut20 指卸载回裸空闲。无队列、恢复及持续时间证据，不能推断兑现时限和电量。
- mode=P 不读目标机实测窗作预测输入。mode=K 需要 host_id 及审核过的独立 reference_window。当前未登记可迁移至未指定项目的标定组合，要求补齐主机和部署。Kestrel 的研究级代理标定见[逐折清单](../kestrel/training.csv)，不自动带入项目。
- 硬件用 platform、cpu_model、sockets、tdp_per_socket_W、gpu、gpu_installed、gpu_active。策略与部署用 policy、engine、model、deployment、service_instances、task_count。运行档用 rate_before_req_s、rate_after_req_s 或 batch_size。型号保留完整后缀和标点，仅忽略大小写及冗余空格。计数为整数，数值按十进制比较。明确指定的字段遇未知值不命中。未设策略时匹配到的不同策略分行返回，不叠加互斥情景。
- 输入 unit=node，只计同一状态下开机物理台数。省略 nodes 字段默认 1，显式传入空白或 null 拒答，合法输入回显整数台数。数值使用半角十进制，禁用下划线、千分符及单位后缀。fleet_nodes 描述全场，不参与二次乘算。多任务共享主机只保留一份基础功率，缺少共同运行实测时不能推算部署相互作用。关机待机、外部设备、设施冷却不在查询范围。
- 开启 allow_scenario=true 才允许条件估算，未匹配仍留缺项。拒绝未知字段和事后功率特征。无法解析的数值、负台数、总台数越界和卡数矛盾返回结构化非法输入。JSON 非法语法须先改正。

## 怎样读结果

| 字段 | 含义及边界 |
|---|---|
| accepted、value_W | 正式单机取值资格和瓦数。仅限通过计量核验且匹配的原机原态。指定 record_id=IJAVA_0 或 host_id=IJAVA 可查原文双路 Xeon E5-2630 v4 空闲封装合计 20.85 W。10.31 与 10.54 W 来自不同封装，不加 DRAM。策略未披露。仅给同型号与路数、强行指定策略或要求复制到多台均不能直接给正式值 |
| reported_W、reported_node_delta_W | 原文 CPU 参考量、同档整机差值。P09、P10 的 4→8 req/s 分别为 0、+28 W，整机相应 +47、+76 W。两卡实装口径保持不变。这里的零差是原报整数差，未证明真实功率完全不变。[表 III](https://arxiv.org/pdf/2609.29707v2#page=5) |
| scenario_W、scenario_kW | P04 启用类比后展示 NLR 平台跨节点 64.1 W/颗 × 2，按同配置开机数折算条件总量。P03 默认不启用，P06 普通服务器缺迁移支持。[附录 A](https://arxiv.org/pdf/2604.07345#page=34) |
| proxy_W | 只为代理保留，未登记适合当前查询的代理记录时留空。运行最低值、短时无活动或其他主机空闲均不能补正式参数 |
| subtotal_kW | 正式单机值乘同状态开机数再除 1,000。零台只表示该组开机小计为零，单机值依然未知 |
| source_id、record_id、host_id、path、limits | 证据、分支、匹配路径及限制。available、missing、next_field 分别说明已有信息、缺项和优先补证。request 为原始输入回显 |

18 个规划问题均未得到可直接给未知机器使用的正式值。其中 P04 有条件折算，P09 与 P10 有文献对照，三个案例的 accepted 均为 False。P18 缺少同机基线和余项支持，不能生成整机点值。应用方须分列读取这些字段，不可将空单元格或 JSON null 转为零。

[核算结果](../tests/ledger_results.csv)保留任务书 25 个输入及额外边界测试。[查询验收](../tests/lookup_results.csv)核对原案例、原机回查、非法输入及测试库增删。合成输入只在内存和验收回执中出现。命令重写各自回执，不改研究证据。
