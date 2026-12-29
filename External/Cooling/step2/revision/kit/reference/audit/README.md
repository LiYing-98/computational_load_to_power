# External_Cooling_step2 独立复算与补测

审查日为 2026-12-29。此包包含 8 个补测脚本、复算结果及核对摘要。它不含原仓库和续6附件，也不会更新模型。脚本从命令行接收路径，可在仓库外运行。当前输出是审查时的结果，包含用于暴露问题的反例。修正版本不应继续复现这些缺陷。

## 版本与证据范围

- 仓库 https://github.com/LiYing-98/computational_load_to_power
- C2 为 a2f236068bc496c98b8ca129c31bb4a0cbdc2e5f 的 External/Cooling/step2（cooling2/2.0.0）。
- C1 为 466652b3e2d18ebb42453099a380461c6457c90d 的 External/Cooling/step1/revision（v1.0.2）。
- JP 为 d6d05cc2a2bb8415f1a3cfd49d70b430d49e51c8 的 JointPower/step1/revision。读取 cases、results/batch_A 的 artifact、mixed、weather_gap 文件。原 crosscheck.py 所指的 results/run_01 在本次远程核查中未取到。建议把交叉检查所需路径做成可传入参数。
- 可选的 J72 为项目既有 JointPower_年度接口联调包_v1.0.zip，读取 fixtures/continuous_72h。缺少附件时可独立运行其余七项。
- 只验证合成情景、数值与接口。无现场实测、无站点性能承诺。本次未把制冷代码接入联合功率程序，未重算全年业务。

## 复算

本次使用 CPython 3.12.16。下列命令按 Bash 编写。先在包含本说明的目录中设置四个路径，路径按实际版本位置替换。Windows 可直接将引号内变量换成完整路径。为保留原始结果，输出重定向到新文件。每项单独启动 Python，避免同名模块混用。

```bash
C2="/path/to/External/Cooling/step2"
C1="/path/to/External/Cooling/step1/revision"
JP="/path/to/JointPower/step1/revision"
J72="/path/to/JointPower_年度接口联调包_v1.0.zip"
python -B -X utf8 annual_review.py "$C2" > annual_new.json
python -B -X utf8 chatter.py "$C2" > chatter_new.jsonl
python -B -X utf8 cold_limits.py "$C2" > cold_limits_new.jsonl
python -B -X utf8 edge_bridge.py "$C2" > bridge_new.jsonl
python -B -X utf8 review_controls.py "$C2" --annual > controls_new.json
python -B -X utf8 replay_dx.py "$C2" "$C1" > dx_new.jsonl
python -B -X utf8 replay_joint.py "$C2" "$JP" > joint_new.jsonl
python -B -X utf8 replay_72h.py "$C2" "$J72" > 72h_new.jsonl
```

## 如何解读结果

1. annual.json 由独立公式求解规定合成年。该脚本不导入制冷程序，核对两套逐时发布表及 14 组敏感性结果。仅在起点平衡、每小时负荷变化小于 5 秒爬坡限额、供冷足够的这个基准情景成立。年度交叉斜率保持选型轨迹不变。不能用这段简化计算替代动态模型。
2. chatter.jsonl 为交替温度试验。每分钟输入一次，共 60 个区间。450 kW 时在 17℃ 附近无切换。620 kW 时固定策略在 15.8±0.02℃ 出现 59 次。681.65 kW 时在 15±0.02℃ 出现唯一冷源交替。切换数均未计首次启动。
3. cold_limits.jsonl 检查自然冷却能力、低温边界及预冷。功率空值与停机零功率语义不同。
4. bridge.jsonl 的前七个结果依次返回初温、制冷电功率、净冷量、末温。可用上限传入直接入口和动作表有效，沿用旧气象表时静默丢失。初态需显式映射。最后一项给出另一个小时越带偏移 1,800 秒的反例。
5. controls.json 复算可用上限、控制步长和时标。--annual 另在临时目录构造恒温年，以最后一小时负荷突增触发第 2 个刻钟越带，核查真实生成的 hourly.csv 和 summary.json。省略该选项可快速测试，少最后两个字段。
6. dx.jsonl 检查禁用自然冷却时两种策略与上游三组控制的 96 个刻钟。joint.jsonl 为续6已发布分段 IT 回放，显式构造初态，先核查旧有效前缀再看延长时段。72h.jsonl 按旧样例训练起止边界重建输入，含跨日保存及持续低温的反事实对照。
7. replication.json 摘录仓库重跑记录。原始天气和同哈希 IT 对照两个策略各五张 CSV 的已发布 SHA-256，压缩表核对解压内容。Windows 与 Linux 文本换行、压缩元数据可有差异。仓库自带独立复核程序另用重新生成的驱动表运行，三角函数末位可能不同。跨日和跨月结果逐窗检验。仓库重建命令见对应版本 README.md 和 review/runs.md。程序自带验证与本包独立推算属于不同证据。
