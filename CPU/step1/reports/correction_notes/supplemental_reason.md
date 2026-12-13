# 补充描述和查看文件的校正记录

## 非稳定原因的分组

[逐运行账本](../../01_data/paired_run_master.parquet)中 supplemental_proxy 为真的 99 行有 99 个不同的 unstable_reason 原始字符串。同一原因的字符串还带有填充率、时长或并发数等数值。初版按完整字符串分组，非稳定样本在两个窗口各有 99 个明细组和一个总组，另有稳定样本全程汇总。每组十项统计，共 (2 × 100 + 1) × 10 = 2,010 行，无法直观比较原因类别。

[处理脚本](../../scripts/association.py)仅在生成补充汇总时取第一个冒号前的代码。运行账本保留完整字符串。由原记录计数得到 low_batch_utilization 93 次、short_steady_state 5 次、cascade_from_unstable_batch 1 次。调整后[补充表](../../02_cpu_contribution/supplemental_summary.csv)共 (2 × 4 + 1) × 10 = 90 行。不同窗口有相同运行，合计行已包括分项行。重新生成 B/C 全量描述和下游查看文件，并以 test_real_supplementary_partition 核验。主集资格、候选、拟合、评分均未使用这一分组。

## 查看文件的核验

- Excel 导出过程中，Windows 原生渲染程序曾在文件保存后退出，状态码为 3221226505。保留已写出的工作簿做容器和源值核对，只有文件完整且逐单元一致时才接受该特定退出情况。格式工具涉及的 Unix 权限位调用仅在 Windows 子进程中跳过。随后复查字体、公式、样式、筛选与冻结，最终文件指纹及核对单元数见 reproducibility 下四份 verification 回执。
- 初版 HTML 回执按内存文本的 UTF-8 字节计数，分别为 1,272,987 和 4,125,325。Windows 写入 CRLF 后实际为 1,281,226 和 4,133,477 字节。已改为按写入后文件大小登记，重新执行两本 Notebook，并在验收时读取 HTML、解码内嵌图像、核对执行状态。[最终回执](../../reproducibility/notebook_checks.json)保留本次落盘结果。

以上更正均未改写上游历史，也未根据历史留出误差更改研究方案。
