# N03 与 N09 的硬件修订

[逐项见证表](../audit/hardware_revision.csv)列出修订前、修订后、页码、原件来源与指纹。25 行中包含原值复核项及明确保留为空的项。旧值按 [3f402d2 原始观察表](https://github.com/LiYing-98/computational_load_to_power/blob/3f402d2234c57507cd2950ad13029f95e24f3d85/Node/step3/evidence/observations.csv)逐列比对，原始功率、状态和差额类型保持不变。

## N03　出厂电源、负载复测与空闲记录

Koszczał 等人的[论文 §6.1，PDF 第 9 页](https://doiserbia.nb.rs/img/doi/1820-0214/2025/1820-02142500023K.pdf#page=9)及[期刊原件](https://www.comsis.org/pdf.php?id=17544#page=9)明确区分 vinnana 与 sanna。对应 N03 的 vinnana 实装两颗 Intel Xeon Silver 4210，配 384 GB DDR4 2400 MHz 和四张 Quadro RTX 5000 16 GB。原记录 CPU 仅记 Xeon，内存未填。内存条数仍未知。

| 配置 | 电源数量 | 采用范围 |
|---|---:|---|
| 出厂冗余 | 4 | 记录于 factory_psu。原文提供型号 Delta Electronics DPS-2200AB-2，无须从料号反推额定功率 |
| 拆除两只后复测 | 2 | 记录于 rerun_psu。作者在 CPU、GPU 和混合负荷试验中比较两种配置，整机读数平均约差 40 W |
| 表 3 空闲记录 | 未明确 | 实测 psu 与 psu_W 继续留空。不得把 40 W 加到或减自表 3 数值 |

[PDF 第 11–12 页表 1–3 及表后正文](https://www.comsis.org/pdf.php?id=17544#page=11)中，表 1 与表 2 是工作负荷数据。表 3 给出空闲整机 314.693 W、四卡合计 50.255 W、CPU 合计 46.967 W。整机减四卡得 264.438 W，再扣 CPU 得 217.471 W。仅保留 T3 汇总差，未取得共同有效时间权重证明。

## N09　物理安装数量与持模状态

[arXiv:2609.29707v2 第 2 页 §II-D](https://arxiv.org/pdf/2609.29707v2#page=2)列明实装两张 RTX PRO 6000 Blackwell Server Edition，每张 96 GB GDDR7，功率上限 600 W。NVML 读数、分配卡数与物理卡数口径分开。单卡部署另一模型时，第二张卡仍留在服务器内。原表 cards 保持 2，installed_confirmed 从 unknown 调整为 yes。

原记录双路 Xeon 8558 精化为 Intel Xeon Platinum 8558，补录 512 GB DDR5、NVIDIA 驱动 610.57。论文明确 CPU 深度空闲已禁用，保持原策略记录。第 2 页 §II-A 另给四个 80 PLUS Platinum 电源，未据此推定额定瓦数、冗余结构或全供电通道覆盖。

[第 3 页 §III-A](https://arxiv.org/pdf/2609.29707v2#page=3)在任务前后各取 300 秒持模空闲。Qwen3.8-27B 的 SWE 组合按 1,245 W × 61% 得约 759.45 W。61% 是取整比例，工作负荷下的 CPU 与 GPU 均值不可用于扣减空闲值。整机继续标作持模比例折算，保留 T5。实装确认不意味着裸空闲或服务就绪。

## 重核方法

在 Node/step3 下运行 `python -B -X utf8 src/hardware_revision.py`，对观察表在内存中执行修订并重建逐项见证表。该程序核查两项之外的行保持原样，保留原计量状态和功率用途。本地保留两份原始 PDF 时可附加 `--sources` 校验原件指纹和指定页数字。N03 的指纹对应期刊网站 PDF，N09 的指纹对应归档时下载的 v2 文件。原件不随公开表分发。
