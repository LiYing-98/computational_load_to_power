# Frozen metric definitions

All primary selection is pooled restored-total watts, never mean fold MAE and never per-GPU MAE. Residual is predicted minus observed. G-perGPU is restored by row N_GPU before scoring.

- mae_total_w=mean(abs(residual)); rmse_total_w=sqrt(mean(residual^2)).
- r2_total=1-SSE/sum((observed-mean(observed))^2); null for constant observations or fewer than2rows.
- mdape_pct=100*median(abs(residual)/abs(observed)); null if any observed zero, with reason, without dropping rows.
- smape_pct=mean(200*abs(residual)/(abs(observed)+abs(predicted))); zero-observed/zero-predicted term explicitly0.
- bias_total_w=mean(predicted-observed). Negative predictions retained; count separately.
- calibration: predicted=a*observed+b; a=cov-sum/observed centered-square sum, b=mean(predicted)-a*mean(observed). Null slope/intercept if constant observations or insufficient rows.
- per-GPU errors=residual/N_GPU, with MAE/RMSE/bias. This is normalized aggregate error, not independently measured card error.
- mae_model_equal_w=unweighted mean of each concrete model's row MAE. Per-GPU model-equal analogue also retained.
- n_rows/n_models always explicit. Undefined metrics JSONnull with structured reasons. No clipping, filtering on error or absent-value replacement with0.

Feature/target paired delta=MAE_higher_or_G - MAE_lower_or_T, negative indicates improvement. Model-cluster paired bootstrap2000, seed20261015, identical resampled model multiplicities for both sides,95%percentile, row/equal-model estimands separate. Small model counts and conditionality disclosed.
