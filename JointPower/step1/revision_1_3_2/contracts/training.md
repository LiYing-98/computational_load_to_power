# 训练功率回执、迁移参数与专项核算

本页沿用 1.2 专业接口。1.3.2 的登记、授权和计量变更详见 [边界说明](boundary.md)。

## 一　接口与边界

`src/train.py` 的 `predict(job, hosts)` 每次接收一个**正在执行的完整作业**及物理机字典，返回该作业的功率回执。输入中的 N 为作业总执行卡数，卡位从 0 编号。状态区间、时钟、占卡冲突、裸卡和主机差额在联合入口处理。无作业时联合入口不调用训练功率模型。未执行的任务没有训练卡时。跨窗依旧传入相同的作业总卡数和实际已运行秒数，不能用本地分块的卡数选档。已开工作业提供的后续换卡行、给值策略及依据按 [断点承诺](state132.md) 核验。原训练卡级结果直接进入集群，禁止将训练结果再次均分。

| 字段 | 含义与缺省处理 |
|---|---|
| job_id, N, slots | 作业标识、正整数总卡数、完整的 [主机标识, 槽号] 列表。越界、重复、数量不符拒绝。 |
| template | SD 为 Stable Diffusion v2，LoRA 为 Llama-2 70B LoRA。B0 或 S01_B0 须显式填写情景依据。其他类型可用有依据的直接给值。 |
| business, basis | 业务原类别和情景依据。不同业务映射至已有模板时应保留原名与依据。已知 SD 与 LoRA 不可互换。 |
| configuration | 原生档位校验，可省略。给定时需和模板、总卡数一致。 |
| duration_s, age_s | 专业层按秒调用，默认 1、0 仅用于恒功率查询。联合层传入时段实长及作业从实际起点算出的年龄。 |
| gpu_policy, cpu_policy | 可独立取 keep、ratio、direct，缺省均为 keep。ratio 为按额定功率比迁移，direct 仅用用户给定的目标值。 |
| card_W, Cp_W | 对应 direct 的目标单卡 W、目标每台代理 W，需注明依据。与其他策略同时指定将拒绝。 |
| source_gpu_tdp_W, source_cpu_tdps_W | ratio 所需源单卡 W 和源双路 CPU 额定 W 数组。全部 CPU 额定功率求和后作分母。无有效额定值则保留缺项，非正数拒绝。 |
| hosts[主机标识] | 每机提供 cards、gpu_model、cpu_model、gpu_tdp_W、cpu_tdps_W。目标 CPU 数组每路一项。limit_W 支持单一限值或按安装槽号的列表，空项回到对应单卡额定值。两者均缺时保留限功前值，采用值留空。 |
| platform | 原生档显式指定 Kestrel_EPYC9554x2_H100x4，确认每机四张 H100 SXM 80 GB、双路 EPYC9554 的 Kestrel 口径。相同卡名不自动推断平台。 |

训练 direct 是**参数给值策略**，与主机的 direct 非 GPU 计量路径分别配置。输出 `hosts[id].cards` 逐卡保留 slot、precap_W、limit_W、limit_source、used_W 及 capped。`G_W` 为该机该作业采用卡功率之和，`Cp_W` 为每机 RAPL_top0+2_proxy 候选，`K_W` 为二者之和。若多作业同机，须由联合层统一处理主机项，不能累加各作业的 Cp 或 K。训练模块不输出整机交流输入。联合层 split 再计裸卡与 Rp，主机 direct 只加裸卡与非 GPU 总值 B。缺 Cp 时仍可保留已知 GPU 功率。

## 二　原生与扩展的选择

1. 本地 `Training/step7/revision/prototype/run.py` 通过独立 Python 进程实际调用 series。适用于原生业务、已识别平台、独占四卡、同限、SD 1/2/4/8/16 台或 LoRA 2/4/8/16 台。用相对起点 0 加实际年龄查询 F＋C1。固定基准日 2027-01-01 只在该无日历特征的功率查询中提供局部时钟，联合层按业务原始时间积分。原生返回 partial 及 N_UNKNOWN 属于未提供机内差额的正常状态。程序检查已覆盖秒数、各段分支、档位 ID 与参数版本，从原始事件读取单卡功率和每台代理，不接受未覆盖的事件。LoRA-02、LoRA-08 保留 NO_COMPLETED_RUN，其余保留 observed_fragments_only。
2. 扩展读取 Step4 修订参数的 S01、F、card_share、base_W、W/card，按作业总卡数选单卡功率。p(N) 在两个相邻档位间线性插值，超界仅借单卡值，参与卡数仍为 N。原全程均值已含历史首段。原生与扩展共用来源口径，不额外叠加启动修正。
3. B0 为 S01 同档按作业等权的混合训练模板。4、8、16、32、64 卡依次含 SD/LoRA 作业 5/0、6/5、5/5、5/6、4/5。四卡只有 SD。默认混合构成不能外推至任意业务。扩展 CPU 从 Step5 修订 candidates 读取 full_W，并核对 applicability 表。C1 区分 SD 和 LoRA，C0 仅随显式 B0 使用，构成为 25 次 SD 与 21 次 LoRA。跨机型或部分占卡沿用该代理属于本次扩展，未变更原专业接口的适用范围。
4. GPU 的 ratio 按目标单卡 TDP 除以源单卡 TDP，CPU 的 ratio 按目标各路 TDP 之和除以源各路 TDP 之和。先迁移后按每卡实际限值或额定值截顶。direct 不再迁移。迁移、部分占卡、端档借用与限功都没有新增目标平台观测。各算例保持外给时长不变，不据此推断吞吐、完工或训练质量。

## 三　专项实验与可复核结果

从仓库根启动。首个进程保存实调记录，随后独立进程启动外部对照和复算。输出目录每次另建，避免覆盖既有证据。

~~~powershell
$py = 'step4/.venv/Scripts/python.exe'
$n = 'JointPower/step1/revision_1_3_2'
$out = "$n/local/train_" + [guid]::NewGuid().ToString('N')
& $py -B -X utf8 -m JointPower.step1.revision_1_3_2.tests.train_run --out $out
if ($LASTEXITCODE) { throw '训练专业调用失败' }
& $py -I -S -B -X utf8 "$n/tests/train_check.py" --out $out
~~~

解压复审包后，在包根目录执行 `python -I -S -B -X utf8 tests/train_check.py --out . --read-only` 即可复核已有回执，不需要专业权重。

实调输出位于 `$out/evidence/train/`。sources.json 登记源文件摘要和模型登记值。calls.jsonl 逐条记录输入与回执，包含 Step7 请求及事件。training_actual.csv 与 native_actual.csv 为外部核对器输入。components.csv 和 statistics.csv 为人工定时段的分项和分类统计。arithmetic.json 是指定迁移算术例。rejections.json 保留负向请求和原因。check.json 给出计数与数值误差。

专项样本每项 900 秒。为隔离布局差异，人工指定裸卡 60 W/卡、Rp 150 W/在运台，各加一次。下表列出合成条件下的 kWh，保留 6 位用于展示。

| 场景 | 卡时 | 台时 | 运行 GPU | 裸卡 | Cp | Rp | 整机合计 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 原生 SD-04 | 4 | 1 | 2.152797 | 0 | 0.241562 | 0.150000 | 2.544359 |
| B0 五卡，两台四卡 | 1.25 | 0.5 | 0.765827 | 0.045 | 0.125057 | 0.075000 | 1.010884 |
| B0 五卡，一台八卡 | 1.25 | 0.25 | 0.765827 | 0.045 | 0.062529 | 0.037500 | 0.910856 |
| B0 二十四卡，六台四卡 | 6 | 1.5 | 3.256948 | 0 | 0.375172 | 0.225000 | 3.857121 |
| B0 二十四卡，三台八卡 | 6 | 0.75 | 3.256948 | 0 | 0.187586 | 0.112500 | 3.557034 |

同一 24 卡作业的单卡均值为 542.8247214305468 W。布局改变使台时减少 0.75，整机电量减少 0.300086 kWh，均来自 Cp 和 Rp 的台时变化。三台八卡的迁移情景中，源额定取单卡 700 W、双路各 360 W，目标取单卡 980 W、单路 300 W。两项沿用、仅迁移 CPU、仅迁移 GPU、两项迁移的整机电量依次为 3.557034、3.447609、4.859814、4.750389 kWh。该例用指定比例隔离迁移影响。固定持续 900 秒下，卡时随 N 变化，单卡平均功率随档位变化，台时随布局变化。相同条件同时保持功率不变时，时长翻倍使相应电量翻倍。

84 个正向或可诊断缺项算例中，原生 9 次、扩展 75 次，另有 21 个预期拒绝及 1 个纯算术例。卡档统计中的 exact、below、interpolation、above、direct 互斥。migrated 按目标 GPU 或 CPU 型号与源不同登记，ratio 按启用比例策略登记，capped_cards 表示至少一张卡发生截顶的作业。这三个标签允许重叠，作业电量统计包含带该标签作业的全部活动卡。未知 GPU 电量的作业只列缺项数，完整合计留空。试验组合的总和没有中心实际运行的含义。


`src.train.summarize` 按作业 ID、主机、槽号和时段统计实际执行卡时。每个组内作业跨段去重，同段同主机只计一次台时。不同组在同机运行时，各自的台时可能交叠，整批台时请读 total。断点的 train_facts 存放各卡事实，格式为 [作业 ID, 主机 ID, 槽号, 档位方法, 标签列表, 卡采用 W]，与时段秒数共同构成跨窗统计依据。card_statistics.json 额外检查无任务的 900 秒空窗，全部专项合计 107 例。与 statistics.csv 的整作业筛选不同，此处 capped 只含实际触发限功的 11 张卡，合计 2.75 卡时、1.7525 kWh。cap_unknown 为缺限值或迁移参数时无法判限的卡。未知卡时单列，known_mean_card_W 的分母只取有效卡时。

