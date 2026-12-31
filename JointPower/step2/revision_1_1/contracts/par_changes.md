# 参数采用、来源与复核接口 · Step2 专项修订 1.1

本页补充 [参数登记](parameters.md) 及 [服务器与推理档案](hosts.md)。接口仍读取原业务绑定、主机和站点三份配置。原模型文件、参数和业务均不变。旧运行的封存身份不能转作本版新证据。

## 调用方需要处理的变化

- 显式填写 deployment_dtype 时至少给出 dtype、kv-cache-dtype 中一个字段。两个值均按冻结 Step8 规则预检，即使另一个输入优先，或本次 L/B 不消费 KV 特征，也会拒绝错拼、非文本、null、空对象和多余键。明确支持的值为 bfloat16、float16、half、float32、fp8、fp8_e4m3、fp8_e5m2、auto。省略整个对象与显式 auto 含义不同。此处词表与权重精度别名分开。
- KV 元素字节数依次使用明确的 kv-cache-dtype、明确的 dtype、已登记模型的配置默认值。auto 让出该层优先级。缺少可核实的默认时保留未知。覆盖只作用于该消费者。权重精度取自已提供的基准特征，或在授权后由同一登记档案给出。
- model_profile 中 model_id、config_revision 按登记对匹配。adopt_benchmark 只能为布尔值，省略为假。basis 填写后必须是非空字符串，授权时必填，未授权时仅留痕。不得将功率、限值或嵌套对象放入说明。关闭授权可能使某个 L/B 组合因资料不足失去可用性，调用方需检查 available 和 missing。
- 使用 C0 时只计空气热容。C1 采用 k_C 倍空气热容，其 components 应当省略或为 null。C2 采用空气与构件有效热容之和，不使用 k_C。构件身份与机外设备身份只作登记，机外设备单耗由 device 或显式单耗确定。训练剩余功率的借用关系由 donor 决定，difference 为必填说明，不能用它改变瓦数。

## 一条记录如何解读

在 results/场景/轨迹/effective.json 的 rows 中先按 path、group 定位。对同时复用同一档案的部署组分别核查。run_id、start、end、scope、version 表示有效范围。使用分项时段明细来识别实际占用、触限和设备启停。

| 字段 | 口径 |
|---|---|
| raw、original | 配置原值、档案原表值。无原表映射时后者为空。输入是否缺省可结合 supplied、原始配置或对应 source 核查 |
| normalized、accepted、derived_value | 归一值、解析候选和派生值。未采用的候选保留用于定位原因 |
| effective、adopted | 本台账行所列消费者实际采用的值。未采用时均为空。若为结构上不适用的空值，另查专业来源的 state 和适用性 |
| parsed、status | 通过解析与用途分开记录。used 为消费，clipped 为裁剪后消费，validated 为仅校验，recorded 为说明或追溯，inactive 为支路关闭，not_triggered 为条件未触发，overridden 为更高优先级来源已采用，missing 为缺项。显式非法输入在解析阶段拒绝，诊断见测试原始回执 |
| consumer、consumers | 主消费者及按消费者展开的状态和采用值。KV 输入可分别查字节推导、所选 L/B 的 KV 特征、权重精度。拒绝项不进入成功运行台账 |
| model_used、projection、selected_dependencies | **仅表示进入推理 L/B 特征投影或其已选派生依赖**。CPU、训练、设备及站点计算以各自的 status、consumer 和分项记录为准。例中 hardware.inference.C_W 的 model_used 为假，仍由 engine.dispatch 按活动推理主机台数计入 |
| source、reason、unit、priority、condition、evidence | 原始来源、说明、单位、优先级、条件及证明位置。驱动系数见 driver，专业分支的原始值查 binding.json、selection.json.gz 和 training.json |

对照时，年度台账负责回答哪些值被采用。站点隔离试验中 raw.value、site_solver_input 和 effective 保留专业层原始回执口径，表示传递及解析的候选，实际用途另查 processing。C2 的非空构件数组由父项直接读取，按各子字段和独立热容算式复核，避免只遍历叶子时把父项错写成省略。

## 复核与再生成

从 revision_1_1 根目录进行标准库只读核验。

~~~text
python -I -S -B -X utf8 tests/par_check.py
python -I -S -B -X utf8 tests/host_offline.py
python -I -S -B -X utf8 tests/inventory_guard.py
~~~

首条命令同时重做探针、逐引用语义与 16 轨台账对照，无须另取 BASE。仅调试特定部分时可加 --mode probes 或 --mode references，不能据此签发全套通过结论。BASE 台账按原 UTF-8 字节保存在 audit/par/base_evidence.json.gz，专作审查证据。audit/par/diff.json.gz 按轨迹、组和路径列出 status、raw、effective、consumer、reason、source、unit 变化，新增的解释字段见 after。仅因运行标识不同的字段单独列在头部。各轨迹的依赖摘要是版本身份变化。

源文件重建须在保有专业模型和原始 BASE 的独立工作副本中进行。保留 audit/par/plan.json、lock.json、extra_plan.json 和 extra_lock.json 作为试验前合同。tests/par_plan.py 只用于从完整原件首次生成主计划，原位置禁止覆盖。audit/par/field_fix.json 留存首次站点试验暴露的问题和重跑前证据。先依总流程生成新版所有业务、站点、API、主机和 16 轨实算回执。主机命令为 python -B -X utf8 tests/host_run.py all，需全新输出目录。tests/runner.py 中的 call 生成执行时间、脚本摘要、相对路径和进程退出记录。使用原工程解释器，在相应节点调用以下代码。

~~~python
import sys
sys.path.insert(0, 'tests')
from runner import call, N
call('par_live', N / 'tests/par_live.py')
# 等所有核心、业务、站点、主机回执就绪后生成索引
call('inventory_index', N / 'tests/inventory_index.py', offline=True)
# 等 16 轨新版正式结果齐备
call('par_tracks', N / 'tests/par_check.py', '--record', '--mode', 'tracks', offline=True)
call('par_build', N / 'tests/par_check.py', '--record', offline=True)
call('par_verify', N / 'tests/par_check.py', offline=True)
# 所有新增脚本完成后锁定代码清点
call('inventory_sources', N / 'tests/inventory_sources.py', offline=True)
call('inventory_build', N / 'tests/inventory_guard.py', '--record', offline=True)
call('inventory_verify', N / 'tests/inventory_guard.py', offline=True)
~~~

只读核验失败时应先定位原始输入、模型或回执原因。受影响的测例重跑后，相关索引、台账差异、程序清点及总验收应同步重建。不可直接刷新摘要以掩盖不一致。
