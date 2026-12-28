# 单区传统风冷功率预测与柔性调节 · Step 1 v1.0.2

**二次专项修正，待独立科研复审。** [本次复审索引](review/v102/README.md) · [专项报告](review/v102/report.md) · [验收汇总](review/v102/acceptance.json) · [调用说明](API.md)

本轮修正真实指令切分引起的提前响应、虚假柔性容量和首个失效记录错配。保留原始制冷模型、冻结 IT 及历次批次。模型仍为单区显热、传统风冷、合成规划情景，`formal=false`。IT 与制冷的交流输入小计不含供配电和其他设施负荷，现场精度和可靠容量待验证。

## 当前版本如何核查

从本目录使用 Python 3.12 独立进程。验证和计算只需标准库。保留原始字节与换行，Git LFS 管理的旧复审包须为真实 ZIP。以下首条命令只读检查本轮交付。重复实验使用新目录名，勿覆盖已有批次。

```shell
python -B -X utf8 verify_v102.py --version 1.0.2 --batches 03 04
python -B -X utf8 -m unittest discover -s tests -v
python -B -X utf8 examples/call.py
```

- [第 3 批计算](results/run_03/)与[第 4 批计算](results/run_04/)分别关联[验收 03](review/v102_after_03/summary.json)、[验收 04](review/v102_after_04/summary.json)。[逐文件复现](review/v102_repeat_03_04.json)和[跨版本对照](review/v102/cross/summary.json)分开判断。
- [逐段核对](review/v102/edge_01/summary.json)按实际时间交集复算热、电与交付。[执行命令](review/v102/reproduce.md)包含完整双跑、外部检查器调用、上游路径与恢复步骤。
- 对单区模拟可直接调用 `cooling.paired`、`metrics` 和 `replay`。主策略和严格扫描各自使用实际施令轨迹，固定周期响应试验另列。

## 历史成果

- [v1.0.1 原复审索引](review/README.md) · [原报告](report.md) · [原报告 PDF](output/pdf/External_Cooling_step1_v1.0.1_专项修订研究报告.pdf) · [第 1 批](results/run_01/) · [第 2 批](results/run_02/) · [原验收](review/acceptance.json)
- [v1.0.0 原目录](../)与[冻结 IT](../../../IT/step1/)保持只读。上游版本仍为 v1.0.1。
- 原 `verify.py`、`review/SHA256SUMS.txt` 和旧报告均按原版语义保留。要验证旧清单或复跑旧程序，先按[恢复说明](review/v102/reproduce.md)在空白目录还原旧树。直接在修改后的源码树运行旧清单会报告不同版本间的预期差异。
