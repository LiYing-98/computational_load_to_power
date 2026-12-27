# 复核指南

[主报告](../reports/main.md) · [研究预案](../audit/protocol.md) · [分支及选择理由](../audit/branches.md) · [故障记录](../audit/failures.csv) · [文件摘要](files.csv)

## 1　先按可取得的资料选择检查范围

**只持有成果目录。** 本地打开 `reports/main.html` 即可读全文和 15 张图。`reports/decision.html` 自带九个冻结档的必要分项，只作预算试算。下列命令均以 `Training/step6/exp_1` 为当前目录。第一条命令只依赖 Python 标准库，校验内容摘要、表间计数、部分独立算术与首轮原始回执。不要加 `-O`，检查用到断言。

```powershell
python -B src/verify_delivery.py
python -B prototype/run.py plans/requests/type_count.json
```

第二条沿用原 `minimal` 模式，和 S01、历史合成计划一样需要下文六个文件。若没有历史树，可改用不依赖冻结入口的最小配置查询。页面与原型均不写回参数。

```powershell
'{"platform":"Kestrel_EPYC9554x2_H100x4","hosts":10}' | python -B prototype/run.py -
python -B prototype/run.py plans/requests/one_sided.json
```

**有标准项目目录或独立基线。** `prototype/frozen.py` 比对 `audit/history.csv` 内选定的 SHA-256 再调用历史程序。六个文件为 Training/step6/revision/prototype 下的 scenario.py、src/base.py、src/meter.py、src/planner.py，以及 Training/step4/revision/registry/parameters.csv 和 Training/step5/revision/registry/applicability.csv。默认在原项目树内寻找，或把 `EX1_FIXED` 设为含 Training 的独立固定输入根。冻结文件有变化将拒绝。可执行 [SD 示例](../plans/requests/SD.json)和[全部计划](../results/plans.csv)。

**有同版执行包。** 本次实际使用 `训练业务/step6/exp_1/Training_step6_exp_1_研究执行包.zip`，用户给出的相邻较短位置未找到同名文件。压缩包 SHA-256 为 `a582860abe1cda70968b8fa2190b75a9bd30240468eb0bc93e034213a82f1aee`。以包内 START_HERE、正式科研任务书、METHOD、inputs、qa 及模板为准。[22 项文件摘要](input_manifest.json)逐件对照压缩包与解包内容，16 个首查对象、72 个历史输入及 15 题见[初检](kit.json)。解包文件单独保留在研究仓库外的项目运行目录；正式成果均在本目录。

```powershell
$env:EX1_KIT = (Resolve-Path "../../../../.runtime/Training_step6_exp_1_a582860a/Training_step6_exp_1").Path
$env:EX1_FIXED = (Resolve-Path "$env:EX1_KIT/../fixed").Path
$stage = (Get-Location).Path
Push-Location -LiteralPath $env:EX1_KIT
try {
    python -B tools/check.py
    python -B qa/check.py --self-test
    python -B tools/baseline.py $env:EX1_FIXED --replay
    python -B qa/check.py --answers "$stage/tests/answers.json"
    python -B tools/check.py --handoff $stage
} finally { Pop-Location }
```

如使用其他独立位置，以上两个环境变量改为对应的绝对路径即可。正式首次验收由 `src/exam.py` 在包根调用 `qa/check.py --run` 和 `--save`。原 `tests/answers.json`、`tests/qa_raw.jsonl` 和 `tests/first_receipt.json` 不作下一轮写入目标。重复实际考试必须换空目录。以下示例中的目录名每次更换。

```powershell
$env:EX1_OUT = Join-Path $stage ".runtime/another_exam"
try { python -B src/exam.py } finally { Remove-Item Env:EX1_OUT -ErrorAction SilentlyContinue }
```

正式验收工具只检查组织结构、指定字段、分级和部分算术，不能决定原始证据是否独立。完整收发内容在[实际调用](../tests/qa_raw.jsonl)，分项结果在[题号对照](../tests/official.csv)，追加测试见[逐次改值](../tests/changed.csv)和[输入与返回](../tests/changed.json)。

## 2　完整复跑所需的历史材料

环境为 Windows 11 x64、Python 3.12.14、Git 2.53.0.windows.3。计算包见 [requirements.txt](requirements.txt)，重绘使用 Microsoft YaHei，离线试算页计算复核用 Node.js v24.16.0。本机已有 Python 环境位置相对本目录为 `../../../step4/.venv/Scripts/python.exe`。原型本身不用 Node。绘图字体和软件版本影响 PNG 字节，不能把字体差异当数值差异。公开交付不包含受限原始数据、授权缓存、浏览器配置、个人凭据或 Git 对象库。

1. 令 R 为研究仓库，B 为当前目录，K 为解包根，F 为仓库之外的固定输入根。指定提交为 `3594842b6bf56b4bacf3132141eb6897805cb55c`。原仓库当前 HEAD 不必等于它。核对[72 个历史文件](../audit/history.csv)发现 70 个原位一致，两个 Node/step3/reports 下的 host_analysis.md 与 revision.md 字节不同。从 `Training/step6/revision/.runtime/fixed` 读取正确副本，再用 `Training/step6/revision/.runtime/publish/readback` 的提交树逐件核对路径、Git blob 和 SHA-256。已固定 F 中的文件不得被自动覆盖。[原位对照](baseline_local.json)与[固定版本对照](baseline_fixed.json)均保留。另一台机器若缺历史对象库和冻结树，应在独立审查副本中按上述提交与清单恢复，不能向原成果目录补写。
2. [NLR 312](https://data.nlr.gov/submissions/312) 的组件压缩档使用 R 下 `CPU/step2/01_data/raw/dataset.zip`。原档、Step1 的 `.runtime/nlr/index.csv` 和 598 份 NPZ、Step5 的通道、掩码、主机窗、原档映射及修订版口径缺一不可。缓存由历史 `Training/step1/src/extract.py` 从该 ZIP 生成，在独立副本的 Step1 目录运行。注意该程序可能处理其他来源，避免在历史工作树内运行。核对每条原始通道、顺序、单位、数组与原始字段摘要。独立复算另直接读 ZIP，不复用 NPZ 数值和细段屏蔽结果。
3. [NLR 302](https://data.nlr.gov/submissions/302) 使用[数据卡](https://data.nlr.gov/system/files/302/1773549083-datacard_0.md)和[压缩档](https://data.nlr.gov/system/files/302/1773544299-esif.hpc.kestrel.job-anon.zip)。本轮以包含首尾的字节范围 705656206–731139557 获得 25,483,352 字节，校核分段重合处以及压缩目录。9 月成员长 31,589,358 字节、CRC32 为 b8e3ff83。若依法取得同版完整文件，可按下方代码只将这一范围另存 B/.runtime/302_by_range.bin，两个复算入口均支持该替代文件名。若已有本轮的 302_202509.part，优先核验它，另两段用于对照。禁止把临时跳转链接写入材料。[级联校验值](../audit/jobs.json)
4. Eagle 依赖 R 下 `Training/step6/.runtime/sources/eg_n.csv`、`eg_g.csv`、相关键表及修订版 `results/eagle/paired900.csv`。其上游为 [BUTTER-E](https://data.openei.org/submissions/5991) 等历史来源。先按 `Training/step6/audit/sources/files.csv` 内 BT1_energy 等项取得原版材料，在独立副本中用 Step6 的 `src/sources.py` 按 ZIP 成员解析，核对本次开始清单里的两份派生摘要。认证对照依赖 `Node/step3/evidence/host_raw/epa.json` 与历史控制表。发布快照可能缺少原始对象，不能用同名新版本替代。
5. 原厂与论文定位见[来源](../audit/sources.csv)。手工登记的设备清单、输入归属、边界、三方案资格与实验室原表点保留为固定输入。逐文件说明见[复跑清单](replay_files.csv)。脚本不能替代对原页与实装是否相容的人工审查。

以下是本地提取示例。环境变量 `EX1_302_ZIP` 应指向已取得且确认可使用的原始压缩档。代码不会重新下载或写旧目录。

```python
import hashlib, json, os
from pathlib import Path
receipt = json.loads(Path("audit/jobs.json").read_bytes())
lo, hi = receipt["range_bytes"]
with Path(os.environ["EX1_302_ZIP"]).open("rb") as src:
    src.seek(lo)
    data = src.read(hi - lo + 1)
assert len(data) == receipt["size"]
assert hashlib.sha256(data).hexdigest() == receipt["sha256_range"]
dest = Path(".runtime/302_by_range.bin")
dest.parent.mkdir(exist_ok=True)
with dest.open("xb") as dst:
    dst.write(data)
```

若缺少上述来源，仍可核验 15 个问答、摘要、门槛手算、论文工况算术、已发表表件的分母和本地试算。不得宣称从原始传感器完成独立再现。

## 3　独立输出目录重放

确认 `EX1_KIT`、`EX1_FIXED`、历史原件与上述授权运行缓存均在位。完整重放还需要指定提交的只读历史副本以及本次 918 个受保护输入，见[初始清单](../audit/begin.json)。默认地址基于当前目录层次推导。命令只使用已有材料，不联网，不触发现场测量、在线推理或训练。

```powershell
python -B src/replay.py new_review
```

选择一个未存在的目录名。程序新建 `.runtime/new_review`，有同名目录即停止。原 `tests/answers.json` 不动。全量重跑先登记工作区，再按以下次序执行。比较结果写入该次运行的 `compare.json` 与 `comparison/`，不改交付清单。首轮与复跑的时间戳、开始结束记录、程序摘要和比较器自身输出另审。四个手工登记输入原样拷入，不计为重新实测。

| 顺序 | 入口，均在 src 目录下 | 检查与分工 |
|---|---|---|
| 1 | common.py start | 输入保护、包自检、工作树与固定来源、12 计划复放 |
| 2–3 | decisions.py、plots.py | Decimal 容限、台数、偏差和计量路径 |
| 4–5 | hosts.py、jobs.py | 从 EPA 原始 JSON 重建控制键，从调度数据恢复父作业和时间对照 |
| 6–7 | observe.py、support.py | 先画案例，再按有效区间求交、切窗并积分 |
| 8–12 | supply.py、dynamics.py、contrast.py、evidence.py、registry.py | 分路效率和容量、Eagle 双钟、删格、计量资格、参数分级 |
| 13–16 | exam.py、plans.py、challenge.py、figures.py | 15 题正式入口、35 计划、94 变体、其余图件 |
| 17–18 | verify_raw.py、crosscheck.py | 独立原始档读取和时间积分，另用有理数、枚举、不同分组实现复核 |
| 19 | common.py finish | 同一次重放的完整工作区状态与 918 项输入逐一对照，含固定来源和预案。必须通过才运行结果比较 |

**独立计算的限度。** `verify_raw.py` 不导入主计算模块、不取缓存数组值或沿用历史掩码，直接读取压缩档原始日志并独立核对共同秒数、能量、组件均值与调度分区。`crosscheck.py` 不导入原型计算函数，重建分母、边界与请求预期。[九组交叉检查](../tests/independent.csv)列出实例数。这里的独立是计算路径独立，未声称另外一批新实测或外部专家已经签字。

## 4　复跑过程与受保护工作区

- `check_01` 的 19 步均完成。第一次逐字节比较发现，原输出目录与代码目录重合时记录适配器为 `$OUT`，另写目录时为 `$STAGE`。两者都指向同一个 `prototype/qa_adapter.py`。比较器只允许这一参数中的一次代号变化，并要求其他字节、收发、题目及驱动摘要一致。保留[初始告警](replay_initial_check.json)、[比较器自比对告警](replay_compare_check.json)、[第二次调用原件](official_15_second.json)及[复核](check_01/replay.json)。首次题目回执之后，`frozen.py` 只调整了受影响节点和全库存两个分母，适配器及算术内核不变。第二版摘要单列。
- `check_02` 修订三处来源章节标记后重放。前 18 步正常，原始工作区检查退出 1。调查时有 380 条 `External/IT/step1/` 下新建未跟踪路径，相对该轮起点为 190 条。仅在内存中减去创建时间晚于相应起点、状态为未跟踪、且恰在该子目录的记录。两个起点的 Git 状态原始字节 SHA-256 和计数均能分别还原，918 项内容全相同，未对外部文件做任何写操作。[原始退出](check_02/steps.json)与[另行诊断](check_02/diagnosis.json)保留；此轮不记为严格通过。Git 状态检查只证明清单状态，未纳入内容摘要的无关文件不作逐字节不变承诺。
- `check_03` 重新完整执行，在独立输出目录核对该次开始和结束状态，保留[严格对照](check_03/start_end.json)。随后全量字段扫描发现无候选小时的 22 次作业，两个极值列输出了缺值文本。改为规范空字段。[逐格差异](null_correction.json)记录全部 44 处，其余结果表保持一致。主程序的零样本分支同时防止将来空的刻钟集合出现同类问题。
- 最终正式核对以[复跑摘要](replay.json)、[逐文件复核](replay_files.csv)、[19 步日志](replay_steps.json)、[复跑考试记录](second_receipt.json)、[本轮开始结束](start_end.json)和[全程范围保护](../audit/end.json)为准。复跑前后严格使用同一工作区快照。对从本次研究最初到交付的较长区间，由 `src/guard.py finish` 在核对 918 项和 72 项固定来源后，精确验证所有原有工作区状态。对并行项目的新增路径只留数量和摘要，不发布内容。

## 5　页面与打印版

`src/page.py` 从冻结注册表读取各档，和 `results/known_groups.csv` 逐项对照。用 Node 运行生成页里的实际 JavaScript，并用 Python Decimal 核对 36 组有效与 11 组拒绝输入。`src/reader.py` 从主报告创建 HTML，嵌入 15 张原图。以下方式将派生物写进单独目录。

```powershell
$env:EX1_OUT = Join-Path $stage ".runtime/reader_audit"
try {
    python -B src/page.py
    python -B src/reader.py
} finally { Remove-Item Env:EX1_OUT -ErrorAction SilentlyContinue }
```

打印版使用 `src/print_report.py` 从交付的 `reports/main.html` 生成 `.runtime/print.html`。采用 Edge 无界面打印，A4、背景图形开启、取消浏览器默认页眉页脚，保留自带分区标题和页码。PDF 默认保留公开来源链接；本地资料名由配套 HTML 链接定位。用 Poppler pdftoppm 26.11.0 重绘核验，pypdf 6.21.4 逐页检查标题、页码、内容和链接。PDF 的生成日期、软件元数据及不同平台字体可能改变二进制摘要。网页、图表与文字使用同一批结果。

## 6　交付状态和清单

[任务执行包检查结果](handoff.json)与[交付自检](../tests/delivery.json)分开。`src/columns.py` 生成逐列单位、观察尺度和空白计数，`src/seal.py` 仅用于组装最终版本，日常复核运行 `src/verify_delivery.py`。清单包含交付目录内的报告、数据、请求、响应、原型、图件、审查登记、程序和回执，排除清单自身、.runtime、解释器缓存与临时文件。所有路径相对于本阶段目录。结果表的 CSV 空字段和 JSON null 均表示未识别、缺失或不适用，具体原因见对应行与同一标识下的检查项。数值 0 只在有相应计数、已知界限或可加小计定义时使用。

## 7　最小副本和审查包

可独立重放下面的核验，不必调整生产环境。`src/portable.py` 在新的运行目录只放入 6 个原型源文件、历史摘要、配置库和电源试算表。移除历史树及外部目录变量，在另一个当前目录启动全新解释器，先查最简请求、单侧上界和缺失依赖拒绝，再重放 15 题。随后只拷入六个通过核对的历史接口与注册表文件，重放 35 份计划，并核对过程没有改写副本或生成其他文件。见[隔离运行回执](../tests/portable.json)。

```powershell
python -B src/portable.py new_portable
python -B src/verify_delivery.py
python -B src/archive.py new_audit_package
```

最后一条仅在 `.runtime/new_audit_package` 下生成新的审查包，包含清单及其逐项登记的成果，不含历史输入树和工作缓存。逐文件解包后在隔离副本重新运行轻量核验，另存 archive_check.json。正式打印件的文本、图号及链接检查可用安装了 pypdf 6.21.4 与 Pillow 的解释器执行 `src/pdf_check.py`，核验时可将 `EX1_OUT` 设到新的本地运行目录。[打印检查](../tests/print.json)与[页面公式检查](../tests/page.json)分开保存。
