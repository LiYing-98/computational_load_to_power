# S07 视觉边缘服务的计量边界

**归入 A，排除于 GPU 文本推理。** [Ayala-Romero 等，EdgeBOL，CoNEXT 2021，DOI 10.1145/3485983.3494849](https://www.asaavedra.net/files/papers/2021_ayala_conext_edgebol.pdf#page=8) 第 8–9 页给出边缘服务器 i7-8700K 和 RTX 2080 Ti，实验涉及 LTE 环境下的 COCO 目标识别。基站及用户端另有 i7-8559U，不能混作服务器 CPU。[候选规格](../01_sources/references/S07/hardware_notes.csv)经 Intel 网页核对，直接下载 TLS 失败。

[公开仓库](https://github.com/jaayala/energy_edge_AI_dataset/tree/db3a87c90ac5f9893693f120cf2a36004ed4ca8d) 标有 MIT，版权归 jaayala，2021 年。README 第 6、41–48 行定义 ai_edge_dataset.csv 每行平均 150 幅图像，rapl_av、gpu_av、powermeter_av 和 clocksp_av 对应 CPU RAPL、显卡驱动、服务器外接表和 CPU 频率。论文说明外接 GW-Instek GPM-8213。GitHub API 限流后改用公开仓库页面确认版本及原始文件。只读小表，未取逐图文件。

[字段复核](../01_sources/references/S07/field_checks.csv) 显示 1000 条配置汇总、40 列。四项均为有限正值，按行等权的 RAPL、GPU 和外表读数为 11.64、110.11 和 174.63 W。频率字段单位未明确，保留原值。date_exp 为 2011161306 至 2011181823 的时间编码。未在小表核实逐颗覆盖、时钟对齐和共享状态，不相加、不推算残差、不把图像计为独立硬件。
