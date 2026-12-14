# 节点接口与参考值

拟采用节点分解 P_node(t) = P_GPU(t) + b(H,S) + R(t)。这里只定义 CPU 的拒绝规则和描述查询。没有加载历史模型，也没有估算 R。不能把 CPU package 与其 core 子域相加，不能重复加入已由 GPU 覆盖的显存。CPU、DRAM 和整机输入需先核对功率端口。

[查阅接口](interface.py)的 describe(reference_id) 仅返回历史条件统计，prediction_W 为空。predict(cpu_sku, service_state) 对未知状态返回 unsupported，对未标定的正常活动状态返回 calibration_required；即使给出 8558，仍不向预测调用者输出功率。共享 CPU 按物理节点和区间只计一次。

[参考表](cpu_amplitude_reference.csv)中的 value_W 对代理为等权运行中位数，对 V-S 为五个配置均值的中位数。mean_W 是对应算术均值。p10_W 和 p90_W 是各自观察层级的经验分位数。n_hosts 只统计有作业映射的实际主机。reference_id 与组级 evidence_id 相同，按 [成员映射](reference_members.csv) 的 reference_id 展开为记录级 evidence_id，再连接判定表定位原件。n_runs 对论文汇总保持空白。相同条件不保证在其他机器上成立。
