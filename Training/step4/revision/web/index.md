# 网页审查用数据目录

[审查入口](../GITHUB_REVIEW_GUIDE.md) · [主报告](../reports/main.md) · [摘表筛选条件](extracts.csv) · [分片逐件校验](parts.csv)

## 核心摘表

摘表只筛选行，保留原表的全部列及数值。与原表、分片重复，不要叠加。

|研究问题|摘表|行数|完整表|
|---|---|---:|---|
|换批例的 25 个未知分钟|[r01_reserve.csv](r01_reserve.csv)|25|[原表](../results/r01/reserve.csv)|
|先结束 11 次的分段误差与代表|[r02_prior.csv](r02_prior.csv)|11|[原表](../results/r02_jobs.csv)|
|扩散三种评价范围与三种权重|[r02_cohorts.csv](r02_cohorts.csv)|27|[原表](../results/r02/summary.csv)|
|LoRA 与 QLoRA 的 38 对实测|[r03_pairs.csv](r03_pairs.csv)|38|[原表](../results/r03_pairs.csv)|
|88 份微调的分类预测|[r03_peft.csv](r03_peft.csv)|88|[原表](../results/r03_method.csv)|
|相同 88 份再排除同名模型|[r03_holdout.csv](r03_holdout.csv)|88|[原表](../results/r03_method.csv)|
|B3 逐作业误差和实际参照|[r04_b3.csv](r04_b3.csv)|122|[原表](../results/r04_errors.csv)|
|实际收窄历史池的作业|[r04_save.csv](r04_save.csv)|58|[原表](../results/r04_save.csv)|
|两次大偏差的字段路径|[r04_cases.csv](r04_cases.csv)|28|[原表](../results/r04_fields.csv)|
|两套日历的刻钟与小时合计|[r05_annual.csv](r05_annual.csv)|4|[原表](../results/r01/annual.csv)|
|直接可调用方案|[r05_callable.csv](r05_callable.csv)|22|[原表](../registry/models.csv)|

## 完整大表分片

每片重复原表头，最多 2,000 条数据行、410,000 字节。按片号顺序衔接。行号从首条数据起算。下载原表即可取得同样的记录。网页预览受限时按分片打开 Raw。

|完整 CSV|数据行|分片链接|
|---|---:|---|
|[audit/isolation.csv](../audit/isolation.csv)|1,320|[01](parts/t01_001.csv) [02](parts/t01_002.csv) [03](parts/t01_003.csv)|
|[audit/r02_rechecks.csv](../audit/r02_rechecks.csv)|2,058|[01](parts/t02_001.csv) [02](parts/t02_002.csv)|
|[audit/r03_isolation.csv](../audit/r03_isolation.csv)|976|[01](parts/t03_001.csv) [02](parts/t03_002.csv)|
|[audit/rechecks.csv](../audit/rechecks.csv)|2,559|[01](parts/t04_001.csv) [02](parts/t04_002.csv)|
|[results/comparisons.csv](../results/comparisons.csv)|1,956|[01](parts/t05_001.csv) [02](parts/t05_002.csv)|
|[results/r01/B0_365d_3600.csv](../results/r01/B0_365d_3600.csv)|8,760|[01](parts/t06_001.csv) [02](parts/t06_002.csv) [03](parts/t06_003.csv) [04](parts/t06_004.csv) [05](parts/t06_005.csv)|
|[results/r01/B0_365d_900.csv](../results/r01/B0_365d_900.csv)|35,040|[01](parts/t07_001.csv) [02](parts/t07_002.csv) [03](parts/t07_003.csv) [04](parts/t07_004.csv) [05](parts/t07_005.csv) [06](parts/t07_006.csv) [07](parts/t07_007.csv) [08](parts/t07_008.csv) [09](parts/t07_009.csv) [10](parts/t07_010.csv) [11](parts/t07_011.csv) [12](parts/t07_012.csv) [13](parts/t07_013.csv) [14](parts/t07_014.csv) [15](parts/t07_015.csv) [16](parts/t07_016.csv) [17](parts/t07_017.csv) [18](parts/t07_018.csv)|
|[results/r01/B1_365d_3600.csv](../results/r01/B1_365d_3600.csv)|8,760|[01](parts/t08_001.csv) [02](parts/t08_002.csv) [03](parts/t08_003.csv) [04](parts/t08_004.csv) [05](parts/t08_005.csv)|
|[results/r01/B1_365d_900.csv](../results/r01/B1_365d_900.csv)|35,040|[01](parts/t09_001.csv) [02](parts/t09_002.csv) [03](parts/t09_003.csv) [04](parts/t09_004.csv) [05](parts/t09_005.csv) [06](parts/t09_006.csv) [07](parts/t09_007.csv) [08](parts/t09_008.csv) [09](parts/t09_009.csv) [10](parts/t09_010.csv) [11](parts/t09_011.csv) [12](parts/t09_012.csv) [13](parts/t09_013.csv) [14](parts/t09_014.csv) [15](parts/t09_015.csv) [16](parts/t09_016.csv) [17](parts/t09_017.csv) [18](parts/t09_018.csv)|
|[results/r01/legacy/fixtures.csv](../results/r01/legacy/fixtures.csv)|6,430|[01](parts/t10_001.csv) [02](parts/t10_002.csv) [03](parts/t10_003.csv) [04](parts/t10_004.csv)|
|[results/r01/old_offgrid/pool_1.csv](../results/r01/old_offgrid/pool_1.csv)|3,600|[01](parts/t11_001.csv) [02](parts/t11_002.csv) [03](parts/t11_003.csv)|
|[results/r01_windows.csv](../results/r01_windows.csv)|14,490|[01](parts/t12_001.csv) [02](parts/t12_002.csv) [03](parts/t12_003.csv) [04](parts/t12_004.csv) [05](parts/t12_005.csv) [06](parts/t12_006.csv) [07](parts/t12_007.csv) [08](parts/t12_008.csv) [09](parts/t12_009.csv) [10](parts/t12_010.csv) [11](parts/t12_011.csv) [12](parts/t12_012.csv) [13](parts/t12_013.csv) [14](parts/t12_014.csv)|
|[results/r02/minutes.csv](../results/r02/minutes.csv)|5,538|[01](parts/t13_001.csv) [02](parts/t13_002.csv) [03](parts/t13_003.csv)|
|[results/r02_windows.csv](../results/r02_windows.csv)|1,443|[01](parts/t14_001.csv) [02](parts/t14_002.csv)|
|[results/r03/prediction_windows.csv](../results/r03/prediction_windows.csv)|7,744|[01](parts/t15_001.csv) [02](parts/t15_002.csv) [03](parts/t15_003.csv) [04](parts/t15_004.csv)|
|[results/r03/scores.csv](../results/r03/scores.csv)|976|[01](parts/t16_001.csv) [02](parts/t16_002.csv)|
|[results/r03/sealed.csv](../results/r03/sealed.csv)|976|[01](parts/t17_001.csv) [02](parts/t17_002.csv) [03](parts/t17_003.csv) [04](parts/t17_004.csv)|
|[results/r03/shared.csv](../results/r03/shared.csv)|970|[01](parts/t18_001.csv)|
|[results/r03_method.csv](../results/r03_method.csv)|732|[01](parts/t19_001.csv) [02](parts/t19_002.csv) [03](parts/t19_003.csv)|
|[results/r04_errors.csv](../results/r04_errors.csv)|732|[01](parts/t20_001.csv) [02](parts/t20_002.csv)|
|[results/r04_fields.csv](../results/r04_fields.csv)|4,026|[01](parts/t21_001.csv) [02](parts/t21_002.csv) [03](parts/t21_003.csv) [04](parts/t21_004.csv) [05](parts/t21_005.csv) [06](parts/t21_006.csv) [07](parts/t21_007.csv) [08](parts/t21_008.csv) [09](parts/t21_009.csv) [10](parts/t21_010.csv) [11](parts/t21_011.csv)|
|[results/r04_flow.csv](../results/r04_flow.csv)|4,026|[01](parts/t22_001.csv) [02](parts/t22_002.csv) [03](parts/t22_003.csv) [04](parts/t22_004.csv) [05](parts/t22_005.csv) [06](parts/t22_006.csv) [07](parts/t22_007.csv) [08](parts/t22_008.csv) [09](parts/t22_009.csv) [10](parts/t22_010.csv)|
|[results/r04_windows.csv](../results/r04_windows.csv)|5,088|[01](parts/t23_001.csv) [02](parts/t23_002.csv) [03](parts/t23_003.csv)|
