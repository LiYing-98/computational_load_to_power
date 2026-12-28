# External_Auxiliary_step1 本地执行入口

**只研究正常运行期间的辅助设备末端等效功率。** 先用固定值和面积估算打通 `other_aux_kW`，再补量级依据并验证。优先保证已知固定功率可直接使用。没有可靠的面积系数时，明确收窄推荐范围，继续完成独立计算。

## 1. 准备

1. 在本地算电协同项目中确认仓库根目录，阅读适用的项目说明并检查当前工作区已有内容。解压至独立目录。不要将包直接覆盖到已有成果上。新增研究只写入 `External/Auxiliary/step1/`。已有同名成果先核对并保留，后续计算用新编号。
2. 阅读[研究任务书](Codex_External_Auxiliary_step1_研究任务书.md)及[接口约定](docs/API.md)、[取证方法](docs/EVIDENCE.md)、[研究与验收细则](docs/ACCEPTANCE.md)。[Word 版](Codex_External_Auxiliary_step1_研究任务书.docx)供存档。阶段范围以本任务书为准。此前详细设备模型只用于边界梳理。
3. `<KIT>` 为包含本文件的独立解压目录，`<STEP>` 为本地成果目录，`<ROOT>` 为本地仓库根目录。把命令中的占位符替换为实际绝对路径。使用 Python 3.10+，建议 3.12。文件名和内容均为 UTF-8。原包是输入和验收工具，程序及报告由本地 Codex 完成。

## 2. 先检查原包，再完成研究

```text
python -B -X utf8 "<KIT>/check_study.py" --out "<STEP>/review/kit_01.json"
```

自检成功后，编写独立的 `auxiliary.py` 及示例，验证固定输入、面积估算、显式零和未知。并行整理设备边界和可追溯的工程资料，填报证据及参数。用真实 PSD 源码做只读接口检查，其余阶段只查阅资料。无需启动训练、推理、制冷仿真或全链路研究。

## 3. 执行命令

以下文件需先按任务书实现。从 `<STEP>` 目录执行，保留各命令退出码及日志。已有任何输出时更换新编号。不要在原执行包内生成结果。

```text
python -B -X utf8 example.py
python -B -X utf8 -m unittest discover -s tests -v
python -B -X utf8 "<KIT>/accept_api.py" --step "." --out "review/api_01.json"
python -B -X utf8 "<KIT>/check_psd.py" --step "." --psd "<ROOT>/External/PSD/step1/psd.py" --out "review/psd_01.json"
python -B -X utf8 study.py --data "<KIT>/data" --out "results/run_01"
python -B -X utf8 study.py --data "<KIT>/data" --out "results/run_02"
python -B -X utf8 "<KIT>/check_study.py" --run "results/run_01" --repeat "results/run_02" --out "review/study_01.json"
```

真实 PSD 缺失或不一致时，先核对本地版本或只读项目副本。仍不可用则记录未核验，独立进行其余工作，不写入旧目录。验收脚本按指定路径读取模型源码，不能改原件以适配结果。若发现原件问题，保留原始失败证据并另列说明。

## 4. 回传

交付详见[验收细则](docs/ACCEPTANCE.md)。在报告首页写清辅助用电估算依据、建议模式、入口影响和待补证据。分开报告技术验收与科研判断。原始 ZIP 可原样保留在成果的 `review/`，避免编辑原始文件触发换行或摘要变化。交付前核查工作区差异，确认上游文件未变更。不推送，不自行宣布冻结。
