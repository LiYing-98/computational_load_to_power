# 设施接口、依据与独立复算

本页沿用 1.2 专业接口。1.3.2 的登记、授权和计量变更详见 [边界说明](boundary.md)。

本模块只覆盖同一时钟下单区、空气冷却、显热情景。所有场景均为 `formal=false`。计算完整、室温合规、可用热能力满足需求是三个独立条件。下文的数值用于复现实验，现场部署前需核对设备、计量边界、气象、热参数和初始状态。

## 1　调用与配置

`src/facility.py` 提供设施接口。联合入口按业务、状态、天气、控制和报告边界拆分后，每段只调用一次全站模型。传入的 server_kW 由 [集群分项汇总](meter132.md) 直接生成，不要求输出逐台主机 AC_W。完整服务器值未核定时，仍传递缺项状态，已知部分小计只能用于诊断。

| 函数 | 约定 |
|---|---|
| `make_site(n_hosts,n_cards,strategy='fixed',legacy=False)` | 生成可编辑的人工短例配置。前两个参数为全站装机服务器数和全站装机卡数。策略可取 fixed 或 capacity。仅旧版同站回归时允许六台 32 卡的 legacy 配置。 |
| `validate(site,origin)` | 读取完整配置，调用 cooling21.Config，按传入的真实起始时钟绑定控制相位。其余站点标识与热参数需一致。 |
| `initial(site,start)` | 冷启动或指定独立起点，场景初始值单独列在 site.initial。新例使用原生 initial，旧例使用 bridge21.map_initial 显式迁移两字段种子。缺热初态返回空。 |
| `point(site,start,dt_s,server_kW,weather,action,state)` | 输入左闭右开整秒区间，返回该段均值、分项、诊断和下一热状态。时刻为 ISO 秒、偏移 +08:00。state 为空时不重新启动。 |

站点字段须与上游 site_id、facility_id、layout_version、实装主机和卡数对应，spec.site_id 与 site_id 一致，spec.case_id 与 thermal_id 一致。spec 为完整制冷配置，起算时将 spec.start 绑定至本次实际起点。正常恢复必须携带完整 next_state。外层 `_origin` 为初次起算时刻，向专业接口回传前剥离。专业断点自身含版本、UID、校验和、时钟、剩余爬坡量、控制相位和暂存决策，任何字段均不可从室温单独重建。

weather 提供 `T_out_C`、`solar_W_m2`、`source`。action 可给 `control_mode`、`cap_kW`（电功率上限）、`set_C`（设点）及 `available_kW`（可用热能力）。气象也可附热能力，双方同时给出时由专业模型取小值。可用热能力显式空值表示缺测，省略表示无外加约束，零值表示已知全停。缺测或无可用模式导致后续热状态丢失，须补齐后从可信断点重放。切换阈值、温域、迟滞及 COP 有效外温下限保留专业定义。

## 2　参数来源与设备边界

| 模块及版本 | 实调及边界 |
|---|---|
| External/IT/step1/external.py 1.0.1 | estimate 接收 server_kW（服务器整机交流输入）和站点设备清单 plan。回复 it_kW 已含 shared_kW。采用 data/catalog.csv 的 N1、S1、R1 设备功率。N1 为整机代理，未另叠加光模块。 |
| External/Cooling/step2/revision_3/src/cooling21.py 2.1.2 | step 接收 site_IT_AC_input 和同窗气象。P_cool_kW 已包含内部耗电，不能另叠加冷量、分模式耗电和别名。 |
| External/Auxiliary/step1/auxiliary.py 1.0.0 | point(fixed_kW=aux_kW) 仅计辅助设备末端用电。示例中与照明和其他室内热量数值相等，热平衡按 room 配置进入一次，电平衡按辅助支路进入一次。 |
| External/PSD/step1/psd.py 1.0.0 | point 的双链效率 eta_IT 和 eta_nonIT 只作用于机外供配电。默认示例沿用 0.95、0.98。入口已包含全部支路损耗。 |

小站是可替换工程设定。每 16 台装机以内配置一台 Dell Z9864F-ON 交换机、一台 IBM FS5300 控制柜和一台 ATEN KG0016，三项代理功率分别为 1063.73、662、34.6 W，合计 1.76033 kW。数量按开局装机分组向上取整，在运台数变化不改变清单。机型、端口匹配、业务流量及冗余未做选型校核。实用时按实际设备与投运范围替换 plan。

小站以 C_winter.json 为起点，调整几何与装机。记 H 为主机数、G 为全站卡数。机房长 `6 + 1.5 × max(0, H − 2)` m，宽 4 m，高 3 m。单侧长墙外露并计太阳得热，屋顶无外露。室内照明 3 W/m²，其他室内显热 0.1 kW。围护传热、渗透、等效热容量倍数 5、设备温域和控制规则沿用冬季模板。合成设备总热能力 S 取 `1.1G + 0.6H + 4` 向上取整至 10 kW 的倍数，代表给定装机的示例容量，不进入实时 IT 功率计算。DX 每台额定供冷 10 kW、输入 2.5 kW，台数 S/10。FC 单侧风量 S/8 m³/s，净换热效率 0.55，等效压差 700 Pa，输送效率 0.65。两设备共享热上限 S，每秒爬坡上限 S/5。六台 32 卡小站为 48 m²、50 kW 热能力、0.244 kW 辅助功率。新例初始 24℃、前一出力 0、尚未启动，实际初态由 site.initial 给定。

旧站对照仅使用六台 32 卡原案例，按相同设备清单 2、1、2 台计 2.85866 kW。沿用原场景 24.25℃、前一出力 24 kW、照明 3 kW 与其他 1 kW，800 kW 模板只用于对应回放及指定专业例，不能直接作为小站选型。

## 3　核算规则与证据

完整入口均值为 IT/η_IT + (制冷 + 辅助)/η_nonIT，另核对末端各项之和加损耗。若热模型中断，完整制冷均值、入口均值和续算状态为空。专业 known_cool_kWh 按有效前缀保留，前缀具有全部支路时用前缀平均制冷功率再调一次 psd.point。完整支路有效秒数为 center_valid_s。known_center_kWh 只累计相同有效时域的完整支路，psd.known_center_kW 则是已知支路小计，两者不可换算。仅辅助功率未知且独立热参数已给时，原生热状态仍可推进。

A10 的 `evidence/facility/run.json` 保存实调入口、版本、来源摘要和调用次数。固定 IT 的 3 份 JSON 及 6 份 JSON.GZ 来自 1.1 的 new_A 同源时段、初态和天气，未调用业务模型。原始 IT 及配置摘要、策略 UID 取自续4的 `runs/joint_05/archive/summary.json` 的 JP_1_1 部分，索引见同目录 facility_sources.json。另有 example 原生跨日样例、repair.json.gz 补测、probes.json.gz 独立设备边界试验及 rejections.json 负例。check.json 由另一个进程读取任务书对照和真实回执，按子步重算显热、蓄热、FC 功率、DX 功率、积分及供配电边界。使用 Python gzip 解压 JSON.GZ 即可逐项查阅。mode_reasons 记录选择依据，events 保存切换及保护事件的段内偏移，原生求解器可能合并连续不变的平衡子步。

A09 的 `evidence/legacy/source/` 保留 1.1 同站混合日的原始分段、组回执、卡位、站点和汇总。tests/legacy_check.py 用这些数据重新构建 96 刻钟、24 小时与全日电量。对应的 1.3.2 重算结果取 results/old_mixed/segments.json。以执行组、实例、时间、卡位、特征摘要和 B 工件交叉核对，48 组时分成零需求、低端、内部、高端和满载。用旧实例功率除旧参考功率作为旧有效系数，依次替换参考、原始系数，再执行精确端点覆盖与限功，按实例时积分各步差额。细表见 inference.csv、bands.csv 和 windows.csv。旧方法及稀疏区分项收录在 check.json。该归因只对相同设备和业务执行成立。

解压复核包后在其根目录运行以下命令。无需模型权重，只核验存档。

~~~sh
python -I -S -B -X utf8 tests/facility_check.py --out . --read-only
python -I -S -B -X utf8 tests/legacy_check.py --out . --offline
~~~
