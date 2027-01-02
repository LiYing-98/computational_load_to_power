# 阶段 0 审查与复验入口

本目录只含审查工具、脱敏回执及报告。先看 [中文报告](报告_阶段0.md)，再按 [17 项验收](acceptance.csv)、[问题清单](issues.csv) 和 [结构化汇总](summary.json) 复核。`formal=false`。未开发应用程序、发布、推送、改写冻结模型或开始阶段 1。

## 只验审查包

在解压后的审查包根目录，使用启用断言的 Python 3.12。第一条只校验文件和交叉计数，不会运行模型。第二条在有 P0 输入包时还核对原计划 ID。

~~~powershell
python -I -S -B -X utf8 tools/check_delivery.py .
python -I -S -B -X utf8 tools/check_delivery.py . --kit ..\Phase0
~~~

SHA256SUMS.txt 覆盖除自身外的全部交付件。封存后若另存表格或生成缓存，请换新目录。CSV 建议由 UTF-8 程序以字符串读入，特别是 0.9999999999999999。不能用电子表格回写原表。审查包内不带 P0 原始样本、私有权重和解释器。持有本机原始结果时，另用 `python -I -S -B -X utf8 tools/check_local.py --run RUN --review REVIEW --port PORT` 核验索引中每件原始证据。可加 `--id C_HANDOVER` 选择单项。

## 需新预测时

实际工作位于 `computational_load_to_power/prediction_code/step0`。采用项目负责人指定目录，代替任务书示例 app/phase0。完整输入包在 step0/Phase0，研究工程只读，新增工具在 step0/tools。RUN 是 step0/run，LAB 是 RUN/lab。仅用于测试的 PORT 位于原工程和 LAB 之外。原始证据留在本地，[原始证据索引](evidence/raw_index.csv) 以 LAB、RUN、REVIEW、PORT 为相对根。年度表的 A_L…/complete.json 对应 RUN/matrix/annual/。专业点的 # 后为解码后索引。

完整复算需要获授权的工程、可信原始模型和 A～D 业务全表、历史对照、执行包及环境。先核对 [环境记录](environment/环境与重建.md)。命令从本工程的 step0 目录执行。若从别处启动，把 root 改为实际原工程根，kit 指向解压的 Phase0，脚本指向本目录 tools。采用新的短路径，预留不少于本次副本和结果用量的空间。脚本不清空原结果。

~~~powershell
$root = (Resolve-Path '..\..').Path
$kit = (Resolve-Path '.\Phase0').Path
$py = Join-Path $root 'step4\.venv\Scripts\python.exe'
$id = Get-Date -Format 'yyyyMMdd_HHmmss'
$out = Join-Path (Get-Location) "recheck_$id"
$port = Join-Path (Split-Path $root -Parent) "P0_port_$id"
& $py -I -B -X utf8 tools/phase0.py --root $root --kit $kit --out $out --port $port --phase all --workers 2
~~~

这条命令生成新的 run 和 review 证据。含长时全年回归，完成后按实际结果重新审查再出具报告。`--bundle` 可指定已验证且内容一致的 Workload Step1 原始包目录，`--workload-python` 可另指定有上游参考依赖的解释器并复核双进程。当前指定的源若缺少受信原件，禁止替换权重或放松锁。按阻塞日志查找完全同摘要原件，先在新副本验证。完整模式要求所有原件可用，子项可分别复测。

## 分段重做

将 all 改成下表参数。prepare 从空输出开始，已包含 receive。单独执行 receive 请另用一个输出目录。其余阶段沿用这次新输出。已成功的阶段无需重做。仅总控命令的 --root 指向研究项目。各预测子工具的 --root 或 --lab 必须传物理副本，不能传原工程。`-I` 用于总控与独立子脚本，直接执行需要同目录导入的辅助程序时按下方命令使用 `-B -X utf8`。

| 阶段 | 工作及证据 |
|---|---|
| receive | 仅校验和读取执行包 |
| prepare | 原始状态、物理副本、历史对照与环境 |
| archive | 核对清单、两轨 C、全量离线 49 项及 A～D。可独立于预测 |
| matrix | 12 件、专业 252 点、年度 36 对及反例 |
| chain | 交接包原脚本及独立 C 五入口、C/D 重新生成和联算、专业探针。依赖 prepare |
| fields | 在 matrix 和 chain 后核查字段、台账和 4 个额定值对照 |
| tracks | 运行原 review/replicate.py。占用较长，按资源设 --workers |
| track-audit | 依据已封存轨迹独立积分、热态、历史复审与跨日核对 |
| portable | 在全新的工程外 PORT 组装两类候选树。需上一步已有短窗和业务对照结果 |
| protect、collect | 分别核对工作树、原件及汇总测试表，G17 还需实际打包自检 |

## 单独复验交接包原脚本

[原脚本回执](evidence/chain/live_c.json) 保留了本次 live_C 运行编号、首小时电量和原始日志摘要。重跑时使用已通过身份及工件核验的副本，命令从 step0 启动，保持上述变量。封装检查会将子进程切换到交接目录 H，自动创建新的原始结果目录并更新本次复验输出区的摘要。不要将已交付的审查包或原始 RUN 用作复验输出区。

~~~powershell
& $py -B -X utf8 tools/live_c.py $kit "$out\run" "$out\review"
~~~

## 失败恢复

不复用已封存的预测目录。保留原失败，另选新的复测输出。`--failed-only` 对三张逐例表筛选非 PASS，用 `--ids` 可点名复测。`--existing-lab` 仅用于已有可信副本的点查。模块可按 --only 重做。只有部分权重存在时，点查可在可信副本中单独调用 tools/matrix_retry.py，使用 --lab LAB --kit KIT --out NEW --ids M_L1_B3_03,M_L1_B3_06 或 --all-points。摘要异常件须先隔离，不能加载。下例中 $out 指原复算输出，$retry 指另一个新目录。

~~~powershell
$lab = Join-Path $out 'run\lab'
$prev = Join-Path $out 'review'
$retry = Join-Path (Get-Location) "retry_$id"
& $py -I -B -X utf8 tools/phase0.py --root $root --kit $kit --out $retry --existing-lab $lab --failed-only $prev
& $py -I -B -X utf8 tools/phase0.py --root $root --kit $kit --out $retry --existing-lab $lab --ids M_L1_B3_03,M_L1_B3_06
& $py -I -B -X utf8 tools/chain_modules.py --root $lab --chain "$out\run\chain\r1" --out "$retry\module" --review "$retry\review" --only gpu transfer
~~~

上游场景只复测单项时，用 `tools/chain.py --root LAB --out NEW --mode C` 或 `--mode D`，本机副本请另加 `--review NEW_REVIEW`。每次均重新生成。历史复审因故中断时，先停止重复启动，确认上次进程确已结束，从 RUN/tracks 读取目标 job_ 目录名，使用 `tools/tracks_retry.py --lab LAB --kit KIT --jobs RUN/tracks --resume JOB --dry-run`。核对保留轨与需重做的轨，去掉 --dry-run 执行。强制重做单轨可加 `--repeat B/rated`。随后 track-audit。复测不能修改原程序的历史退出状态。

[部署说明](portable/部署说明.md) 另列只验证局部候选、跨设备自检和回传方式。审查包不提供可再分发的产品或联网下载器。
