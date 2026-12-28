# 输入、模型调用与输出表

## 一、接口与依赖

[基准快照](https://github.com/LiYing-98/computational_load_to_power/tree/3b94d5d093c862cdc8e8295f147050f0ae02b9fc) 为 2026 年 12 月 28 日可见的 main。所有下列路径相对仓库根。版本号及提交用于定位，不要求回退本地工作区。若有新版，先记录变化，优先用兼容的只读基准副本复算，在另一批对照本地新版。

| 模块 | 版本依据与读取位置 | 调用要点 |
|---|---|---|
| 在线推理 | `cluster/step1/`，45aa89f4。先读 README.md、live.md 和 report.md | 用 src.build 生成请求，再用 run.py batch 或 Grid 与 solve 计算。主批显式选 grid_snapshot，保存运行卡、非运行卡、CPU、Residual。可另对 frozen、artifact 做实调对照。 |
| 训练 | `Training/step7/revision/`，932dd7df。先读 reports/interface.md | 用修订版 prototype/run.py 及配套 parameters。op=series。检查返回的 status、reason、warning_codes、版本和主机覆盖，不能只看进程是否成功。 |
| 机外 IT | `External/IT/step1/`，v1.0.1，27ac6e1f | 使用根下 external.py、batch.py 与 data。明确选择 demo32。批量可用 batch.py 的 --input、--profile demo32、--out。重新读取导出行，核 shared_status 和 combined_it_status。 |
| 制冷 | `External/Cooling/step1/revision/`，v1.0.2，466652b3 | 读 API.md。用 cooling.batch.load_case(template="demo") 取得配置和时钟，替换 IT、气象输入。调用 connect.attach 或等效的修订版 simulate 与 windows，正常模式 A。 |
| 辅助 | `External/Auxiliary/step1/auxiliary.py`，v1.0.0，3b94d5d0 | point 或 series 输入 fixed_kW=4。series 每行只含 start、duration_s。输出 other_aux_kW。额外来源信息保存在调用层。 |
| 供配电 | `External/PSD/step1/psd.py`，v1.0.0，463e5e24 | psd.series 各行严格只含 start、duration_s、it_kW、cooling_kW、other_aux_kW。显式传两条效率或核对默认效率。 |

各目录含同名导入，优先隔离进程或显式控制导入。用 -B 避免写入上游缓存，工作目录、临时目录及输出路径分别配置。保留原有依赖，明确实际解释器及模型权限，不加载来源不明的权重。

## 二、数据与变换

- `data/provenance.csv` 记录输入来源和摘要。layout.json、demand.csv、profile_grid.csv、weather.csv 从基准快照原样取得。其余为本次人工输入。原配置的 cooling=unspecified 在联合层显式映射到单区 DX_DAY_V1，保留映射记录。
- `cases.csv` 给出七条物理情景。E1、E2 未安装的资源池对应结构性零。E3 是主算例，E4、E5L、E5H、E6 各自从 E3 变更。E7 事前固定值与同日匹配值只从 E3 生成，不能对 E3 结果再次加损耗。
- 推理服务只用原网格的有效点。对每个实例取一份 G_group_W。A、B 同为 P0010，C、D 同为 P0123，数量 80、30、60、120。固定非运行 GPU 合计 28 kW，C、R 按组汇总。其功率是本例参数。模型允许响应超过参考，不截断为 1。
- `train_base.json` 适用于 E2、E3、E5L、E5H，`train_shift.json` 适用于 E4，`train_r200.json` 适用于 E6。均为完整的 series 请求。建议用 Python subprocess.run 将 JSON 文件的原始 bytes 送至 stdin，--out 传全新目录。保存 stdout JSON 和导出。下例为参数列表，可在 Windows 用 pathlib 组合路径。

```python
cmd = [python, "-B", "-X", "utf8", str(training / "prototype" / "run.py"),
       "-", "--out", str(fresh_dir), "--case-id", case_id]
proc = subprocess.run(cmd, input=request_file.read_bytes(), capture_output=True, check=True)
payload = json.loads(proc.stdout.decode("utf-8"))
```

- 训练使用 GPU F、CPU C1、M0、cpu_domain=RAPL_top0+2_proxy，不给限功。按 hosts.csv 的 host、job、start_s、end_s、G_W、Cp_W、K_W、Rp_W、N_W 逐机积分，N_W 已为整机情景值。不可再乘 4，也不将作业级、主机级两份输出相加。
- 状态表用 (schedule,host,start_s,end_s) 对齐。active 必须能对应相同作业的在运主机。若原模型将同一部署拆成多段，按所有边界取交集。off 是人为指定的断电，只有作业外且与表一致的时段才按零处理。不要将 off 作为部署传入训练接口。保留原始的 UNASSIGNED_INVENTORY、scenario_inventory_kWh 空值等，输出联合层补充依据和独立的库存覆盖率。未分配、缺机、未知条件不能互换。
- 统一站点 planning_site，各情景系列名取 case_id。原始天气的 series=day，构造工作副本时将 IT、天气及 clock 的 series 一并调整，保留来源。只变更 E5 的 T_out_C，保留 solar_W_m2 和 synthetic_scenario。clock 包含 site、series、start、duration_s=86400、evidence。原始时标保留 UTC+08:00。
- 机外 IT 站点窗口需给 slot、start、duration_s、hosts、server_kW，核对 scope_id、spatial_level=site、boundary=AC_input 与给定情景。进入制冷前保持 IT 的有效状态与 external_formal=false。不可在调用机外模型前填入 shared_kW 或 it_kW。源数据若含 rack_group，禁止和 site 累加。
- 输入制冷前检查 IT 连续性。完整窗 cooling_kW 取 P_cool_kW，不能用 Q_cool_kW、P_pair_kW。附最低、最高、窗末室温及控制标志。入口已有损耗，保留 supply_loss_kW。CSV 转数值后再调 PSD，缺失传 None，duration_s 为正整数秒。
- 用内存对象或文件提供一套可替换的日程接口，记录默认值的来源。训练新增状态 idle 仅在明确给出整机空闲有功和来源时计入，并单列 idle_kW。遇到窗内事件按持续秒数积分，不把事件峰当作刻钟均值。固定情景全部对齐到刻钟。外部不对齐作业应按原事件驱动热过程再按窗汇总，若当前适配器仅接受刻钟，明确拒绝该扩展输入，单独完成任务书给定的 300 秒积分测试。

## 三、三张必交结果表

在每个 run 目录下写入 UTF-8 CSV，逗号分隔，带表头。以下字段为固定情景验收所需的最小集合，允许新增列。每批从输入重建，不共用上批结果缓存。无千分位，保留未舍入值，整数列写整数。start 和 peak_start 使用含秒与 +08:00 的 ISO 8601，slot 为 0 至 95。

### windows.csv

```csv
case_id,slot,start,duration_s,hosts,active_train_hosts,infer_gpu_kW,infer_cpu_kW,infer_residual_kW,infer_kW,train_gpu_kW,train_cp_kW,train_rp_kW,train_kW,server_kW,shared_kW,it_kW,T_out_C,solar_W_m2,T_end_C,cooling_kW,other_aux_kW,supply_loss_kW,center_kW,center_kWh,status
```

固定完整算例 672 行。主键 case_id、slot。hosts 为安装总台数，active_train_hosts 为在运训练台数。infer_gpu_kW 含运行和非运行卡。train_rp_kW 是全部在运训练机差额合计。T_end_C 是窗末室温。center_kWh 为当窗入口电量。完整人工情景 status=scenario，不能称为实测。另交逐窗证据表，列出机外分项、有效秒数、制冷状态、源版本和覆盖原因。

### daily.csv

```csv
case_id,valid_s,train_kWh,server_kWh,shared_kWh,it_kWh,cooling_kWh,other_aux_kWh,supply_loss_kWh,center_kWh,mean_kW,peak_kW,peak_start,min_kW,load_factor,pue
```

完整情景各 1 行。valid_s 为入口有效秒数，mean_kW、peak_kW、min_kW 均指入口。峰时填最早并列窗起点，另交所有并列峰窗清单。load_factor 和 pue 是无量纲比值，不乘 100。

### pue.csv

```csv
slot,start,it_kW,center_kW,fixed_kW,matched_kW
```

只取 E3 共 96 行。center_kW 为分项联合结果，fixed_kW = 1.30 × it_kW，matched_kW = (E3 入口日电量 / E3 IT 日电量) × it_kW。另交 E4、E5、E6、E7 的各项差异指标和解释，不把同日反算当作可事前获得的预测参数。
