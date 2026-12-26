# Training_step4 可直接阅读的数据

[审查顺序](../GITHUB_REVIEW_GUIDE.md) · [主报告](../reports/main.md) · [分片清单](parts.csv) · [摘表规则](extracts.csv)

每个分片含原表头，最多 2,000 条数据和 410,000 字节。片号顺序对应原表数据行，首行数据编号为 1。两份 gzip 表以解压后的 CSV 切分，全部记录都可直接阅读。原表、摘表和分片共享数据，不合并计数。网页预览不全时请打开对应片段的 Raw。

## 适合先读的摘表

|内容|文件|数据行|
|---|---|---:|
|B0–B3 留一常值的刻钟覆盖与误差|[same_F.csv](same_F.csv)|104|
|启动修正的实际覆盖和回退|[entry.csv](entry.csv)|82|
|事后分段删减逐作业刻钟误差|[post.csv](post.csv)|672|
|扩散与 LoRA 同档代表对照|[stages.csv](stages.csv)|230|
|先结束上限的同代表刻钟对照|[prior.csv](prior.csv)|110|
|937 最差分钟及其所在刻钟|[valley.csv](valley.csv)|2|
|导出 083、014 和同标签上冲对照|[x04.csv](x04.csv)|150|
|活动卡数与相同历史池的关系|[sensitivity.csv](sensitivity.csv)|12|
|同步与随机相位的逐次峰谷|[sync.csv](sync.csv)|192|

## 大表分片

### [audit/isolation.csv](../audit/isolation.csv)

7,912 行 · 5 片

[001](audit_isolation_001.csv) · [002](audit_isolation_002.csv) · [003](audit_isolation_003.csv) · [004](audit_isolation_004.csv) · [005](audit_isolation_005.csv)

### [audit/splits.csv](../audit/splits.csv)

68,575 行 · 35 片

[001](audit_splits_001.csv) · [002](audit_splits_002.csv) · [003](audit_splits_003.csv) · [004](audit_splits_004.csv) · [005](audit_splits_005.csv) · [006](audit_splits_006.csv) · [007](audit_splits_007.csv) · [008](audit_splits_008.csv) · [009](audit_splits_009.csv) · [010](audit_splits_010.csv) · [011](audit_splits_011.csv) · [012](audit_splits_012.csv) · [013](audit_splits_013.csv) · [014](audit_splits_014.csv) · [015](audit_splits_015.csv)

[016](audit_splits_016.csv) · [017](audit_splits_017.csv) · [018](audit_splits_018.csv) · [019](audit_splits_019.csv) · [020](audit_splits_020.csv) · [021](audit_splits_021.csv) · [022](audit_splits_022.csv) · [023](audit_splits_023.csv) · [024](audit_splits_024.csv) · [025](audit_splits_025.csv) · [026](audit_splits_026.csv) · [027](audit_splits_027.csv) · [028](audit_splits_028.csv) · [029](audit_splits_029.csv) · [030](audit_splits_030.csv)

[031](audit_splits_031.csv) · [032](audit_splits_032.csv) · [033](audit_splits_033.csv) · [034](audit_splits_034.csv) · [035](audit_splits_035.csv)

### [plans/schedule.csv](../plans/schedule.csv)

5,582 行 · 4 片

[001](plans_schedule_001.csv) · [002](plans_schedule_002.csv) · [003](plans_schedule_003.csv) · [004](plans_schedule_004.csv)

### [results/case_minutes.csv](../results/case_minutes.csv)

3,706 行 · 2 片

[001](results_case_minutes_001.csv) · [002](results_case_minutes_002.csv)

### [results/comparisons.csv](../results/comparisons.csv)

30,970 行 · 25 片

[001](results_comparisons_001.csv) · [002](results_comparisons_002.csv) · [003](results_comparisons_003.csv) · [004](results_comparisons_004.csv) · [005](results_comparisons_005.csv) · [006](results_comparisons_006.csv) · [007](results_comparisons_007.csv) · [008](results_comparisons_008.csv) · [009](results_comparisons_009.csv) · [010](results_comparisons_010.csv) · [011](results_comparisons_011.csv) · [012](results_comparisons_012.csv) · [013](results_comparisons_013.csv) · [014](results_comparisons_014.csv) · [015](results_comparisons_015.csv)

[016](results_comparisons_016.csv) · [017](results_comparisons_017.csv) · [018](results_comparisons_018.csv) · [019](results_comparisons_019.csv) · [020](results_comparisons_020.csv) · [021](results_comparisons_021.csv) · [022](results_comparisons_022.csv) · [023](results_comparisons_023.csv) · [024](results_comparisons_024.csv) · [025](results_comparisons_025.csv)

### [results/donors.csv](../results/donors.csv)

157,430 行 · 79 片

[001](results_donors_001.csv) · [002](results_donors_002.csv) · [003](results_donors_003.csv) · [004](results_donors_004.csv) · [005](results_donors_005.csv) · [006](results_donors_006.csv) · [007](results_donors_007.csv) · [008](results_donors_008.csv) · [009](results_donors_009.csv) · [010](results_donors_010.csv) · [011](results_donors_011.csv) · [012](results_donors_012.csv) · [013](results_donors_013.csv) · [014](results_donors_014.csv) · [015](results_donors_015.csv)

[016](results_donors_016.csv) · [017](results_donors_017.csv) · [018](results_donors_018.csv) · [019](results_donors_019.csv) · [020](results_donors_020.csv) · [021](results_donors_021.csv) · [022](results_donors_022.csv) · [023](results_donors_023.csv) · [024](results_donors_024.csv) · [025](results_donors_025.csv) · [026](results_donors_026.csv) · [027](results_donors_027.csv) · [028](results_donors_028.csv) · [029](results_donors_029.csv) · [030](results_donors_030.csv)

[031](results_donors_031.csv) · [032](results_donors_032.csv) · [033](results_donors_033.csv) · [034](results_donors_034.csv) · [035](results_donors_035.csv) · [036](results_donors_036.csv) · [037](results_donors_037.csv) · [038](results_donors_038.csv) · [039](results_donors_039.csv) · [040](results_donors_040.csv) · [041](results_donors_041.csv) · [042](results_donors_042.csv) · [043](results_donors_043.csv) · [044](results_donors_044.csv) · [045](results_donors_045.csv)

[046](results_donors_046.csv) · [047](results_donors_047.csv) · [048](results_donors_048.csv) · [049](results_donors_049.csv) · [050](results_donors_050.csv) · [051](results_donors_051.csv) · [052](results_donors_052.csv) · [053](results_donors_053.csv) · [054](results_donors_054.csv) · [055](results_donors_055.csv) · [056](results_donors_056.csv) · [057](results_donors_057.csv) · [058](results_donors_058.csv) · [059](results_donors_059.csv) · [060](results_donors_060.csv)

[061](results_donors_061.csv) · [062](results_donors_062.csv) · [063](results_donors_063.csv) · [064](results_donors_064.csv) · [065](results_donors_065.csv) · [066](results_donors_066.csv) · [067](results_donors_067.csv) · [068](results_donors_068.csv) · [069](results_donors_069.csv) · [070](results_donors_070.csv) · [071](results_donors_071.csv) · [072](results_donors_072.csv) · [073](results_donors_073.csv) · [074](results_donors_074.csv) · [075](results_donors_075.csv)

[076](results_donors_076.csv) · [077](results_donors_077.csv) · [078](results_donors_078.csv) · [079](results_donors_079.csv)

### [results/fit/coverage.csv](../results/fit/coverage.csv)

9,268 行 · 6 片

[001](results_fit_coverage_001.csv) · [002](results_fit_coverage_002.csv) · [003](results_fit_coverage_003.csv) · [004](results_fit_coverage_004.csv) · [005](results_fit_coverage_005.csv) · [006](results_fit_coverage_006.csv)

### [results/fit/field_effects.csv](../results/fit/field_effects.csv)

1,352 行 · 2 片

[001](results_fit_field_effects_001.csv) · [002](results_fit_field_effects_002.csv)

### [results/fit/registry.csv](../results/fit/registry.csv)

7,912 行 · 11 片

[001](results_fit_registry_001.csv) · [002](results_fit_registry_002.csv) · [003](results_fit_registry_003.csv) · [004](results_fit_registry_004.csv) · [005](results_fit_registry_005.csv) · [006](results_fit_registry_006.csv) · [007](results_fit_registry_007.csv) · [008](results_fit_registry_008.csv) · [009](results_fit_registry_009.csv) · [010](results_fit_registry_010.csv) · [011](results_fit_registry_011.csv)

### [results/fit/windows_S01.csv.gz](../results/fit/windows_S01.csv.gz)

140,683 行 · 76 片

[001](results_fit_windows_S01_001.csv) · [002](results_fit_windows_S01_002.csv) · [003](results_fit_windows_S01_003.csv) · [004](results_fit_windows_S01_004.csv) · [005](results_fit_windows_S01_005.csv) · [006](results_fit_windows_S01_006.csv) · [007](results_fit_windows_S01_007.csv) · [008](results_fit_windows_S01_008.csv) · [009](results_fit_windows_S01_009.csv) · [010](results_fit_windows_S01_010.csv) · [011](results_fit_windows_S01_011.csv) · [012](results_fit_windows_S01_012.csv) · [013](results_fit_windows_S01_013.csv) · [014](results_fit_windows_S01_014.csv) · [015](results_fit_windows_S01_015.csv)

[016](results_fit_windows_S01_016.csv) · [017](results_fit_windows_S01_017.csv) · [018](results_fit_windows_S01_018.csv) · [019](results_fit_windows_S01_019.csv) · [020](results_fit_windows_S01_020.csv) · [021](results_fit_windows_S01_021.csv) · [022](results_fit_windows_S01_022.csv) · [023](results_fit_windows_S01_023.csv) · [024](results_fit_windows_S01_024.csv) · [025](results_fit_windows_S01_025.csv) · [026](results_fit_windows_S01_026.csv) · [027](results_fit_windows_S01_027.csv) · [028](results_fit_windows_S01_028.csv) · [029](results_fit_windows_S01_029.csv) · [030](results_fit_windows_S01_030.csv)

[031](results_fit_windows_S01_031.csv) · [032](results_fit_windows_S01_032.csv) · [033](results_fit_windows_S01_033.csv) · [034](results_fit_windows_S01_034.csv) · [035](results_fit_windows_S01_035.csv) · [036](results_fit_windows_S01_036.csv) · [037](results_fit_windows_S01_037.csv) · [038](results_fit_windows_S01_038.csv) · [039](results_fit_windows_S01_039.csv) · [040](results_fit_windows_S01_040.csv) · [041](results_fit_windows_S01_041.csv) · [042](results_fit_windows_S01_042.csv) · [043](results_fit_windows_S01_043.csv) · [044](results_fit_windows_S01_044.csv) · [045](results_fit_windows_S01_045.csv)

[046](results_fit_windows_S01_046.csv) · [047](results_fit_windows_S01_047.csv) · [048](results_fit_windows_S01_048.csv) · [049](results_fit_windows_S01_049.csv) · [050](results_fit_windows_S01_050.csv) · [051](results_fit_windows_S01_051.csv) · [052](results_fit_windows_S01_052.csv) · [053](results_fit_windows_S01_053.csv) · [054](results_fit_windows_S01_054.csv) · [055](results_fit_windows_S01_055.csv) · [056](results_fit_windows_S01_056.csv) · [057](results_fit_windows_S01_057.csv) · [058](results_fit_windows_S01_058.csv) · [059](results_fit_windows_S01_059.csv) · [060](results_fit_windows_S01_060.csv)

[061](results_fit_windows_S01_061.csv) · [062](results_fit_windows_S01_062.csv) · [063](results_fit_windows_S01_063.csv) · [064](results_fit_windows_S01_064.csv) · [065](results_fit_windows_S01_065.csv) · [066](results_fit_windows_S01_066.csv) · [067](results_fit_windows_S01_067.csv) · [068](results_fit_windows_S01_068.csv) · [069](results_fit_windows_S01_069.csv) · [070](results_fit_windows_S01_070.csv) · [071](results_fit_windows_S01_071.csv) · [072](results_fit_windows_S01_072.csv) · [073](results_fit_windows_S01_073.csv) · [074](results_fit_windows_S01_074.csv) · [075](results_fit_windows_S01_075.csv)

[076](results_fit_windows_S01_076.csv)

### [results/fit/windows_X04.csv.gz](../results/fit/windows_X04.csv.gz)

219,908 行 · 113 片

[001](results_fit_windows_X04_001.csv) · [002](results_fit_windows_X04_002.csv) · [003](results_fit_windows_X04_003.csv) · [004](results_fit_windows_X04_004.csv) · [005](results_fit_windows_X04_005.csv) · [006](results_fit_windows_X04_006.csv) · [007](results_fit_windows_X04_007.csv) · [008](results_fit_windows_X04_008.csv) · [009](results_fit_windows_X04_009.csv) · [010](results_fit_windows_X04_010.csv) · [011](results_fit_windows_X04_011.csv) · [012](results_fit_windows_X04_012.csv) · [013](results_fit_windows_X04_013.csv) · [014](results_fit_windows_X04_014.csv) · [015](results_fit_windows_X04_015.csv)

[016](results_fit_windows_X04_016.csv) · [017](results_fit_windows_X04_017.csv) · [018](results_fit_windows_X04_018.csv) · [019](results_fit_windows_X04_019.csv) · [020](results_fit_windows_X04_020.csv) · [021](results_fit_windows_X04_021.csv) · [022](results_fit_windows_X04_022.csv) · [023](results_fit_windows_X04_023.csv) · [024](results_fit_windows_X04_024.csv) · [025](results_fit_windows_X04_025.csv) · [026](results_fit_windows_X04_026.csv) · [027](results_fit_windows_X04_027.csv) · [028](results_fit_windows_X04_028.csv) · [029](results_fit_windows_X04_029.csv) · [030](results_fit_windows_X04_030.csv)

[031](results_fit_windows_X04_031.csv) · [032](results_fit_windows_X04_032.csv) · [033](results_fit_windows_X04_033.csv) · [034](results_fit_windows_X04_034.csv) · [035](results_fit_windows_X04_035.csv) · [036](results_fit_windows_X04_036.csv) · [037](results_fit_windows_X04_037.csv) · [038](results_fit_windows_X04_038.csv) · [039](results_fit_windows_X04_039.csv) · [040](results_fit_windows_X04_040.csv) · [041](results_fit_windows_X04_041.csv) · [042](results_fit_windows_X04_042.csv) · [043](results_fit_windows_X04_043.csv) · [044](results_fit_windows_X04_044.csv) · [045](results_fit_windows_X04_045.csv)

[046](results_fit_windows_X04_046.csv) · [047](results_fit_windows_X04_047.csv) · [048](results_fit_windows_X04_048.csv) · [049](results_fit_windows_X04_049.csv) · [050](results_fit_windows_X04_050.csv) · [051](results_fit_windows_X04_051.csv) · [052](results_fit_windows_X04_052.csv) · [053](results_fit_windows_X04_053.csv) · [054](results_fit_windows_X04_054.csv) · [055](results_fit_windows_X04_055.csv) · [056](results_fit_windows_X04_056.csv) · [057](results_fit_windows_X04_057.csv) · [058](results_fit_windows_X04_058.csv) · [059](results_fit_windows_X04_059.csv) · [060](results_fit_windows_X04_060.csv)

[061](results_fit_windows_X04_061.csv) · [062](results_fit_windows_X04_062.csv) · [063](results_fit_windows_X04_063.csv) · [064](results_fit_windows_X04_064.csv) · [065](results_fit_windows_X04_065.csv) · [066](results_fit_windows_X04_066.csv) · [067](results_fit_windows_X04_067.csv) · [068](results_fit_windows_X04_068.csv) · [069](results_fit_windows_X04_069.csv) · [070](results_fit_windows_X04_070.csv) · [071](results_fit_windows_X04_071.csv) · [072](results_fit_windows_X04_072.csv) · [073](results_fit_windows_X04_073.csv) · [074](results_fit_windows_X04_074.csv) · [075](results_fit_windows_X04_075.csv)

[076](results_fit_windows_X04_076.csv) · [077](results_fit_windows_X04_077.csv) · [078](results_fit_windows_X04_078.csv) · [079](results_fit_windows_X04_079.csv) · [080](results_fit_windows_X04_080.csv) · [081](results_fit_windows_X04_081.csv) · [082](results_fit_windows_X04_082.csv) · [083](results_fit_windows_X04_083.csv) · [084](results_fit_windows_X04_084.csv) · [085](results_fit_windows_X04_085.csv) · [086](results_fit_windows_X04_086.csv) · [087](results_fit_windows_X04_087.csv) · [088](results_fit_windows_X04_088.csv) · [089](results_fit_windows_X04_089.csv) · [090](results_fit_windows_X04_090.csv)

[091](results_fit_windows_X04_091.csv) · [092](results_fit_windows_X04_092.csv) · [093](results_fit_windows_X04_093.csv) · [094](results_fit_windows_X04_094.csv) · [095](results_fit_windows_X04_095.csv) · [096](results_fit_windows_X04_096.csv) · [097](results_fit_windows_X04_097.csv) · [098](results_fit_windows_X04_098.csv) · [099](results_fit_windows_X04_099.csv) · [100](results_fit_windows_X04_100.csv) · [101](results_fit_windows_X04_101.csv) · [102](results_fit_windows_X04_102.csv) · [103](results_fit_windows_X04_103.csv) · [104](results_fit_windows_X04_104.csv) · [105](results_fit_windows_X04_105.csv)

[106](results_fit_windows_X04_106.csv) · [107](results_fit_windows_X04_107.csv) · [108](results_fit_windows_X04_108.csv) · [109](results_fit_windows_X04_109.csv) · [110](results_fit_windows_X04_110.csv) · [111](results_fit_windows_X04_111.csv) · [112](results_fit_windows_X04_112.csv) · [113](results_fit_windows_X04_113.csv)

### [results/mechanism/adjacent.csv](../results/mechanism/adjacent.csv)

9,577 行 · 5 片

[001](results_mechanism_adjacent_001.csv) · [002](results_mechanism_adjacent_002.csv) · [003](results_mechanism_adjacent_003.csv) · [004](results_mechanism_adjacent_004.csv) · [005](results_mechanism_adjacent_005.csv)

### [results/plan/B0_365d_3600.csv](../results/plan/B0_365d_3600.csv)

8,760 行 · 5 片

[001](results_plan_B0_365d_3600_001.csv) · [002](results_plan_B0_365d_3600_002.csv) · [003](results_plan_B0_365d_3600_003.csv) · [004](results_plan_B0_365d_3600_004.csv) · [005](results_plan_B0_365d_3600_005.csv)

### [results/plan/B0_365d_900.csv](../results/plan/B0_365d_900.csv)

35,040 行 · 18 片

[001](results_plan_B0_365d_900_001.csv) · [002](results_plan_B0_365d_900_002.csv) · [003](results_plan_B0_365d_900_003.csv) · [004](results_plan_B0_365d_900_004.csv) · [005](results_plan_B0_365d_900_005.csv) · [006](results_plan_B0_365d_900_006.csv) · [007](results_plan_B0_365d_900_007.csv) · [008](results_plan_B0_365d_900_008.csv) · [009](results_plan_B0_365d_900_009.csv) · [010](results_plan_B0_365d_900_010.csv) · [011](results_plan_B0_365d_900_011.csv) · [012](results_plan_B0_365d_900_012.csv) · [013](results_plan_B0_365d_900_013.csv) · [014](results_plan_B0_365d_900_014.csv) · [015](results_plan_B0_365d_900_015.csv)

[016](results_plan_B0_365d_900_016.csv) · [017](results_plan_B0_365d_900_017.csv) · [018](results_plan_B0_365d_900_018.csv)

### [results/plan/B1_365d_3600.csv](../results/plan/B1_365d_3600.csv)

8,760 行 · 5 片

[001](results_plan_B1_365d_3600_001.csv) · [002](results_plan_B1_365d_3600_002.csv) · [003](results_plan_B1_365d_3600_003.csv) · [004](results_plan_B1_365d_3600_004.csv) · [005](results_plan_B1_365d_3600_005.csv)

### [results/plan/B1_365d_900.csv](../results/plan/B1_365d_900.csv)

35,040 行 · 18 片

[001](results_plan_B1_365d_900_001.csv) · [002](results_plan_B1_365d_900_002.csv) · [003](results_plan_B1_365d_900_003.csv) · [004](results_plan_B1_365d_900_004.csv) · [005](results_plan_B1_365d_900_005.csv) · [006](results_plan_B1_365d_900_006.csv) · [007](results_plan_B1_365d_900_007.csv) · [008](results_plan_B1_365d_900_008.csv) · [009](results_plan_B1_365d_900_009.csv) · [010](results_plan_B1_365d_900_010.csv) · [011](results_plan_B1_365d_900_011.csv) · [012](results_plan_B1_365d_900_012.csv) · [013](results_plan_B1_365d_900_013.csv) · [014](results_plan_B1_365d_900_014.csv) · [015](results_plan_B1_365d_900_015.csv)

[016](results_plan_B1_365d_900_016.csv) · [017](results_plan_B1_365d_900_017.csv) · [018](results_plan_B1_365d_900_018.csv)

### [results/plan/curves.csv](../results/plan/curves.csv)

93,165 行 · 59 片

[001](results_plan_curves_001.csv) · [002](results_plan_curves_002.csv) · [003](results_plan_curves_003.csv) · [004](results_plan_curves_004.csv) · [005](results_plan_curves_005.csv) · [006](results_plan_curves_006.csv) · [007](results_plan_curves_007.csv) · [008](results_plan_curves_008.csv) · [009](results_plan_curves_009.csv) · [010](results_plan_curves_010.csv) · [011](results_plan_curves_011.csv) · [012](results_plan_curves_012.csv) · [013](results_plan_curves_013.csv) · [014](results_plan_curves_014.csv) · [015](results_plan_curves_015.csv)

[016](results_plan_curves_016.csv) · [017](results_plan_curves_017.csv) · [018](results_plan_curves_018.csv) · [019](results_plan_curves_019.csv) · [020](results_plan_curves_020.csv) · [021](results_plan_curves_021.csv) · [022](results_plan_curves_022.csv) · [023](results_plan_curves_023.csv) · [024](results_plan_curves_024.csv) · [025](results_plan_curves_025.csv) · [026](results_plan_curves_026.csv) · [027](results_plan_curves_027.csv) · [028](results_plan_curves_028.csv) · [029](results_plan_curves_029.csv) · [030](results_plan_curves_030.csv)

[031](results_plan_curves_031.csv) · [032](results_plan_curves_032.csv) · [033](results_plan_curves_033.csv) · [034](results_plan_curves_034.csv) · [035](results_plan_curves_035.csv) · [036](results_plan_curves_036.csv) · [037](results_plan_curves_037.csv) · [038](results_plan_curves_038.csv) · [039](results_plan_curves_039.csv) · [040](results_plan_curves_040.csv) · [041](results_plan_curves_041.csv) · [042](results_plan_curves_042.csv) · [043](results_plan_curves_043.csv) · [044](results_plan_curves_044.csv) · [045](results_plan_curves_045.csv)

[046](results_plan_curves_046.csv) · [047](results_plan_curves_047.csv) · [048](results_plan_curves_048.csv) · [049](results_plan_curves_049.csv) · [050](results_plan_curves_050.csv) · [051](results_plan_curves_051.csv) · [052](results_plan_curves_052.csv) · [053](results_plan_curves_053.csv) · [054](results_plan_curves_054.csv) · [055](results_plan_curves_055.csv) · [056](results_plan_curves_056.csv) · [057](results_plan_curves_057.csv) · [058](results_plan_curves_058.csv) · [059](results_plan_curves_059.csv)

### [results/plan/events.csv](../results/plan/events.csv)

9,957 行 · 5 片

[001](results_plan_events_001.csv) · [002](results_plan_events_002.csv) · [003](results_plan_events_003.csv) · [004](results_plan_events_004.csv) · [005](results_plan_events_005.csv)

### [results/predictions.csv](../results/predictions.csv)

12,312 行 · 11 片

[001](results_predictions_001.csv) · [002](results_predictions_002.csv) · [003](results_predictions_003.csv) · [004](results_predictions_004.csv) · [005](results_predictions_005.csv) · [006](results_predictions_006.csv) · [007](results_predictions_007.csv) · [008](results_predictions_008.csv) · [009](results_predictions_009.csv) · [010](results_predictions_010.csv) · [011](results_predictions_011.csv)

### [results/scores.csv](../results/scores.csv)

110,808 行 · 100 片

[001](results_scores_001.csv) · [002](results_scores_002.csv) · [003](results_scores_003.csv) · [004](results_scores_004.csv) · [005](results_scores_005.csv) · [006](results_scores_006.csv) · [007](results_scores_007.csv) · [008](results_scores_008.csv) · [009](results_scores_009.csv) · [010](results_scores_010.csv) · [011](results_scores_011.csv) · [012](results_scores_012.csv) · [013](results_scores_013.csv) · [014](results_scores_014.csv) · [015](results_scores_015.csv)

[016](results_scores_016.csv) · [017](results_scores_017.csv) · [018](results_scores_018.csv) · [019](results_scores_019.csv) · [020](results_scores_020.csv) · [021](results_scores_021.csv) · [022](results_scores_022.csv) · [023](results_scores_023.csv) · [024](results_scores_024.csv) · [025](results_scores_025.csv) · [026](results_scores_026.csv) · [027](results_scores_027.csv) · [028](results_scores_028.csv) · [029](results_scores_029.csv) · [030](results_scores_030.csv)

[031](results_scores_031.csv) · [032](results_scores_032.csv) · [033](results_scores_033.csv) · [034](results_scores_034.csv) · [035](results_scores_035.csv) · [036](results_scores_036.csv) · [037](results_scores_037.csv) · [038](results_scores_038.csv) · [039](results_scores_039.csv) · [040](results_scores_040.csv) · [041](results_scores_041.csv) · [042](results_scores_042.csv) · [043](results_scores_043.csv) · [044](results_scores_044.csv) · [045](results_scores_045.csv)

[046](results_scores_046.csv) · [047](results_scores_047.csv) · [048](results_scores_048.csv) · [049](results_scores_049.csv) · [050](results_scores_050.csv) · [051](results_scores_051.csv) · [052](results_scores_052.csv) · [053](results_scores_053.csv) · [054](results_scores_054.csv) · [055](results_scores_055.csv) · [056](results_scores_056.csv) · [057](results_scores_057.csv) · [058](results_scores_058.csv) · [059](results_scores_059.csv) · [060](results_scores_060.csv)

[061](results_scores_061.csv) · [062](results_scores_062.csv) · [063](results_scores_063.csv) · [064](results_scores_064.csv) · [065](results_scores_065.csv) · [066](results_scores_066.csv) · [067](results_scores_067.csv) · [068](results_scores_068.csv) · [069](results_scores_069.csv) · [070](results_scores_070.csv) · [071](results_scores_071.csv) · [072](results_scores_072.csv) · [073](results_scores_073.csv) · [074](results_scores_074.csv) · [075](results_scores_075.csv)

[076](results_scores_076.csv) · [077](results_scores_077.csv) · [078](results_scores_078.csv) · [079](results_scores_079.csv) · [080](results_scores_080.csv) · [081](results_scores_081.csv) · [082](results_scores_082.csv) · [083](results_scores_083.csv) · [084](results_scores_084.csv) · [085](results_scores_085.csv) · [086](results_scores_086.csv) · [087](results_scores_087.csv) · [088](results_scores_088.csv) · [089](results_scores_089.csv) · [090](results_scores_090.csv)

[091](results_scores_091.csv) · [092](results_scores_092.csv) · [093](results_scores_093.csv) · [094](results_scores_094.csv) · [095](results_scores_095.csv) · [096](results_scores_096.csv) · [097](results_scores_097.csv) · [098](results_scores_098.csv) · [099](results_scores_099.csv) · [100](results_scores_100.csv)

### [results/shape/comparisons.csv](../results/shape/comparisons.csv)

3,314 行 · 2 片

[001](results_shape_comparisons_001.csv) · [002](results_shape_comparisons_002.csv)

### [results/shape/cycles.csv](../results/shape/cycles.csv)

9,390 行 · 5 片

[001](results_shape_cycles_001.csv) · [002](results_shape_cycles_002.csv) · [003](results_shape_cycles_003.csv) · [004](results_shape_cycles_004.csv) · [005](results_shape_cycles_005.csv)

### [results/shape/intervals.csv](../results/shape/intervals.csv)

16,633 行 · 9 片

[001](results_shape_intervals_001.csv) · [002](results_shape_intervals_002.csv) · [003](results_shape_intervals_003.csv) · [004](results_shape_intervals_004.csv) · [005](results_shape_intervals_005.csv) · [006](results_shape_intervals_006.csv) · [007](results_shape_intervals_007.csv) · [008](results_shape_intervals_008.csv) · [009](results_shape_intervals_009.csv)

### [results/shape/overlay.csv](../results/shape/overlay.csv)

19,302 行 · 10 片

[001](results_shape_overlay_001.csv) · [002](results_shape_overlay_002.csv) · [003](results_shape_overlay_003.csv) · [004](results_shape_overlay_004.csv) · [005](results_shape_overlay_005.csv) · [006](results_shape_overlay_006.csv) · [007](results_shape_overlay_007.csv) · [008](results_shape_overlay_008.csv) · [009](results_shape_overlay_009.csv) · [010](results_shape_overlay_010.csv)

### [results/shape/scores.csv](../results/shape/scores.csv)

22,729 行 · 21 片

[001](results_shape_scores_001.csv) · [002](results_shape_scores_002.csv) · [003](results_shape_scores_003.csv) · [004](results_shape_scores_004.csv) · [005](results_shape_scores_005.csv) · [006](results_shape_scores_006.csv) · [007](results_shape_scores_007.csv) · [008](results_shape_scores_008.csv) · [009](results_shape_scores_009.csv) · [010](results_shape_scores_010.csv) · [011](results_shape_scores_011.csv) · [012](results_shape_scores_012.csv) · [013](results_shape_scores_013.csv) · [014](results_shape_scores_014.csv) · [015](results_shape_scores_015.csv)

[016](results_shape_scores_016.csv) · [017](results_shape_scores_017.csv) · [018](results_shape_scores_018.csv) · [019](results_shape_scores_019.csv) · [020](results_shape_scores_020.csv) · [021](results_shape_scores_021.csv)

### [results/shape/windows.csv](../results/shape/windows.csv)

22,874 行 · 15 片

[001](results_shape_windows_001.csv) · [002](results_shape_windows_002.csv) · [003](results_shape_windows_003.csv) · [004](results_shape_windows_004.csv) · [005](results_shape_windows_005.csv) · [006](results_shape_windows_006.csv) · [007](results_shape_windows_007.csv) · [008](results_shape_windows_008.csv) · [009](results_shape_windows_009.csv) · [010](results_shape_windows_010.csv) · [011](results_shape_windows_011.csv) · [012](results_shape_windows_012.csv) · [013](results_shape_windows_013.csv) · [014](results_shape_windows_014.csv) · [015](results_shape_windows_015.csv)

### [results/transfer/duration.csv](../results/transfer/duration.csv)

13,600 行 · 7 片

[001](results_transfer_duration_001.csv) · [002](results_transfer_duration_002.csv) · [003](results_transfer_duration_003.csv) · [004](results_transfer_duration_004.csv) · [005](results_transfer_duration_005.csv) · [006](results_transfer_duration_006.csv) · [007](results_transfer_duration_007.csv)

### [results/transfer/scores.csv](../results/transfer/scores.csv)

3,768 行 · 4 片

[001](results_transfer_scores_001.csv) · [002](results_transfer_scores_002.csv) · [003](results_transfer_scores_003.csv) · [004](results_transfer_scores_004.csv)

### [results/transfer/templates.csv](../results/transfer/templates.csv)

44,020 行 · 23 片

[001](results_transfer_templates_001.csv) · [002](results_transfer_templates_002.csv) · [003](results_transfer_templates_003.csv) · [004](results_transfer_templates_004.csv) · [005](results_transfer_templates_005.csv) · [006](results_transfer_templates_006.csv) · [007](results_transfer_templates_007.csv) · [008](results_transfer_templates_008.csv) · [009](results_transfer_templates_009.csv) · [010](results_transfer_templates_010.csv) · [011](results_transfer_templates_011.csv) · [012](results_transfer_templates_012.csv) · [013](results_transfer_templates_013.csv) · [014](results_transfer_templates_014.csv) · [015](results_transfer_templates_015.csv)

[016](results_transfer_templates_016.csv) · [017](results_transfer_templates_017.csv) · [018](results_transfer_templates_018.csv) · [019](results_transfer_templates_019.csv) · [020](results_transfer_templates_020.csv) · [021](results_transfer_templates_021.csv) · [022](results_transfer_templates_022.csv) · [023](results_transfer_templates_023.csv)

### [results/windows.csv](../results/windows.csv)

21,660 行 · 12 片

[001](results_windows_001.csv) · [002](results_windows_002.csv) · [003](results_windows_003.csv) · [004](results_windows_004.csv) · [005](results_windows_005.csv) · [006](results_windows_006.csv) · [007](results_windows_007.csv) · [008](results_windows_008.csv) · [009](results_windows_009.csv) · [010](results_windows_010.csv) · [011](results_windows_011.csv) · [012](results_windows_012.csv)
