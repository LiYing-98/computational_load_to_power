# Training Step6 扩展研究 1　训练服务器剩余功率与规划门槛

**2026-12-27　·　completed_with_blockers　·　待科研审查**

30 kW 同时供给 10 个独立单机四卡扩散作业，按冻结分项扣减后，每台最多还容纳 **288.81 W**。这只是一条平均功率预算线。46 次 Kestrel 训练的父作业和节点名单已回连，但没有取得可用的整机进线记录或同区间累计量，不能给出可信的剩余功率默认值。

- [中文主报告](reports/main.md)　[打印版 PDF](reports/Training_step6_exp_1.pdf)　[本地排版阅读版](reports/main.html)　[离线试算页](reports/decision.html)
- [六项验收](audit/acceptance.csv)　[原始来源与版本](audit/sources.csv)　[时序及电量覆盖](results/coverage.csv)　[缺证与优先级](audit/gaps.md)
- [方案对照](results/models.csv)　[参数分级](results/parameters.csv)　[图件与数据](figures/index.csv)　[列名和单位](audit/columns.csv)
- [规划实例](results/plans.csv)　[接口与条件](reports/interface.md)　[复现与独立复算](reproducibility/README.md)　[文件摘要](reproducibility/files.csv)

## 不安装程序直接阅读

本地打开 `reports/main.html`。离线试算页 `reports/decision.html` 可单独使用，九个冻结部署档均已内嵌。改变并发作业数、节点预算和误差上界可查看台数门槛、每台偏差 1 W 的影响与整机误差分配。页面不会联网、保存输入或签发参数。报告中的相对链接需要保留目录结构。

## 最短单机示例

从本目录执行，使用 Python 3.12。应用入口只需要标准库与当前仓库指定的六个冻结文件。若外部另备固定输入树，设置 `EX1_FIXED` 指向包含 `Training` 的根目录。默认使用本仓库相对位置。只读核验文件内容，不在历史阶段写缓存。

```powershell
python -B prototype/run.py plans/requests/SD.json
```

这是[单机四卡扩散请求](plans/requests/SD.json)。在 900 秒占用下，[返回](plans/responses/SD.json)的 `known_kW` 约 2.711192、`known_kWh` 约 0.677798，`unknown_node_h` 为 0.25，`full_kW` 为 null。`partial` 表示缺完整整机值。只有机型和占用台数时，可直接从标准输入查询。

```powershell
'{"platform":"Kestrel_EPYC9554x2_H100x4","hosts":10}' | python -B prototype/run.py -
python -B prototype/run.py plans/requests/LoRA.json
python -B prototype/run.py plans/requests/transition.json
python -B prototype/run.py plans/requests/case10.json
```

`case10` 逐个展示电源载荷情景，不能把场景输出作为实际负荷。无法匹配的机型、非完整部署、部分卡、仅报训练量、重叠的能量或设备边界都必须看 `missing` 或 `reasons`。没有外部日程或适用速率时不推算工期。原 S01 不接收外部功率输入。

## 核验与范围

[复现说明](reproducibility/README.md)区分轻量校验、首次回执复核、完整档案复跑。已有验收文件不作为下一次调用的写入目标。按[预案](audit/protocol.md)范围，完成了 12 项历史回归、15 道正式合成题、94 组变体及 9 组独立复算。调度身份恢复不能取代物理电表。T04 与 T05 的外部证据不足，联合验证暂不具备条件。

以用户指定的 `Training/step6/exp_1/` 为唯一正式成果目录。历史版本保持只读，未连接生产入口，未执行新训练、推理或现场采集。只使用已授权历史资料和公开来源。[署名与许可](audit/NOTICE.md)沿用项目要求。
