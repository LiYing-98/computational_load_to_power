# 设施参数现场核对记录

适用提交为 0b2cb4ff163979c298953dc20aeaaf4a1bf87b3c。核对范围包含 JointPower/step2 的年度设施调用、四份站点配置、Step1 revision_1_3_2 的 facility.py，以及当前加载的 External 机外 IT、制冷、辅助、供配电函数。

## 输入与证据

site_fields.csv 取四套站点 JSON 的全部叶子路径，数组按位置拆开。每套 110 个叶子值，四套同名路径共 440 个值。表中的 probe 为 site_checks.json 中 tests 的键，空白表示该行主要按源码分类。列 A 至 D 的原值保留 JSON 字面量。路径中的「.0」是数组的第一个元素。设备以清单为主，未将每种可选的非示例设备、子项、替代单位全部展开成新行。

site_checks.json 收录 49 个设施级运行或拒绝用例，其中 45 个返回结果（含部分有效），4 个拒绝。另有闰日两种映射与改动气象原件的拒绝记录。输入来自已归档 C 首刻钟服务器功率 11.600230 kW。按 site → initial → bind 的实际设施函数链重放，涉及时序动作或替换室外温度的独立对照，均另列 extra_facility_action 和 override_T_C。没有重调 GPU、重新排程或重跑四套年度模拟。上游另有校验时应再从完整年度入口实施端到端测试。same_uid_as_original 仅表示制冷配置身份，不代表年度全部输入的身份。单点结果相同不能证明参数未使用，兼看分支和源码。

## 应先修正的配置歧义

1. 初始室温和初始出力分别出现在 spec.control.initial_C / q_initial 和 initial.T_C / Q_prev_kW。非旧版的初态取顶层 initial。只把前一处初温改到 25℃，实际仍从 24℃ 起算。改后者则从 25℃ 起算，首刻钟入口功率从 15.005264 升至 15.045965 kW。缺少 initial 时当前接口不自动从模板重启。应对双写冲突明确拒绝，保留初次起算和断点恢复两套语义。
2. 气象原件锁定 2026 年合成文件及 SHA-256。只改 spec.weather_source 不能更换数据，spec.start 也会被业务起点覆盖。闰日 helper 支持 mean/feb28，年度调用没有传入策略。冻结原基准并允许指定同契约的外部气象，或对未接入模式清楚拒绝。需要核对来源、时间覆盖、时区、缺测和恢复语义。
3. spec.control_mode 不是冷源切换的 strategy。原 step 读取动作字典，年度总是传空字典，标签回落 A。给 spec.control 添加 cap_kW=0.1 后物理结果不变。通过设施动作直接传入同一限制则在 423.709 秒触及室温边界。标签本身不能替代限电、设温和可用冷量。若现阶段只支持无动作，必须让不支持的动作显式报错。
4. control.hold_s、recovery_tol_K、recovery_tol_kWe 未进入已加载求解路径。两项容差改为负数在该设施入口也未报错。refine_dt_s 只做稳定步长校验，实际步进用 dt_s。应移到研究验证选项或标明保留字段，避免作为用户运行参数。包中现有数值没有证明求解器在执行这些控制。
5. 站点、spec、room、control 层级允许额外的拼错字段，dx 层则会拒绝。这里测试的是保留原合法字段的同时加入错拼字段。建议逐层识别输入，分离元数据、模型参数、试验配置和不支持项。
6. profiles.py 第 66 至 71 行只按站点顶层键登记，spec 被整块记成 effective。建议在实际求解后逐项登记输入、有效值、覆盖来源、条件分支和不生效原因。验收关注最终驱动或回执，不能只检查配置散列变化。

## 不应误改的项目

- eta_IT / eta_nonIT、aux_kW、共享设备数量和型号直接可配。eta_IT 从 0.95 改为 0.90 后入口从 15.005264 升至 15.786584 kW。辅助电功率增加 1 kW 后入口为 16.025673 kW。仅改变照明热强度不自动重算辅助用电总值。原 Auxiliary 的面积法没有透传，新增时需要明确固定值、面积法的优先级和热量分摊。
- Step1 make_site 中的站点尺寸、每 16 台分组和设备型谱是示例生成逻辑。本次 JP2 读实际 JSON，网络设备数量由 1 改为 2 即生效。共享设备还允许直接填类别功率、单台功率或总功率。若今后使用 plan.profile，应同时核定并记录实际生效的共享设备模板及依赖摘要。
- fixed 与 capacity 都可用。外温改为 17℃、其余相同时，前者选择机械制冷 1.524684 kW，后者选择自然冷却 3.111996 kW。两种策略比较应使用相同初态独立运行。
- cop_min_outdoor_C 四套示例显式设 10℃，省略时原专业 compatibility.json 使用 15℃。禁用自然冷却并令外温 2℃，制冷功率为 0.791172 / 1.285654 kW。应披露该兼容值，不能混同室外允许运行温域。自然冷却 cap_reentry_fraction 省略时兼容值为 0.005。
- DX 启用台数用于校验 available_cooling_kW 不能超过设备额定总量。单独增加台数不自动提高已声明可用能力。FC 风量同时给单机与总量时需一致。相同结果不必然是硬编码。
- 等效单区、交流 IT 边界、IT 全部转入该区热量、DX 净显热含配套设备且 PLF=1、单区室温适用范围等由当前专业模型限制。扩展需由相关专业研究核定。单位换算、计算稳定性和状态一致性检查应保留，不作为用户旋钮。

## 复算

在已还原原件的仓库外运行。将 REPO 换成固定提交仓库根路径。保留 Python 断言。第一条命令将 JSON 打到标准输出，第二条据本目录 site_checks.json 中的用例名生成字段表。

~~~sh
python -B probe_site.py REPO > site_checks.json
python -B site_ledger.py REPO
~~~

核心源文件位置为 JointPower/step2/src/{plant,bridge,engine,profiles}.py、JointPower/step1/revision_1_3_2/src/facility.py、External/Cooling/step2/revision_3/src/{settings21,cooling21}.py、External/IT/step1/external.py、External/PSD/step1/psd.py、External/Auxiliary/step1/auxiliary.py。
