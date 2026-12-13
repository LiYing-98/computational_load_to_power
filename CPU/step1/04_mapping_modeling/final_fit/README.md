# zone 0+2 代理映射复算（proxy_only）

从 CPU_step1 运行下列代码。仅限已确认属于同一 H100 记录批次及官方稳态窗口的实测 GPU 总功率。示例读取冻结预测首行并复算该行，仅读取已有参数，不进行拟合。

~~~python
from scripts import mapping as m
r = m.pd.read_parquet(m.FROZEN).iloc[0]
p = m.read_json(m.MODELS / 'final_fit' / f'{r.candidate}_proxy_only.json')
print(m.predict_proxy(p, P_GPU_W=r.P_GPU_W, num_gpus=r.num_gpus, gpu_model=r.gpu_model,
                      platform=m.PLATFORM, steady=True))
~~~

prediction_W 仅表示代理量。in_range 表示在该训练卡数量程内，extrapolation 为外推诊断值，unsupported_* 不返回数值。禁止把其他主机、待机或未知窗口强行指定为该批次。卡数用于所有方案的范围检查，仅 M4a、M4b 在公式中使用卡数。
