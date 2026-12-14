# S03 · ML.ENERGY V3 的增量取证

本地 694 行仍锁定 fea6cb99d037d11f86f9c45a6991b9e5764f4529。H100 采集于 2025-11-18 至 22 日，B200 在 23 至 26 日。二者的计量覆盖与批次不可分。Step 1 的 373 次 H100 有效窗口中，274 次符合稳定筛选，99 次只留档。321 次 B200 没有可用 CPU 域，其中 291 次虽通过历史稳定筛选也不准入。

公开 [Hub 目录](https://huggingface.co/api/datasets/ml-energy/benchmark-v3) 已是 f4db020a045a92cc212199f889e57d55f9fa6391，记录 3,479 个文件名，卡片标注 Apache-2.0，访问有申请门槛。目录元数据可以匿名读取，固定版数据卡原件返回 401，未申请、未取受限内容。未把新版文件替换进旧表。文件名扫描和[公开字段](https://ml.energy/data/api/records/)未发现提供 powercap、CPU SKU、主机拓扑及旧 run 关联的直接清单。主分支 API 限流，master 公开说明可读。[V3 博客](https://ml.energy/blog/measurement/energy/diagnosing-inference-energy-consumption-with-the-mlenergy-leaderboard-v30/)讨论 CPU 预处理，不能确认这批文本实验的具体封装。

复核 [固定 benchmark](https://github.com/ml-energy/benchmark/blob/c1d6557fbf7c7c495749b0fcf649f71774eabde9/mlenergy/benchmark/llm/benchmark.py#L912-L929) 的请求进度窗口和整段窗口。Zeus 0.13.1 [RAPL 实现](https://github.com/ml-energy/zeus/blob/zeus-v0.13.1/zeus/device/cpu/rapl.py#L353-L376)按 powercap 编号枚举，另有守护进程后端。[能量监视器](https://github.com/ml-energy/zeus/blob/zeus-v0.13.1/zeus/monitor/energy.py#L297-L310)按可见设备序号存储。编号本身不能证明实际节点的父子拓扑。沿用 P-U，索引 0+2 只作窗口代理，1 和 DRAM 不加。并发上限不等于外部到达率。未重新扫描轻量头、时间线或训练模型。
