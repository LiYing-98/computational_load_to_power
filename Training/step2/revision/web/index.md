# 公开大表分片

[阅读指南](../GITHUB_REVIEW_GUIDE.md) · [分片清单](parts.csv) · [全部文件](../PUBLIC_MANIFEST.csv)

每张完整表都在原路径。行号从首条数据记 1，含两端。分片均带相同表头。按序拼接时只保留一个表头，勿与完整表合计。

## [audit/inputs.csv](../audit/inputs.csv)　共 6276 行

| 分片 | 数据行号 | 行数 |
|---:|---|---:|
| 1 | [1–2000](audit_inputs_001.csv) | 2000 |
| 2 | [2001–4000](audit_inputs_002.csv) | 2000 |
| 3 | [4001–6000](audit_inputs_003.csv) | 2000 |
| 4 | [6001–6276](audit_inputs_004.csv) | 276 |

## [prior/row_checks.csv](../prior/row_checks.csv)　共 17819 行

| 分片 | 数据行号 | 行数 |
|---:|---|---:|
| 1 | [1–2000](prior_row_checks_001.csv) | 2000 |
| 2 | [2001–4000](prior_row_checks_002.csv) | 2000 |
| 3 | [4001–6000](prior_row_checks_003.csv) | 2000 |
| 4 | [6001–8000](prior_row_checks_004.csv) | 2000 |
| 5 | [8001–10000](prior_row_checks_005.csv) | 2000 |
| 6 | [10001–12000](prior_row_checks_006.csv) | 2000 |
| 7 | [12001–14000](prior_row_checks_007.csv) | 2000 |
| 8 | [14001–16000](prior_row_checks_008.csv) | 2000 |
| 9 | [16001–17819](prior_row_checks_009.csv) | 1819 |

## [results/z04/bins.csv](../results/z04/bins.csv)　共 12941 行

| 分片 | 数据行号 | 行数 |
|---:|---|---:|
| 1 | [1–2000](results_z04_bins_001.csv) | 2000 |
| 2 | [2001–4000](results_z04_bins_002.csv) | 2000 |
| 3 | [4001–6000](results_z04_bins_003.csv) | 2000 |
| 4 | [6001–8000](results_z04_bins_004.csv) | 2000 |
| 5 | [8001–10000](results_z04_bins_005.csv) | 2000 |
| 6 | [10001–12000](results_z04_bins_006.csv) | 2000 |
| 7 | [12001–12941](results_z04_bins_007.csv) | 941 |

## [results/z12/event_map.csv](../results/z12/event_map.csv)　共 69366 行

| 分片 | 数据行号 | 行数 |
|---:|---|---:|
| 1 | [1–2000](results_z12_event_map_001.csv) | 2000 |
| 2 | [2001–4000](results_z12_event_map_002.csv) | 2000 |
| 3 | [4001–6000](results_z12_event_map_003.csv) | 2000 |
| 4 | [6001–8000](results_z12_event_map_004.csv) | 2000 |
| 5 | [8001–10000](results_z12_event_map_005.csv) | 2000 |
| 6 | [10001–12000](results_z12_event_map_006.csv) | 2000 |
| 7 | [12001–14000](results_z12_event_map_007.csv) | 2000 |
| 8 | [14001–16000](results_z12_event_map_008.csv) | 2000 |
| 9 | [16001–18000](results_z12_event_map_009.csv) | 2000 |
| 10 | [18001–20000](results_z12_event_map_010.csv) | 2000 |
| 11 | [20001–22000](results_z12_event_map_011.csv) | 2000 |
| 12 | [22001–24000](results_z12_event_map_012.csv) | 2000 |
| 13 | [24001–26000](results_z12_event_map_013.csv) | 2000 |
| 14 | [26001–28000](results_z12_event_map_014.csv) | 2000 |
| 15 | [28001–30000](results_z12_event_map_015.csv) | 2000 |
| 16 | [30001–32000](results_z12_event_map_016.csv) | 2000 |
| 17 | [32001–34000](results_z12_event_map_017.csv) | 2000 |
| 18 | [34001–36000](results_z12_event_map_018.csv) | 2000 |
| 19 | [36001–38000](results_z12_event_map_019.csv) | 2000 |
| 20 | [38001–40000](results_z12_event_map_020.csv) | 2000 |
| 21 | [40001–42000](results_z12_event_map_021.csv) | 2000 |
| 22 | [42001–44000](results_z12_event_map_022.csv) | 2000 |
| 23 | [44001–46000](results_z12_event_map_023.csv) | 2000 |
| 24 | [46001–48000](results_z12_event_map_024.csv) | 2000 |
| 25 | [48001–50000](results_z12_event_map_025.csv) | 2000 |
| 26 | [50001–52000](results_z12_event_map_026.csv) | 2000 |
| 27 | [52001–54000](results_z12_event_map_027.csv) | 2000 |
| 28 | [54001–56000](results_z12_event_map_028.csv) | 2000 |
| 29 | [56001–58000](results_z12_event_map_029.csv) | 2000 |
| 30 | [58001–60000](results_z12_event_map_030.csv) | 2000 |
| 31 | [60001–62000](results_z12_event_map_031.csv) | 2000 |
| 32 | [62001–64000](results_z12_event_map_032.csv) | 2000 |
| 33 | [64001–66000](results_z12_event_map_033.csv) | 2000 |
| 34 | [66001–68000](results_z12_event_map_034.csv) | 2000 |
| 35 | [68001–69366](results_z12_event_map_035.csv) | 1366 |

## [results/z12/events.csv](../results/z12/events.csv)　共 67534 行

| 分片 | 数据行号 | 行数 |
|---:|---|---:|
| 1 | [1–1488](results_z12_events_001.csv) | 1488 |
| 2 | [1489–2877](results_z12_events_002.csv) | 1389 |
| 3 | [2878–4265](results_z12_events_003.csv) | 1388 |
| 4 | [4266–5731](results_z12_events_004.csv) | 1466 |
| 5 | [5732–7236](results_z12_events_005.csv) | 1505 |
| 6 | [7237–8700](results_z12_events_006.csv) | 1464 |
| 7 | [8701–10084](results_z12_events_007.csv) | 1384 |
| 8 | [10085–11468](results_z12_events_008.csv) | 1384 |
| 9 | [11469–12935](results_z12_events_009.csv) | 1467 |
| 10 | [12936–14442](results_z12_events_010.csv) | 1507 |
| 11 | [14443–15908](results_z12_events_011.csv) | 1466 |
| 12 | [15909–17288](results_z12_events_012.csv) | 1380 |
| 13 | [17289–18667](results_z12_events_013.csv) | 1379 |
| 14 | [18668–20127](results_z12_events_014.csv) | 1460 |
| 15 | [20128–21629](results_z12_events_015.csv) | 1502 |
| 16 | [21630–23094](results_z12_events_016.csv) | 1465 |
| 17 | [23095–24482](results_z12_events_017.csv) | 1388 |
| 18 | [24483–25870](results_z12_events_018.csv) | 1388 |
| 19 | [25871–27331](results_z12_events_019.csv) | 1461 |
| 20 | [27332–28834](results_z12_events_020.csv) | 1503 |
| 21 | [28835–30304](results_z12_events_021.csv) | 1470 |
| 22 | [30305–31694](results_z12_events_022.csv) | 1390 |
| 23 | [31695–33084](results_z12_events_023.csv) | 1390 |
| 24 | [33085–34550](results_z12_events_024.csv) | 1466 |
| 25 | [34551–36062](results_z12_events_025.csv) | 1512 |
| 26 | [36063–37537](results_z12_events_026.csv) | 1475 |
| 27 | [37538–38918](results_z12_events_027.csv) | 1381 |
| 28 | [38919–40414](results_z12_events_028.csv) | 1496 |
| 29 | [40415–41830](results_z12_events_029.csv) | 1416 |
| 30 | [41831–43254](results_z12_events_030.csv) | 1424 |
| 31 | [43255–44737](results_z12_events_031.csv) | 1483 |
| 32 | [44738–46116](results_z12_events_032.csv) | 1379 |
| 33 | [46117–47602](results_z12_events_033.csv) | 1486 |
| 34 | [47603–49023](results_z12_events_034.csv) | 1421 |
| 35 | [49024–50406](results_z12_events_035.csv) | 1383 |
| 36 | [50407–51906](results_z12_events_036.csv) | 1500 |
| 37 | [51907–53335](results_z12_events_037.csv) | 1429 |
| 38 | [53336–54753](results_z12_events_038.csv) | 1418 |
| 39 | [54754–56249](results_z12_events_039.csv) | 1496 |
| 40 | [56250–57641](results_z12_events_040.csv) | 1392 |
| 41 | [57642–59141](results_z12_events_041.csv) | 1500 |
| 42 | [59142–60572](results_z12_events_042.csv) | 1431 |
| 43 | [60573–62019](results_z12_events_043.csv) | 1447 |
| 44 | [62020–63477](results_z12_events_044.csv) | 1458 |
| 45 | [63478–64922](results_z12_events_045.csv) | 1445 |
| 46 | [64923–66373](results_z12_events_046.csv) | 1451 |
| 47 | [66374–67534](results_z12_events_047.csv) | 1161 |
