> **[网页版科研审查导读](GITHUB_REVIEW_GUIDE.md)**　·　[主报告](reports/main.md)　·　[公开文件清单](PUBLIC_MANIFEST.csv)
> 本页以下为本地交付说明。公开副本用 `python -B review.py` 核验，完整复跑另需本地历史环境与外置执行包。

# Training_step5_revision　训练业务 CPU 规划接口

[科研报告](reports/main.md)　·　[任务验收](audit/acceptance.csv)　·　[未决证据](audit/unresolved.csv)　·　[参数适用表](registry/applicability.csv)　·　[文件清单](reproducibility/files.csv)

状态为 **completed_with_blockers**，等待科研负责人审查。R0 至 R6 已完成本轮可执行工作。原 T06 所需的真实可读时间、开工、实物身份、跨平台及独立样本证据未齐。未冻结、发布或进入下一阶段。

## 先看结论和证据

1. [接口修订](reports/interface.md)解决同一作业隐含越界及重复记录顺序依赖。用 [27 项修订版调用](tests/interface/scope_target.json)、[逐项差异](tests/interface/differences.csv)、[逐案回归](tests/regression.csv)复查。实际程序为 [src/planner.py](src/planner.py)，参数从本目录 [registry/candidates.csv](registry/candidates.csv) 读取，保留原全精度。
2. [平台分组](reports/platform.md)只改变研究候选选择器。合成平台可以检验规则，真实的 [368 折对照](audit/platform/folds.csv)没有引入任何异平台历史。陌生平台调用仍未知。
3. [逐窗配对](results/windows.csv)、[分组指标](results/metrics.csv)、[图件目录](figures/index.csv)和[独立复核](reports/recheck.md)支持在可靠开工条件下对 LoRA 单独试算。默认有业务仍用 C1。C0 只用于业务未说明、且训练构成可比。程序估计每台在运物理机的双顶层 CPU 代理，不外推至节点输入和设施负荷。

## 最小调用

以下命令从 `Training/step5/revision` 执行。单独调用不需要原始数据或执行包。使用 Python 3.12，开启断言。实测环境 Windows、Python 3.12.14，图件使用 Matplotlib 3.11.1、NumPy 和微软雅黑，详见[环境及模块摘要](reproducibility/commands.json)。

```powershell
$py = '../../../step4/.venv/Scripts/python.exe'
$env:STEP5_OUT = $null
$env:REV_OUT = $null
$env:PYTHONUTF8 = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'
& $py -B src/planner.py examples/lora.json
& $py -B src/planner.py examples/scenarios.json
```

[最小双机示例](examples/lora.json)指定两台四卡服务器，LoRA 于 23 时 58 分开工，外部计划 900 秒，显式 `C3B300`。预期两台平均合计 0.506234 kW，0.126559 kWh。午夜后剩余首段 180 秒，沿用原 `start_at`。没有可信开工时，**省略**该字段，程序回退 C1，整段 0.130149 kWh。`auto` 即使有锚点仍用 C1。另见[七种调用结果](examples/summary.csv)及[完整返回](examples/responses.json)。

```python
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path("src").resolve()))
import planner
q = json.loads(Path("examples/lora.json").read_text(encoding="utf-8"))
response = planner.call(q)
assert response == planner.plan_cpu(q["plan"])
print(response["status"], response["power_kW"], response["total_kWh"])
```

单项 CLI 拒绝退出码 1，合法数组为 0，单条 `call` 返回状态或错误，直接调用 `plan_cpu` 可抛出异常。可用 `-` 从标准输入读取。`LoRA_only` 只标识研究策略。分别给无物理重叠的 LoRA 和扩散作业指定 C3B300 和 C1，禁止拆开同机混部后叠加功率。业务未知、功率未知、已知零值及缺少时域的语义见[接口字段规则](reports/interface.md)。

## 完整复现与交接检查

本地已有的基准仓库、执行包分别在以下两个位置。[版本核对](audit/versions.md)记录源提交与本地差异。固定提交为 `4ff520dc2678f5a2dce241a8a04adb097919bd44`。原程序在 `$env:REV_BASE/src/planner.py`，修订版在 `./src/planner.py`。不在原目录直接执行会写文件的旧测试。

```powershell
$env:REV_BASE = (Resolve-Path '../.runtime/publish5/readback/Training/step5').Path
$env:REV_LOCAL = (Resolve-Path '..').Path
$env:STEP5_KIT = (Resolve-Path '../../../../.runtime/Training_step5_revision_input/Training_step5_revision').Path
& $py -B src/reproduce.py
& $py -B reproducibility/controls.py --verify
& $py -B "$env:STEP5_KIT/tools/check.py" --handoff .
& $py -B reproducibility/deliver.py --verify
```

先执行上节环境设置。完整复跑依赖现场历史清单、审查提交的只读副本和外置执行包。不存在这些输入时应单独准备对应版本，不可拿其他提交补数。复跑程序创建 `.runtime/rep_*` 空目录，从预检、原程序调用、分支锁定到独立复核及回归全部重算，并将比较记录留在该新目录的 reproducibility 下。日志中旧版现场预检退出 1 代表已有版本差异，核对固定副本须退出 0。新输出不覆盖主结果。补充控制使用 `--verify` 在新位置重算并对账。最后两条命令只读核验正式交付。

[命令与退出码](reproducibility/commands.json)列出 11 步复跑实绩，[分表对账](reproducibility/replay.csv)覆盖 97 个动态文件，29 张 CSV 共 27,038 行，离散字段和空项要求完全一致，数值允许绝对差 10⁻⁹，实得最大差 0。95 份字节相同，另两份只排除采集时间 utc。测试命令将本轮两处动态输出路径统一标成 $REV_OUT。源文件、参数库、人工撰写的报告及验收说明以清单核验。执行包、字体缓存、复跑的冗余副本均不属于正式交付文件。

[真实输入控制](reproducibility/control_groups.csv)在 46 次真实作业的副本上逐折打乱顺序、改动目标终点与遥测、加入同组派生行、置空历史，另测先结束边界前后 1 微秒及可读时点。对原请求附加实绩列后再替换，276 条[预选结果摘要](reproducibility/control_selection.json)不变。这些仅用于查验信息隔离，未修改业务、节点数等合法事前条件。

数据来自 Vercellino 等的 NLR 数据集，沿用原 Step5 派生证据。[数据归属及完整许可](audit/NLR_NOTICE.md)随本轮交付。目录中不含原始遥测或授权缓存。
