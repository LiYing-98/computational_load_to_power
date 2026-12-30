# JointPower 1.3.2 后端与资料契约

## 一　入口与返回值

从仓库根导入 `JointPower.step1.revision_1_3_2.src.backend`。Python 对象使用严格 JSON 同义的字典和列表。CLI 使用 `-m JointPower.step1.revision_1_3_2.cli`，同一部署经同一规则集解析。CLI 读入时拒绝重复键和非有限数。动态比例优先传十进制字符串，其他专业数值使用有限数值。输出用 `--out` 选择 1.3.2 下不存在的新文件，未指定则打印。

| Python 调用 | CLI | 主要约束及返回值 |
|---|---|---|
| validate_config(config, schedule) | validate | 全窗物理预检，按部署记录选型、缺项和专业工件状态。结构通过不能替代完整电量 |
| resolve_models(config, schedule=None) | resolve | 以部署为键返回静态信息、分层可用性、所选层和 readiness。允许只查静态资料，缺调度时不核定物理计量和整站完整性 |
| predict_snapshot(inputs, config, state=None) | snapshot | 仅一个恒定驱动区间。state 为专业热状态，显式 --initial 使用站点初态。未提供时保留可算分项 |
| simulate_period(schedule, config, weather, actions, state=None) | simulate | 整窗调用，返回分段、窗口、统计与可续算断点。CLI 续算另用 resume |
| resume_simulation(checkpoint, schedule, config, weather, actions) | resume | 用 --checkpoint 指向独立的完整断点 JSON，报告窗在断点时刻开始，按原模式提交历史和已承诺分配行 |

若只掌握部署资料，可调用 `src.gpu.resolve(source)` 或用 resolve 直接传入 [单条资料](../configs/sources/profile_route.json)。如只需静态解析，可调用 `src.features.resolve_source(source)`，不读取预测权重。后者仍依赖原专业源码、契约和所选档案。输入的 context 直接沿用任务书交换格式，无测试驱动代算。

## 二　最少补录和查库

1. [规范列及类型](fields64.csv)、[分层投影](matrices.json)、[组合并集](pairs36.csv)、[逐条中文规则](rules.csv)、[资料区](auxiliary.csv) 和 [规则来源](rule_sources.json) 同时提供。正式特征只放在 features。查库键 gpu_profile_id 与 features 同级，模型档案及辅助资料置于 context。F3 与 F8 一致后核定 F9 及同格式 F14，细节见 [精度与补录](precision132.md)。模型档案不命中或受限时，可明示同口径结构。只选择档案默认不采用基准摘要。
2. 在整站调用中，GPU 计数复用每个实例的卡位和部署 cards，型号复用有效卡位对应的 hosts。reuse 是内部融合信息。不能以整机装卡数或总池规模代替实例卡数。目标卡限优先 limit_W，标量用于本机每卡，列表从零开始按物理槽号对应。单槽缺值时回退目标 gpu_tdp_W，两者均缺则该卡功率未核定。基准型谱额定独立入模。实物 TDP 与基准额定具有不同用途，两者数值允许不同，同一口径的来源冲突必须纠正。
3. 已知量见 values 和 ledger。每个规范键只出现一次。候选中的 value、source、record_key 和 dependencies 保留原始输入、查库依据、运行配置复用及派生候选。专业数值在完成类型和整数约束后按 float64 规范化。auxiliary 保存版本档案、原键映射、长度统计、KV 解析及适用性。额外的全站资料不进入矩阵。
4. 所选 L/B 仍需的原始资料在 missing_inputs，所有层缺项在 all_missing_inputs，按键去重。层内的 missing 是用于诊断的专业列缺口。用户应查看根项的 alternative，查表与同口径明示任选其一。未选择时通过 available_pairs、levels 和 combinations 查询。选定却缺项时不降级，专业调用不可用的实例保留错误和已知其他分项。结构与显式参数冲突直接报错。
5. readiness 分列 static_available、weights_ready、execution_ratio_valid、physical_limits_known、instance_metering_ready。核查 layout.physical_layout_valid、allocation_valid 和 allocation_issues 可区分设备占用错误、型号冲突及限值缺失。weights_ready 仅表示所选专业工件就绪。站点完整性在实际输入气象、控制和初态并调用后才能确定，静态阶段 site_inputs_complete 留空。实际报告还需核对 coverage 及 center_kWh。不能以已知部分的和冒充完整值。

## 三　计量与版本

配置示例见 [整站输入](../configs/L4_B5.json) 与 [不同部署不同层](../cases/independent.json)。config 包含 site、hosts、deployments、bindings、catalog、donors。schedule 包含 meta、start、end、states、jobs、loads、bare 和可选 cuts。weather 与 actions 独立按有效区间给定。业务时标为 UTC+08:00 的整数秒，左闭右开。业务保留 JP-annual-1.0、JP-rho-1、planning 和自身版本，联合结果另记 JP-1.3.2、S8R2.1、raw_ratio_v2、cooling21/2.1.2。

- 实际执行比例按 fraction 或 percent 明示。共享组对每一同质实例使用一次在线与批量执行量之和。不同实例分开计算。B0 也校验比例。精确 100% 先调用 B 保存原值，再将计量系数置 1。其他点使用原始值，禁止把临近 1 的数四舍五入为端点。
- 逐段 inference 保留原始比例、投影摘要、专业工件身份、单逻辑实例参考功率、原始及采用系数、卡位、各槽上限及逐卡计量。training 保留作业与候选。hosts 保存主机分项依据及分配明细。分项功率 power_kW、各层限值及规则详见 [物理与 CPU](boundary.md)、[训练](training.md) 和 [设施](facility.md)。
- 各窗按实际秒数积分。完整量、已知量和有效秒数分别保存。完整窗口缺项时不计算完整期间峰值、负荷率或 PUE。负荷率按等长完整刻钟均值峰值计算。主机或设施未知时不对其补零。热状态中断时不自动重启。
- 静态缓存键包含资料、部署标识、版本及选型，专业计量键另含工件、投影、精确执行比例、物理卡位、逐卡限值和来源。模拟内的复用限同次调用。进程间靠断点校验，不传递预测缓存。专业工件在一次运行期间需保持不变，文件损坏或丢失不能沿用未经核验的结果。

## 四　异常处理

[机读接口及诊断分类](api.json) 列出异常片段与应对。错误类别为集成层的诊断索引，运行时仍保留具体异常文字、对象、时段或专业回执。拒绝表示原始事实互相矛盾或输入域不合法。缺参时可查询可选层，或报告缺失影响的分项。热状态中断需修复驱动并从前一有效状态恢复。

## 五　1.3.2 的输入迁移和计量

不再要求提交逐卡或跨机功率份额。物理资源仍须完整登记和执行，见 [跨机无份额示例](../cases/cross.json)。旧部署中合法 JSON 的 `slot_weights` 和 `weight_source` 被识别、提示并剔除。原始输入由调用方保留。预检与选型查询的 `migration_warnings` 给出旧字段及处理方式，正式时段结果见 `validation.migration_warnings`。旧值不参与选层、限功、缓存、历史和承诺。非法 JSON、非法上限、重复占用等仍然拒绝。训练卡档插值的 `weight` 和专业工件就绪的 `weights_ready` 保持有效。

每个实例先取 `precap_W` 除以实际占用卡数得到 `average_precap_W`，再按各卡上限计算 `card_meter[].used_W`。卡级 `precap_W` 等于单卡均值。实例 `limit_W` 合计字段仅供诊断。实例回执另含 `known_cards`、`known_W`、`capped_cards`、`reduction_W` 和 `unresolved_reasons`。未知上限使相应卡、实例和依赖的完整量未知。可知小计不会进入设施接口。纯算术核查可调用 `src.gpu.meter_cards(precap_W, limits_W)`，输入限值应已按目标槽位完成回退。正式整站调用经 `src.gpu.metered` 和携带 `physical` 的 `predict`，见 [计量说明](meter132.md)。

生产默认不开启整机诊断。可在 `config` 顶层给布尔值 `emit_host_power`。默认和显式 false 都不调用整机交流功率生成器。设为 true 后额外给出 `hosts[].AC_W` 和可核定整机小计 `power_kW.resolved_hosts` 及其积分字段。正式 98 例诊断导出在读入原始场景后显式启用，原始场景文本保持原样。要精确重做诊断导出，使用以下方式。

```python
from JointPower.step1.revision_1_3_2.cli import load_case
from JointPower.step1.revision_1_3_2.src import backend
x = load_case("JointPower/step1/revision_1_3_2/cases/cross.json")
x["config"]["emit_host_power"] = True
report = backend.simulate_period(**x)
```

`JP132-state-1` 断点绑定配置、业务身份、专业依赖、热状态、历史与已开工作业的已声明分配承诺。恢复时使用签发时的诊断模式，旧断点需重算。按 [恢复契约](state132.md) 传入原始行及完整前缀。原始历史或待履行承诺改变时，先定位差异并回到适当的可信断点，必要时从头重算。允许更新与历史、已承诺分配、固定登记和占用约束均不冲突的未来独立驱动。
