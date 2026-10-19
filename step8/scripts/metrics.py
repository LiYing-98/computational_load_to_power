"""Fixed row-weighted total-W metrics; undefined values remain explicit nulls."""
import numpy as np
import pandas as pd


def restore_total(prediction, num_gpus, target_strategy):
    prediction = np.asarray(prediction, dtype=float)
    counts = np.asarray(num_gpus, dtype=float)
    if prediction.shape != counts.shape or not np.isfinite(counts).all() or (counts <= 0).any() or (counts % 1).any():
        raise ValueError('invalid prediction/GPU-count shape or values')
    if target_strategy == 'G-perGPU':
        return prediction * counts
    if target_strategy == 'T-total':
        return prediction.copy()
    raise ValueError('unknown target representation')


def metrics_from_predictions(frame):
    required = ['model_id', 'y_true_total', 'y_pred_total', 'num_gpus']
    if frame.empty or frame[required].isna().any().any():
        raise ValueError('empty/missing prediction records')
    observed, predicted, counts = (frame[name].to_numpy(dtype=float) for name in required[1:])
    if not all(np.isfinite(a).all() for a in (observed, predicted, counts)) or (counts <= 0).any() or (counts % 1).any():
        raise ValueError('invalid prediction or GPU-count records')
    error = predicted - observed
    absolute = np.abs(error)
    per_gpu_error = error / counts
    variance = float(np.sum((observed - np.mean(observed)) ** 2))
    undefined = {}
    if variance == 0 or len(frame) < 2:
        r2 = slope = intercept = None
        for name in ('r2_total', 'calibration_slope', 'calibration_intercept'):
            undefined[name] = 'constant observed target or fewer than two rows'
    else:
        r2 = float(1 - np.sum(error ** 2) / variance)
        slope = float(np.sum((observed - np.mean(observed)) * (predicted - np.mean(predicted))) / variance)
        intercept = float(np.mean(predicted) - slope * np.mean(observed))
    if (observed == 0).any():
        mdape = None
        undefined['mdape_pct'] = 'at least one observed target is zero; no selective row removal'
    else:
        mdape = float(np.median(absolute / np.abs(observed)) * 100)
    denominator = np.abs(observed) + np.abs(predicted)
    # The zero-observed/zero-predicted term is defined to be zero, explicitly.
    smape = float(np.mean(np.divide(200 * absolute, denominator,
                                    out=np.zeros_like(absolute), where=denominator != 0)))
    model_errors = pd.DataFrame({'model': frame.model_id.to_numpy(), 'abs': absolute,
                                 'per_gpu_abs': np.abs(per_gpu_error)}).groupby('model', sort=True).mean()
    return dict(n_rows=len(frame), n_models=frame.model_id.nunique(),
                mae_total_w=float(np.mean(absolute)), rmse_total_w=float(np.sqrt(np.mean(error ** 2))),
                r2_total=r2, mdape_pct=mdape, smape_pct=smape, bias_total_w=float(np.mean(error)),
                calibration_slope=slope, calibration_intercept=intercept,
                mae_model_equal_w=float(model_errors['abs'].mean()),
                mae_per_gpu_w=float(np.mean(np.abs(per_gpu_error))),
                rmse_per_gpu_w=float(np.sqrt(np.mean(per_gpu_error ** 2))),
                bias_per_gpu_w=float(np.mean(per_gpu_error)),
                mae_per_gpu_model_equal_w=float(model_errors['per_gpu_abs'].mean()),
                negative_prediction_count=int(np.sum(predicted < 0)), undefined_reasons=undefined)
