# JointPower · Step1 专项修订 1.3.2

**冻结候选复审材料**　｜　JP-1.3.2　｜　`frozen=false`　｜　训练与推理混合业务短期联算

本版用实际卡位确定平均功率及逐槽上限，按集群分项向设施供数。整机 AC 仅在要求时导出。修正 FP32 与位数冲突及已启动训练作业后续换卡的断点保护。

## 阅读顺序

1. [研究报告](report.md) 与 [R01～R10 验收矩阵](acceptance_matrix.csv)。[任务书](taskbook.md) 与 [执行包完整解压件](task/) 均按原字节保留。依据用户指定的唯一目录，包放在本目录内独立的 task 子目录。task131、task13、task12 为继承核对材料，旧指令、旧权重与旧判据仅供历史追溯。
2. [实际接口](contracts/api.md)、[计量](contracts/meter132.md)、[精度](contracts/precision132.md)、[恢复](contracts/state132.md)、[缓存](contracts/cache132.md)。[上游交接](handoff_to_step2.md) 只列条件。
3. [固定程序对照](evidence/external/external.json)、[98 例比较](evidence/external/compare_98.json)、[扩展路径及双模式逐例核验](evidence/extended.json)、[独立复算](evidence/joint/check.json)、[故障与回归](evidence/special_check.json)。此前的 [S](evidence/regression_S.csv)、[R](evidence/regression_R.csv)、[A](evidence/regression_A.csv) 分表与本次 R 编号各自独立。
4. [首轮 62 项迁移](evidence/probe_matrix.csv)、[其余 500 项](evidence/migration.csv)、[专业调用与依赖](evidence/origins.json)、[实际复跑](evidence/repeat.json)。审查者可按相同编号回到 evidence 中的原始输入与实测返回。

## 离线复核

在解压根使用 Python 3.12 标准库，无需安装预测环境或访问仓库。先从包外 package_receipt.json 核对压缩包 SHA-256，再运行下列命令。脚本依赖断言，禁止使用 -O。

~~~powershell
python -I -S -B -X utf8 check_files.py
python -I -S -B -X utf8 independent.py
~~~

第一个程序检查包内逐件摘要，第二个从封存材料重建卡位功率、主机分项、集群和设施能量、断点、时间窗、专业身份、原始与补充断言以及内容破坏试验。previous 下的 .json.gz 为只读旧档案对照数据，nohost 下为新程序默认模式重算，两者与正式 results 分开。离线复核不加载专业模型二进制。包外另有最终 ZIP、回执和含二者的清单，不对最终 ZIP 递归打包。

## 原工程与实际调用

从仓库根执行。使用可信本地完整工程中的 Step8 revision_2、step8_exp_1_2 revision_2、Training/step7/revision 及关联表、External 和历版 JointPower 资料。Python 3.12.14、scikit-learn 1.7.2，完整版本见 [before.json](evidence/before.json)。只具备公开源文件或复审包时，无法重新预测缺失的二进制工件。按原目录和摘要准备依赖，不要下载未知权重。

~~~powershell
$py = '.\step4\.venv\Scripts\python.exe'
$n = 'JointPower/step1/revision_1_3_2'
$pkg = 'JointPower.step1.revision_1_3_2'
$out = "$n/local/cli_$([guid]::NewGuid().ToString('N'))"
& $py -B -X utf8 -m "$pkg.cli" validate "$n/cases/cross.json" --out "$out/validate.json"
& $py -B -X utf8 -m "$pkg.cli" resolve "$n/cases/cross.json" --out "$out/select.json"
& $py -B -X utf8 -m "$pkg.cli" snapshot "$n/cases/cross.json" --initial --out "$out/snapshot.json"
& $py -B -X utf8 -m "$pkg.cli" simulate "$n/cases/matched_mixed.json" --out "$out/period.json"
& $py -B -X utf8 -m "$pkg.cli" resume "$n/evidence/physical/tight/tail.json" --checkpoint "$n/evidence/physical/tight/checkpoint.json" --out "$out/tail.json"
~~~

Python 公开入口在 `JointPower.step1.revision_1_3_2.src.backend`。依次对应 validate_config、resolve_models、predict_snapshot、simulate_period、resume_simulation。另可用 src.gpu.resolve 查询单个部署。只允许向本目录内新路径写 CLI 输出。配置示例见 [from_slots](configs/from_slots.json) 与 [异限值](evidence/physical/tight/full.json)。原 98 份 cases 保留字节，正式导出由 tests/joint_run.py 在内存中显式开启 emit_host_power，用户直接运行则默认关闭。

## 完整实调与独立脚本

~~~powershell
& $py -B -X utf8 "$n/verify.py"
if ($LASTEXITCODE) { throw '完整复跑失败' }
~~~

verify.py 在 local 下生成新目录，核对交付清单、依赖、命令、退出码和再生成的业务文件。若仅需从空目录生成一轮研究证据及显式重做外部子集，可分步运行下列命令。各命令用独立新路径，遇异常停止。

~~~powershell
$t = "$n/local/check_$([guid]::NewGuid().ToString('N'))"
& $py -I -S -B -X utf8 "$n/task/run_checks.py" --phase verify
& $py -B -X utf8 "$n/task/run_checks.py" --phase baseline --repo . --out "$t/before"
& $py -B -X utf8 "$n/run_study.py" --out "$t/actual"
& $py -B -X utf8 "$n/task/run_checks.py" --phase target --repo . --actual "$t/actual/results" --out "$t/after"
~~~

原执行包在 task 中保持原样。基线为 1.3.1 的公开提交 `89e8aad951f9c96263d4db1e984e0ca37f41ddb0`，本机工作树 HEAD 为 `fff442288570957431b7394fbb74d5a543d927fd`。核查依据为此前发布回读、指定的 44 个文件和旧包 SHA-256，见 [映射表](evidence/public_mapping.json)。既有工作树未切换分支。正式执行版本、依赖和历史资料保护分别见 program.json、origins.json、preservation.json。local 仅作独立工作区，包含开发、试跑及解压临时材料，不属于交付基准。
