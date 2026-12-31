# 服务器档案、训练与卡位计算

## 业务条件和决策

四套参数在 [configs](../configs/) 下的 hosts_A.json、hosts_B.json、hosts_C.json、hosts_D.json。场景标记为 synthetic、planning、formal=false，指向相应 business_version。A、B 的 sockets=1 仅在原 binding.json 明示占位时允许按规划双路取值。C、D 原定四卡、双路、风冷保持。生效配置按当期实装卡数、池及主机逐行匹配，不把需求、排队或任务源节点数换算为本期占机。

|输入项|取值与单位|资料及适用性|
|---|---|---|
|训练与推理 GPU|B200，额定 1000 W/卡|冻结 Step1 revision_1_3_2 的 cases/engineering.json 及 configs/L4_B5.json。两类机箱分别装 8 卡和 4 卡。板卡功率按给定模型及配置计算，无目标机实测。|
|运行限值|750 W/卡|人为选取 TDP 的 75% 检验上行扰动和限功耦合。参数仅用于计算，不来自续7，也不表示设备已按此限功。缺实际值时按对应 TDP 回退并区分来源。|
|CPU|EPYC9554 双路，每路 360 W|从 cases/engineering.json 的 Kestrel 档引入，组合成规划机型。源、目标额定和均为 720 W，迁移比为 1。CPU 额定功率仅供迁移。|
|在运推理非 GPU|A、B 每机 C 320 W、R 280 W。C、D 每机 C 200 W、R 150 W|分别沿用 cases/engineering.json 的目录项 P_H1 与 configs/L4_B5.json 的 H1。原 CPU 型号未明，在指定双路目标上的迁用是工程假设。CPU 与机内其他差额按 split 计一次，不依卡数分摊。|
|在运训练非 GPU|每机 Cp 由 C0 给出，Rp 由同档推理 R 借用|同一目标机型、运行态。原供体扣除 C，训练扣除 RAPL_top0+2_proxy。任务、CPU 域、风扇与机内供电工况均可能不同，保留 unverified 和 difference。显式给 Rp 与借用互斥。|
|整机状态|idle 300、standby 170、off 0 W/台|沿用 cases/cross.json 的整机合成状态表，off 定义为完全断电。跨箱型沿用该档是近似，未用 GPU 空载乘卡数。|
|活动机余卡|bare 和 inactive 各 60 W/卡|bare 沿用同一档案。假设 inactive 在活动训练机上保持通电，同功率分开登记。常驻推理即使零需求仍调用原模型。|

A、B 的推理资料和 C、D 的推理资料彼此独立。上表的四卡与八卡档案均是既有工程例在目标配置上的迁用。任务类别、实装组合、功率策略和整机统一口径的实测资料仍待补齐。

## 调用

从仓库根使用 Python 3.12 项目环境。

~~~python
from JointPower.step2.src import business, hosts
b = business.load('Workload/step2/results/C_crossday')
p = hosts.read('C')
q = hosts.bind(p, b.hosts)
print(hosts.rates(p))
print(hosts.table(p, {j['N'] for j in b.jobs.values()}, b))
~~~

- `read(code_or_path)` 接受配置代码或同结构自定义 JSON 路径。`bind(p, inventory)` 接收库存原行列表或按主机 ID 建立的字典，返回 Step1 使用的 hosts、catalog、donors。单一有效手工分项档无需另列时变目录。原始确定值、槽数、供体条件和来源冲突均报错。全期同质限值必须为单值或显式 null。
- `job(p, N, template_id)` 返回训练用附加字段，N 是本作业完整执行卡数。对于未分类的 pending_training_N，指定 S01 的 B0 全程均值和 C0。业务已明确为 SD、LoRA 时用对应类别，须走原公开接口并复查平台。混合类别、direct、人为逐卡异限值或时变档案不得套用本期同质快速表。
- `rates(p)` 返回 W 及限值来源。`table(p, Ns, b)` 返回以整数 N 为键的档位回执。取每档首个原作业，原槽位全部传给冻结 train.predict，按与报告期交集给出代表年龄与持续秒数。仅当逐卡的限功前值、限值、来源、采用值、状态及逐台代理、迁移比完全相同才压缩。无 b 的入口只用于无业务参数测试。表中 age_s、duration_s 与 hosts_n 描述代表调用，不为其他作业指定年龄、时长或布局。
- 每档回执保留上下界、参考值、单卡迁移后限功前值、采用值、来源、CPU 代理、方法与策略、请求摘要、全量回执摘要及硬件配置摘要。N=64 为 exact，65、128、1024 为 above。原档 500.493911 W/卡，迁移至目标单卡为 714.991301 W，上扰后 786.490431 W 被截至 750 W。扰动仅作用于实际借上档且超过 64 卡的作业，精确 64 卡保持不变。CPU 与 Rp 均按在运物理台数计量。
- 该分组成立的依据是本批作业全用冻结 B0 的 F 档和 C0 的 full_W。冻结扩展 `train.predict` 只以业务、总卡数选档，再依据给定额定、策略和限值算每一实体。年龄与持续时间只影响原生接口或外层积分。档案表压缩未做平均，服务端依据原始作业与占用展开逐卡常值。原生 Step7 仅对符合 Kestrel 加独占四卡的已知类别实调。年度主轨不声称使用该原生档位或具备其同平台证据。
- 执行中发现资料缺失或不支持的异质性时，快速表拒绝生成完整主轨。冻结计量器保留可知分项和受影响卡位，未核定的服务器输入不进入设施。计量对照另含 direct 路径，直接合计 B 只计一次。

## 重跑与复查

项目环境实调，以已生成的 audit/cross/input.json 为 C 的原版生效输入。使用新的输出目录。无权重时可在本阶段目录直接运行最后一行。

~~~powershell
$py = 'step4/.venv/Scripts/python.exe'
$n = 'JointPower/step2'
$out = "$n/local/hosts_" + [guid]::NewGuid().ToString('N')
& $py -B -X utf8 -m JointPower.step2.tests.hosts_probe --out $out
& $py -I -S -B -X utf8 "$n/tests/hosts_check.py" --out $out --write
python -I -S -B -X utf8 tests/hosts_check.py
~~~

[验收记录](../audit/hosts/check.json) 给出最大绝对差和出现位置。[派生情景变更清单](../audit/hosts/variants.csv) 与同目录五个 gzip 压缩 JSON 一一关联。training 为冻结训练试验输入、实调回执、参数摘录、改年龄及布局的 17 对对照。physical 为跨机与缺项实调，两个 reject 文件收录输入及错误对象。derivatives 中包括原版首刻钟、八个派生版本和换卡恢复。离线程序从归档训练原表、业务与卡位、专业返回量和主机档案重算各分项，未调用受检汇总函数。首次开发预检中把重复槽位诊断误写为 duplicate，按冻结原报错改为 instance/i2 slot collision。整机明细开启后多三个诊断汇总字段，复核时先检查明细有效秒与服务器电量，再严格比对共同字段。

## 实调观察

- 同为四卡、总限值 2800 W、原卡组预测 2843.426686 W，限值分别为 900、900、500、500 时采用 2421.713343 W，均为 700 时采用 2800 W。核对的是相同实例 i2。跨卡移交削减量会误报 378.286657 W。
- C 首个刻钟原版入口 3.751316 kWh。仅把训练 Rp 改为工程档 250 W，训练两台多用 0.050000 kWh，入口升至 3.806711 kWh。替代档取 cases/engineering.json 的四卡 H100 推理差额，明确跨卡型，不能证明其优于借用同型值。仅把训练限功改为 TDP 回退，训练 GPU 从 0.937500 升至 1.094038 kWh，入口升至 3.924746 kWh。各自从同一初态独立重算。
- 首刻钟推理全设为 0% 并保持部署，原模型仍有输出，限功后推理电量为 1.500000 kWh。撤除推理、两机转 standby 后入口 1.989746 kWh。无训练日保持推理的入口 251.956490 kWh，空任务日保留 idle、standby、off 和公共设施的入口 77.317309 kWh。均为本轮情景，不能作节能估算。
- C1 的 H02 活动槽 0 在 00:05:17 与 inactive 槽 1 互换。00:03:19 断点恢复，199、118、583 秒三段年龄与占用贯通。比较分段时仅剔除可因重启变化的 cache_hit 标志。热态、累计窗、训练统计与最终断点完全相同。改写承诺行的 basis 被拒绝。
