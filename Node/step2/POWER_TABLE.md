# 43 个设备方向的条件功率速查

下表单位为 W/物理卡或完整模块。每格选用一个相符部署的整数示例。字母 A 表示同条件直接值，B 表示条件近似，C 表示未验证类比，D 表示未知。没有功率值的格不能按零计算。

**仅用最后一列计算同组增量。** 四个状态的示例可能来自不同部署，最后一列由可配对的原始组总功率作差再按组内物理卡数折算。其他部署、低高情景、异常值及设备别名见[规划明细](planning_values.csv)、[同卡配对](analysis_pairs.csv)与[参数台账](analysis_parameters.csv)。

| ID | 设备或系列 | 裸空闲 S0 | 服务清醒待机 S1 | 任务后持模 M-post | 离线引擎静置 M-engine | 同组增量 W/卡 |
|---|---|---:|---:|---:|---:|---:|
| P01 | H100 SXM 80GB | 72 A | 126 A | 123 A | 136 B | +53.88 A |
| P02 | H100 PCIe 80GB | D | D | D | D | — |
| P03 | H100 NVL 94GB | D | D | D | D | — |
| P04 | H200 SXM | 76 B | 121 B | 127 A | 134 B | — |
| P05 | H200 NVL | D | D | D | D | — |
| P06 | B200 | 185 A | D | 246 A | D | — |
| P07 | B300 | D | D | D | D | — |
| P08 | A100 SXM4 80GB | 64 A | 74 A | 57 C | 88 B | +9.85 A |
| P09 | A100 SXM4 40GB | 54 B | 72 B | 57 A | 88 C | — |
| P10 | A100 PCIe 80GB | 54 A | D | D | D | — |
| P11 | A100 PCIe 40GB | 36 B | D | D | D | — |
| P12 | A800 系列 | 64 C | 74 C | D | 88 C | — |
| P13 | H800 系列 | 73 C | 129 C | 123 C | 136 C | — |
| P14 | H20 系列 | D | D | D | D | — |
| P15 | L40S | 36 A | D | D | D | — |
| P16 | L40 | 36 C | D | D | D | — |
| P17 | L4 | 18 B | D | 34 A | 38 B | — |
| P18 | A10 | 15 B | 56 B | 60 A | D | +41.00 B |
| P19 | A30 | D | D | D | D | — |
| P20 | A40 | 30 B | D | D | D | — |
| P21 | A2 | D | D | D | D | — |
| P22 | Tesla T4 | 10 B | D | 25 A | D | — |
| P23 | Tesla V100 | 25 B | 37 B | D | D | +12.00 B |
| P24 | RTX PRO 6000 Blackwell Server Edition | D | 90 A | D | D | — |
| P25 | Instinct MI210 | 36 B | D | D | D | — |
| P26 | Instinct MI250X | 90 B | D | D | D | — |
| P27 | Instinct MI300X | 125 B | D | D | D | — |
| P28 | Instinct MI325X | 120 B | D | D | D | — |
| P29 | Instinct MI350X | D | D | D | D | — |
| P30 | Instinct MI355X | D | D | D | D | — |
| P31 | Data Center GPU Max 1100 | 50 B | D | D | D | — |
| P32 | Data Center GPU Max 1550 | D | D | D | D | — |
| P33 | 昇腾 910B 系列 | D | D | D | D | — |
| P34 | 昇腾 910C 系列 | D | D | D | D | — |
| P35 | 昇腾 310P 系列 | D | D | D | D | — |
| P36 | 思元 MLU370 | D | D | D | D | — |
| P37 | 思元 MLU590 | D | D | D | D | — |
| P38 | 海光 DCU Z100 | 24 B | D | D | D | — |
| P39 | 海光 DCU K100 | D | D | D | D | — |
| P40 | 天数智芯 天垓 BI-V100 | D | D | D | D | — |
| P41 | 天数智芯 智铠 MR-V100 | D | D | D | D | — |
| P42 | 摩尔线程 MTT S4000 | D | D | D | D | — |
| P43 | 壁仞 BR100 | D | D | D | D | — |

四态均按 43 个设备方向等权计算。另有 [15 个扩展方向](coverage_extensions.csv)及[整机案例](analysis_server_bases.csv)，不计入上述设备分母。表内功率只对应各自的卡侧或模块端口。部署、策略或端口不匹配时，先回到完整参数台账核实。
