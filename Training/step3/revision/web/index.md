# 公开大表分片

[阅读指南](../GITHUB_REVIEW_GUIDE.md) · [分片清单](parts.csv) · [全部文件](../PUBLIC_MANIFEST.csv)

每张完整表都在原路径。行号从首条数据记 1，含两端。分片均带相同表头。按序拼接时只保留一个表头，勿与完整表合计。

## [audit/check_root.csv](../audit/check_root.csv)　共 3605 行

| 分片 | 数据行号 | 行数 |
|---:|---|---:|
| 1 | [1–2000](audit_check_root_001.csv) | 2000 |
| 2 | [2001–3605](audit_check_root_002.csv) | 1605 |

## [audit/rechecks.csv](../audit/rechecks.csv)　共 5400 行

| 分片 | 数据行号 | 行数 |
|---:|---|---:|
| 1 | [1–2000](audit_rechecks_001.csv) | 2000 |
| 2 | [2001–4000](audit_rechecks_002.csv) | 2000 |
| 3 | [4001–5400](audit_rechecks_003.csv) | 1400 |

## [results/ab/draws.csv](../results/ab/draws.csv)　共 4060 行

| 分片 | 数据行号 | 行数 |
|---:|---|---:|
| 1 | [1–1535](results_ab_draws_001.csv) | 1535 |
| 2 | [1536–3194](results_ab_draws_002.csv) | 1659 |
| 3 | [3195–4060](results_ab_draws_003.csv) | 866 |

## [results/ab/intervals.csv](../results/ab/intervals.csv)　共 3382 行

| 分片 | 数据行号 | 行数 |
|---:|---|---:|
| 1 | [1–2000](results_ab_intervals_001.csv) | 2000 |
| 2 | [2001–3382](results_ab_intervals_002.csv) | 1382 |

## [results/ab/pairs.csv](../results/ab/pairs.csv)　共 5600 行

| 分片 | 数据行号 | 行数 |
|---:|---|---:|
| 1 | [1–1014](results_ab_pairs_001.csv) | 1014 |
| 2 | [1015–2119](results_ab_pairs_002.csv) | 1105 |
| 3 | [2120–3493](results_ab_pairs_003.csv) | 1374 |
| 4 | [3494–4686](results_ab_pairs_004.csv) | 1193 |
| 5 | [4687–5600](results_ab_pairs_005.csv) | 914 |

## [results/branches.csv](../results/branches.csv)　共 4704 行

| 分片 | 数据行号 | 行数 |
|---:|---|---:|
| 1 | [1–1977](results_branches_001.csv) | 1977 |
| 2 | [1978–3977](results_branches_002.csv) | 2000 |
| 3 | [3978–4704](results_branches_003.csv) | 727 |

## [results/donors.csv](../results/donors.csv)　共 2070 行

| 分片 | 数据行号 | 行数 |
|---:|---|---:|
| 1 | [1–1813](results_donors_001.csv) | 1813 |
| 2 | [1814–2070](results_donors_002.csv) | 257 |

## [results/episodes.csv](../results/episodes.csv)　共 1062 行

| 分片 | 数据行号 | 行数 |
|---:|---|---:|
| 1 | [1–609](results_episodes_001.csv) | 609 |
| 2 | [610–1062](results_episodes_002.csv) | 453 |

## [results/omission.csv](../results/omission.csv)　共 7172 行

| 分片 | 数据行号 | 行数 |
|---:|---|---:|
| 1 | [1–1360](results_omission_001.csv) | 1360 |
| 2 | [1361–2714](results_omission_002.csv) | 1354 |
| 3 | [2715–4081](results_omission_003.csv) | 1367 |
| 4 | [4082–5510](results_omission_004.csv) | 1429 |
| 5 | [5511–6941](results_omission_005.csv) | 1431 |
| 6 | [6942–7172](results_omission_006.csv) | 231 |

## [results/omit/affected.csv](../results/omit/affected.csv)　共 16696 行

| 分片 | 数据行号 | 行数 |
|---:|---|---:|
| 1 | [1–2000](results_omit_affected_001.csv) | 2000 |
| 2 | [2001–4000](results_omit_affected_002.csv) | 2000 |
| 3 | [4001–6000](results_omit_affected_003.csv) | 2000 |
| 4 | [6001–8000](results_omit_affected_004.csv) | 2000 |
| 5 | [8001–10000](results_omit_affected_005.csv) | 2000 |
| 6 | [10001–12000](results_omit_affected_006.csv) | 2000 |
| 7 | [12001–14000](results_omit_affected_007.csv) | 2000 |
| 8 | [14001–16000](results_omit_affected_008.csv) | 2000 |
| 9 | [16001–16696](results_omit_affected_009.csv) | 696 |

## [results/omit/events.csv](../results/omit/events.csv)　共 15368 行

| 分片 | 数据行号 | 行数 |
|---:|---|---:|
| 1 | [1–1997](results_omit_events_001.csv) | 1997 |
| 2 | [1998–3878](results_omit_events_002.csv) | 1881 |
| 3 | [3879–5761](results_omit_events_003.csv) | 1883 |
| 4 | [5762–7665](results_omit_events_004.csv) | 1904 |
| 5 | [7666–9595](results_omit_events_005.csv) | 1930 |
| 6 | [9596–11564](results_omit_events_006.csv) | 1969 |
| 7 | [11565–13564](results_omit_events_007.csv) | 2000 |
| 8 | [13565–15368](results_omit_events_008.csv) | 1804 |

## [results/scale/scores.csv](../results/scale/scores.csv)　共 3288 行

| 分片 | 数据行号 | 行数 |
|---:|---|---:|
| 1 | [1–1313](results_scale_scores_001.csv) | 1313 |
| 2 | [1314–2629](results_scale_scores_002.csv) | 1316 |
| 3 | [2630–3288](results_scale_scores_003.csv) | 659 |

## [results/scale/windows.csv](../results/scale/windows.csv)　共 47418 行

| 分片 | 数据行号 | 行数 |
|---:|---|---:|
| 1 | [1–2000](results_scale_windows_001.csv) | 2000 |
| 2 | [2001–4000](results_scale_windows_002.csv) | 2000 |
| 3 | [4001–6000](results_scale_windows_003.csv) | 2000 |
| 4 | [6001–8000](results_scale_windows_004.csv) | 2000 |
| 5 | [8001–10000](results_scale_windows_005.csv) | 2000 |
| 6 | [10001–12000](results_scale_windows_006.csv) | 2000 |
| 7 | [12001–14000](results_scale_windows_007.csv) | 2000 |
| 8 | [14001–16000](results_scale_windows_008.csv) | 2000 |
| 9 | [16001–18000](results_scale_windows_009.csv) | 2000 |
| 10 | [18001–20000](results_scale_windows_010.csv) | 2000 |
| 11 | [20001–22000](results_scale_windows_011.csv) | 2000 |
| 12 | [22001–24000](results_scale_windows_012.csv) | 2000 |
| 13 | [24001–26000](results_scale_windows_013.csv) | 2000 |
| 14 | [26001–28000](results_scale_windows_014.csv) | 2000 |
| 15 | [28001–30000](results_scale_windows_015.csv) | 2000 |
| 16 | [30001–32000](results_scale_windows_016.csv) | 2000 |
| 17 | [32001–34000](results_scale_windows_017.csv) | 2000 |
| 18 | [34001–36000](results_scale_windows_018.csv) | 2000 |
| 19 | [36001–38000](results_scale_windows_019.csv) | 2000 |
| 20 | [38001–40000](results_scale_windows_020.csv) | 2000 |
| 21 | [40001–42000](results_scale_windows_021.csv) | 2000 |
| 22 | [42001–44000](results_scale_windows_022.csv) | 2000 |
| 23 | [44001–46000](results_scale_windows_023.csv) | 2000 |
| 24 | [46001–47418](results_scale_windows_024.csv) | 1418 |

## [results/scores.csv](../results/scores.csv)　共 24613 行

| 分片 | 数据行号 | 行数 |
|---:|---|---:|
| 1 | [1–1226](results_scores_001.csv) | 1226 |
| 2 | [1227–2454](results_scores_002.csv) | 1228 |
| 3 | [2455–3680](results_scores_003.csv) | 1226 |
| 4 | [3681–4903](results_scores_004.csv) | 1223 |
| 5 | [4904–6132](results_scores_005.csv) | 1229 |
| 6 | [6133–7377](results_scores_006.csv) | 1245 |
| 7 | [7378–8658](results_scores_007.csv) | 1281 |
| 8 | [8659–9951](results_scores_008.csv) | 1293 |
| 9 | [9952–11248](results_scores_009.csv) | 1297 |
| 10 | [11249–12536](results_scores_010.csv) | 1288 |
| 11 | [12537–13826](results_scores_011.csv) | 1290 |
| 12 | [13827–15112](results_scores_012.csv) | 1286 |
| 13 | [15113–16390](results_scores_013.csv) | 1278 |
| 14 | [16391–17684](results_scores_014.csv) | 1294 |
| 15 | [17685–18975](results_scores_015.csv) | 1291 |
| 16 | [18976–20263](results_scores_016.csv) | 1288 |
| 17 | [20264–21552](results_scores_017.csv) | 1289 |
| 18 | [21553–22832](results_scores_018.csv) | 1280 |
| 19 | [22833–24126](results_scores_019.csv) | 1294 |
| 20 | [24127–24613](results_scores_020.csv) | 487 |

## [results/stage/bins.csv](../results/stage/bins.csv)　共 9022 行

| 分片 | 数据行号 | 行数 |
|---:|---|---:|
| 1 | [1–2000](results_stage_bins_001.csv) | 2000 |
| 2 | [2001–4000](results_stage_bins_002.csv) | 2000 |
| 3 | [4001–6000](results_stage_bins_003.csv) | 2000 |
| 4 | [6001–8000](results_stage_bins_004.csv) | 2000 |
| 5 | [8001–9022](results_stage_bins_005.csv) | 1022 |

## [results/windows.csv](../results/windows.csv)　共 351118 行

| 分片 | 数据行号 | 行数 |
|---:|---|---:|
| 1 | [1–2000](results_windows_001.csv) | 2000 |
| 2 | [2001–4000](results_windows_002.csv) | 2000 |
| 3 | [4001–6000](results_windows_003.csv) | 2000 |
| 4 | [6001–8000](results_windows_004.csv) | 2000 |
| 5 | [8001–10000](results_windows_005.csv) | 2000 |
| 6 | [10001–12000](results_windows_006.csv) | 2000 |
| 7 | [12001–14000](results_windows_007.csv) | 2000 |
| 8 | [14001–16000](results_windows_008.csv) | 2000 |
| 9 | [16001–18000](results_windows_009.csv) | 2000 |
| 10 | [18001–20000](results_windows_010.csv) | 2000 |
| 11 | [20001–22000](results_windows_011.csv) | 2000 |
| 12 | [22001–24000](results_windows_012.csv) | 2000 |
| 13 | [24001–26000](results_windows_013.csv) | 2000 |
| 14 | [26001–28000](results_windows_014.csv) | 2000 |
| 15 | [28001–30000](results_windows_015.csv) | 2000 |
| 16 | [30001–32000](results_windows_016.csv) | 2000 |
| 17 | [32001–34000](results_windows_017.csv) | 2000 |
| 18 | [34001–36000](results_windows_018.csv) | 2000 |
| 19 | [36001–38000](results_windows_019.csv) | 2000 |
| 20 | [38001–40000](results_windows_020.csv) | 2000 |
| 21 | [40001–42000](results_windows_021.csv) | 2000 |
| 22 | [42001–44000](results_windows_022.csv) | 2000 |
| 23 | [44001–46000](results_windows_023.csv) | 2000 |
| 24 | [46001–48000](results_windows_024.csv) | 2000 |
| 25 | [48001–50000](results_windows_025.csv) | 2000 |
| 26 | [50001–52000](results_windows_026.csv) | 2000 |
| 27 | [52001–54000](results_windows_027.csv) | 2000 |
| 28 | [54001–56000](results_windows_028.csv) | 2000 |
| 29 | [56001–58000](results_windows_029.csv) | 2000 |
| 30 | [58001–60000](results_windows_030.csv) | 2000 |
| 31 | [60001–62000](results_windows_031.csv) | 2000 |
| 32 | [62001–64000](results_windows_032.csv) | 2000 |
| 33 | [64001–66000](results_windows_033.csv) | 2000 |
| 34 | [66001–68000](results_windows_034.csv) | 2000 |
| 35 | [68001–70000](results_windows_035.csv) | 2000 |
| 36 | [70001–72000](results_windows_036.csv) | 2000 |
| 37 | [72001–74000](results_windows_037.csv) | 2000 |
| 38 | [74001–76000](results_windows_038.csv) | 2000 |
| 39 | [76001–78000](results_windows_039.csv) | 2000 |
| 40 | [78001–80000](results_windows_040.csv) | 2000 |
| 41 | [80001–82000](results_windows_041.csv) | 2000 |
| 42 | [82001–84000](results_windows_042.csv) | 2000 |
| 43 | [84001–86000](results_windows_043.csv) | 2000 |
| 44 | [86001–88000](results_windows_044.csv) | 2000 |
| 45 | [88001–90000](results_windows_045.csv) | 2000 |
| 46 | [90001–92000](results_windows_046.csv) | 2000 |
| 47 | [92001–94000](results_windows_047.csv) | 2000 |
| 48 | [94001–96000](results_windows_048.csv) | 2000 |
| 49 | [96001–98000](results_windows_049.csv) | 2000 |
| 50 | [98001–100000](results_windows_050.csv) | 2000 |
| 51 | [100001–102000](results_windows_051.csv) | 2000 |
| 52 | [102001–104000](results_windows_052.csv) | 2000 |
| 53 | [104001–106000](results_windows_053.csv) | 2000 |
| 54 | [106001–108000](results_windows_054.csv) | 2000 |
| 55 | [108001–110000](results_windows_055.csv) | 2000 |
| 56 | [110001–112000](results_windows_056.csv) | 2000 |
| 57 | [112001–114000](results_windows_057.csv) | 2000 |
| 58 | [114001–116000](results_windows_058.csv) | 2000 |
| 59 | [116001–118000](results_windows_059.csv) | 2000 |
| 60 | [118001–120000](results_windows_060.csv) | 2000 |
| 61 | [120001–122000](results_windows_061.csv) | 2000 |
| 62 | [122001–124000](results_windows_062.csv) | 2000 |
| 63 | [124001–126000](results_windows_063.csv) | 2000 |
| 64 | [126001–128000](results_windows_064.csv) | 2000 |
| 65 | [128001–130000](results_windows_065.csv) | 2000 |
| 66 | [130001–132000](results_windows_066.csv) | 2000 |
| 67 | [132001–134000](results_windows_067.csv) | 2000 |
| 68 | [134001–136000](results_windows_068.csv) | 2000 |
| 69 | [136001–138000](results_windows_069.csv) | 2000 |
| 70 | [138001–140000](results_windows_070.csv) | 2000 |
| 71 | [140001–142000](results_windows_071.csv) | 2000 |
| 72 | [142001–144000](results_windows_072.csv) | 2000 |
| 73 | [144001–146000](results_windows_073.csv) | 2000 |
| 74 | [146001–148000](results_windows_074.csv) | 2000 |
| 75 | [148001–150000](results_windows_075.csv) | 2000 |
| 76 | [150001–152000](results_windows_076.csv) | 2000 |
| 77 | [152001–154000](results_windows_077.csv) | 2000 |
| 78 | [154001–156000](results_windows_078.csv) | 2000 |
| 79 | [156001–158000](results_windows_079.csv) | 2000 |
| 80 | [158001–160000](results_windows_080.csv) | 2000 |
| 81 | [160001–162000](results_windows_081.csv) | 2000 |
| 82 | [162001–164000](results_windows_082.csv) | 2000 |
| 83 | [164001–166000](results_windows_083.csv) | 2000 |
| 84 | [166001–168000](results_windows_084.csv) | 2000 |
| 85 | [168001–170000](results_windows_085.csv) | 2000 |
| 86 | [170001–172000](results_windows_086.csv) | 2000 |
| 87 | [172001–174000](results_windows_087.csv) | 2000 |
| 88 | [174001–176000](results_windows_088.csv) | 2000 |
| 89 | [176001–178000](results_windows_089.csv) | 2000 |
| 90 | [178001–180000](results_windows_090.csv) | 2000 |
| 91 | [180001–182000](results_windows_091.csv) | 2000 |
| 92 | [182001–184000](results_windows_092.csv) | 2000 |
| 93 | [184001–186000](results_windows_093.csv) | 2000 |
| 94 | [186001–188000](results_windows_094.csv) | 2000 |
| 95 | [188001–190000](results_windows_095.csv) | 2000 |
| 96 | [190001–192000](results_windows_096.csv) | 2000 |
| 97 | [192001–194000](results_windows_097.csv) | 2000 |
| 98 | [194001–196000](results_windows_098.csv) | 2000 |
| 99 | [196001–198000](results_windows_099.csv) | 2000 |
| 100 | [198001–200000](results_windows_100.csv) | 2000 |
| 101 | [200001–202000](results_windows_101.csv) | 2000 |
| 102 | [202001–204000](results_windows_102.csv) | 2000 |
| 103 | [204001–206000](results_windows_103.csv) | 2000 |
| 104 | [206001–208000](results_windows_104.csv) | 2000 |
| 105 | [208001–210000](results_windows_105.csv) | 2000 |
| 106 | [210001–212000](results_windows_106.csv) | 2000 |
| 107 | [212001–214000](results_windows_107.csv) | 2000 |
| 108 | [214001–216000](results_windows_108.csv) | 2000 |
| 109 | [216001–218000](results_windows_109.csv) | 2000 |
| 110 | [218001–220000](results_windows_110.csv) | 2000 |
| 111 | [220001–222000](results_windows_111.csv) | 2000 |
| 112 | [222001–224000](results_windows_112.csv) | 2000 |
| 113 | [224001–226000](results_windows_113.csv) | 2000 |
| 114 | [226001–228000](results_windows_114.csv) | 2000 |
| 115 | [228001–230000](results_windows_115.csv) | 2000 |
| 116 | [230001–232000](results_windows_116.csv) | 2000 |
| 117 | [232001–234000](results_windows_117.csv) | 2000 |
| 118 | [234001–236000](results_windows_118.csv) | 2000 |
| 119 | [236001–238000](results_windows_119.csv) | 2000 |
| 120 | [238001–240000](results_windows_120.csv) | 2000 |
| 121 | [240001–242000](results_windows_121.csv) | 2000 |
| 122 | [242001–244000](results_windows_122.csv) | 2000 |
| 123 | [244001–246000](results_windows_123.csv) | 2000 |
| 124 | [246001–248000](results_windows_124.csv) | 2000 |
| 125 | [248001–250000](results_windows_125.csv) | 2000 |
| 126 | [250001–252000](results_windows_126.csv) | 2000 |
| 127 | [252001–254000](results_windows_127.csv) | 2000 |
| 128 | [254001–256000](results_windows_128.csv) | 2000 |
| 129 | [256001–258000](results_windows_129.csv) | 2000 |
| 130 | [258001–260000](results_windows_130.csv) | 2000 |
| 131 | [260001–262000](results_windows_131.csv) | 2000 |
| 132 | [262001–264000](results_windows_132.csv) | 2000 |
| 133 | [264001–266000](results_windows_133.csv) | 2000 |
| 134 | [266001–268000](results_windows_134.csv) | 2000 |
| 135 | [268001–270000](results_windows_135.csv) | 2000 |
| 136 | [270001–272000](results_windows_136.csv) | 2000 |
| 137 | [272001–274000](results_windows_137.csv) | 2000 |
| 138 | [274001–276000](results_windows_138.csv) | 2000 |
| 139 | [276001–278000](results_windows_139.csv) | 2000 |
| 140 | [278001–280000](results_windows_140.csv) | 2000 |
| 141 | [280001–282000](results_windows_141.csv) | 2000 |
| 142 | [282001–284000](results_windows_142.csv) | 2000 |
| 143 | [284001–286000](results_windows_143.csv) | 2000 |
| 144 | [286001–288000](results_windows_144.csv) | 2000 |
| 145 | [288001–290000](results_windows_145.csv) | 2000 |
| 146 | [290001–292000](results_windows_146.csv) | 2000 |
| 147 | [292001–294000](results_windows_147.csv) | 2000 |
| 148 | [294001–296000](results_windows_148.csv) | 2000 |
| 149 | [296001–298000](results_windows_149.csv) | 2000 |
| 150 | [298001–300000](results_windows_150.csv) | 2000 |
| 151 | [300001–302000](results_windows_151.csv) | 2000 |
| 152 | [302001–304000](results_windows_152.csv) | 2000 |
| 153 | [304001–306000](results_windows_153.csv) | 2000 |
| 154 | [306001–308000](results_windows_154.csv) | 2000 |
| 155 | [308001–310000](results_windows_155.csv) | 2000 |
| 156 | [310001–312000](results_windows_156.csv) | 2000 |
| 157 | [312001–314000](results_windows_157.csv) | 2000 |
| 158 | [314001–316000](results_windows_158.csv) | 2000 |
| 159 | [316001–318000](results_windows_159.csv) | 2000 |
| 160 | [318001–320000](results_windows_160.csv) | 2000 |
| 161 | [320001–322000](results_windows_161.csv) | 2000 |
| 162 | [322001–324000](results_windows_162.csv) | 2000 |
| 163 | [324001–326000](results_windows_163.csv) | 2000 |
| 164 | [326001–328000](results_windows_164.csv) | 2000 |
| 165 | [328001–330000](results_windows_165.csv) | 2000 |
| 166 | [330001–332000](results_windows_166.csv) | 2000 |
| 167 | [332001–334000](results_windows_167.csv) | 2000 |
| 168 | [334001–336000](results_windows_168.csv) | 2000 |
| 169 | [336001–338000](results_windows_169.csv) | 2000 |
| 170 | [338001–340000](results_windows_170.csv) | 2000 |
| 171 | [340001–342000](results_windows_171.csv) | 2000 |
| 172 | [342001–344000](results_windows_172.csv) | 2000 |
| 173 | [344001–346000](results_windows_173.csv) | 2000 |
| 174 | [346001–348000](results_windows_174.csv) | 2000 |
| 175 | [348001–350000](results_windows_175.csv) | 2000 |
| 176 | [350001–351118](results_windows_176.csv) | 1118 |
