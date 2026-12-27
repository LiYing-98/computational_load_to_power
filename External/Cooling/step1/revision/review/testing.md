# 修订对照、测试映射与失败记录

## 检查原则

[修前单测](before_01/unit.log)和[异常对照](before_01/faults/faults.json)保留原程序实际结果。修前执行成功只说明完成了诊断。[第一次修后运行](after_01/summary.json)和[第二次修后运行](after_02/summary.json)分别绑定各自导出文件。查看 [逐项修前修后对照](case_comparison.csv) 可定位 79 个专项检查的原始标识和回执。

| 原测试组 | 本轮保留与扩充 |
|---|---|
| [test_thermal.py](../tests/test_thermal.py) 16 项 | 原件逐字节迁入。额定与非额定 COP、效率域、热负荷与缺口、机房几何和区间分配、热容、容量跳变、实际爬坡、传热极值、按秒计量一并保留 |
| [test_series.py](../tests/test_series.py) 21 项 | 原测试名和未冲突断言全部保留。对齐与 UTC、短窗和末步、缺口、覆盖、非法输入、续算、控制与恢复、包络、异目录运行仍逐项执行 |
| [failures.py](../failures.py) 29 组 | 原程序逐字节迁入。保留故障和正对照，含真零值、过载、停机、越带后恢复、越效率域、首步失约、恢复截尾与可行小请求 |
| [test_revision.py](../tests/test_revision.py) 新增 14 项 | 3 项长窗和配置、2 项非整时钟及外来策略、4 项输入与配对、5 项连续响应与考核 |
| [独立验算](../independent.py) | 复用原相对蓄热法检查 546 键与压力例，[新增重建](../recompute.py)核对主轨迹、控制周期、爬坡子段、预冷与移峰的原始导出 |

### 唯一涉及旧断言的替换

`FlexTests.test_different_grids_not_substitutable` 原先还要求对未预先列入基准的 100.5 秒限电动作抛出 ValueError。该要求会把输出准备和实际动作绑定。本次保留第一条断言，拒绝把来自另一 prepare 的基准用于当前网格。原第二条改为验证独立动作网格精确覆盖 [100.5,200) 秒共 99.5 秒、策略可行、A 所有点不变、A 没有新增 100.5 秒物理边界，并增加 1,200.5 秒超出声明时段的拒绝断言。旧测试原件仍在父目录，复审包附[定点差异](test_series.diff)。

`test_no_temperature_clamping` 原断言全部保留。900 秒停机输入会自动细分，第一次越效率域时返回真实越域温度，下一次继续调用被拒绝。标准故障序列另在 355 秒达到 30.046124℃ 后停止。仅越带、仍在效率域时继续模拟，历史最高温及越带记录保留。

### 自有新增测试定位

| test_ 之后的名称 | 验证重点 |
|---|---|
| long_window_full_state | 两窗终温、跨窗末冷量、能量、峰值与连续计算一致 |
| long_window_remainder_crossing_and_violations | 7 秒步、0.25 秒尾差、越带后恢复、效率域外不补齐 |
| config_guards | dt、refine_dt、反馈、恢复和爬坡的非法配置拒绝 |
| cuts_read_and_undeclared_windows | 切点可读、跨 0.25 秒真实输入、未声明 13.7 秒窗口积分 |
| foreign_action_and_fractional_comparisons | 无关有效指令、精确私有控制边界、时段配对和闭合 |
| csv_missing_and_prefix | CSV 前后缺容量、停算位置与未知观测 |
| missing_key_and_zero | 无序天气行、字典漏键、生成器、非法值与明确停机 |
| policies_primary_scan_and_candidate | 主指令、单键、扫描、空请求与范围 |
| counterfactual | 800/50/800 和 800/800/800 同时比较主摘要和严格判定 |
| no_endpoint_as_energy | 下降、上升、零速率、折点和积分面积 |
| fixed_other_control_period_and_unrelated_policy | 10 秒控制 180 次更新、720 子步，1 秒局部面积及附加策略隔离 |
| fixed_missing_recovery_or_baseline | 缺口、恢复截尾、无效基准与原始判定分开 |
| fixed_domain_and_power_guards | 首次越域保留及控制、积分、切点错误拒绝 |
| fixed_first_second_day | 同一日附加 14:00:01、11 秒报表、无关策略与变序，完整施令且判据不变 |

## 开发和验收过程

- 修前 [clocks](before_01/clocks.json) 的 13 项不匹配及 [contracts](before_01/contracts.json) 的 16 项不匹配均原样保存。修复实现在正式模块，开发复测见 [输入回执](dev_contracts_01.json)、[时钟回执](dev_clocks_01.json)。
- [单键试算 01](dev_fixed_01.log) 在写首段表时同时展开两个 dt_s 字段，退出码 1。配置步长改为 configured_h_s，子段真实时长保留 dt_s。[单键试算 02](dev_fixed_02.log)通过。失败草稿未列为正式结果。
- 独立程序的两次早期逐步试读分别暴露单位和参考处理问题。初次把 actual_ramp_kWth_s 当成秒，误要求第 361 行 −0.04919361600002503 与 −0.04919361600000229 完全相等。现按速率用原规定数值容差，真正的时间字段仍精确比较。另一次将 A 同自身比较时采用不同舍入路径，曾在 55,800 秒给出虚假反弹时刻。现先核对 A 与解析平衡解一致，再用 A 自身相减。正式复算命令和结果另行存档。
- [排版首检](layout_01.log)检测到表格内的提交链接超宽。把长链接移到段落并重新生成，见[复检](layout_02.log)。该变化只涉及报告。
- [旧版 45 个导出](legacy_comparison.csv)在正式结果生成后独立比对，31 个字节一致。其余由状态字段扩展、版本和完成清单变化造成。所有新旧共有的被比较值一致。旧导出从未作为模型或复算输入。

版本条件、范围、批次和复审结论见 [复审索引](README.md)。

### 汇总程序的兼容性记录

[首次汇总日志](collect_01.log)中，修前 candidate.C_missing_pre 为未处理的 KeyError，原回执用 unexpected_error 保存，未给 observed 字段。汇总程序已兼容两种记录，保留原异常全文。[第二次汇总](collect_02.log)完整写出 79 组逐项对照。两轮模型验收回执和所有正式计算均未改动。
