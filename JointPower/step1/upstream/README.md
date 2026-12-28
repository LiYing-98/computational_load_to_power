# 联合模型的本地复算依赖

在 JointPower/step1 中运行计算或测试时，可将此目录作为 --root 和 JOINTPOWER_ROOT。复算只需要 Python 3.12 标准库、联合程序以及任务包中的输入。例子见上一级 README。

## 来源及核对

各子目录保持研究仓库原有层级，文件均与 [清单](files.csv) 中的 SHA-256 对应。复核时同时检查本地初始登记和研究仓库 [3b94d5d0 快照](https://github.com/LiYing-98/computational_load_to_power/tree/3b94d5d093c862cdc8e8295f147050f0ae02b9fc) 的 Git 文件对象标识。本目录没有历史结果表驱动的服务器功率、训练权重或 Python 运行环境。原软件及数据适用各自的使用条件。

- cluster/step1 的五个模块用于构建逐服务输入并调用 Grid、solve。L1 发布点来自任务包 profile_grid.csv。此处未附 CatBoost、ExtraTrees 工件及其完整依赖，另行实调的条件见 [推理核查记录](../audit/inference.md)。
- Training/step7/revision 含原型、八个参数文件和运行登记。感谢 DOE / NLR / ALLIANCE 提供数据。[完整署名和声明](Training/step7/revision/audit/NOTICE.md)、[资料使用说明](Training/step7/revision/audit/rights.md) 与 [来源表](Training/step7/revision/audit/sources.csv) 随附。派生参数沿用原版，未包含原始遥测和调度文件。
- External/IT/step1 v1.0.1 含 [设备参数来源](External/IT/step1/data/sources.csv)。制冷使用 External/Cooling/step1/revision v1.0.2。随附的演示 IT、气象表由原版配置加载器读取，联合计算重新传入当前情景的完整 IT 和气象。其他辅助和供配电分别调用 External/Auxiliary/step1、External/PSD/step1 的 v1.0.0 模块。

该目录用于本次本地复核。请勿将情景参数视作其他工程默认值。
