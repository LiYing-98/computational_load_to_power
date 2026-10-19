# Targets

P_total = upstream y_gpu_avg_power_watts, the aggregate GPU-side stable-window energy/duration average, W. Preserve upstream values; do not redefine steady-state windows from timelines in this phase.

T-total y=P_total. G-perGPU y=P_total/N_GPU, with restored prediction P_hat_total=P_hat_perGPU*N_GPU. This is mean per GPU by normalization, not a measured individual GPU label. All model/hyperparameter selections use restored total-W pooled row MAE. Report per-GPU metrics additionally.

Residual/bias = prediction minus observation. Negative predictions retained and separately audited; undefined metrics are null with explicit reasons. Further precise formulas freeze inTask5 before formal fitting.
