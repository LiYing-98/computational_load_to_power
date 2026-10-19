# Actual Development workbook visual inspection log

2026-10-18; authored scoped PNGs opened with the image viewer. This is a record of actual reviewed ranges, not an automatic PASS from file existence and not a claim that every saved cell was visually read. Complete numeric/text cell comparisons are separate independent OOXML checks.

## Reviewed batches

1. `05_development/development_results.xlsx`: all9scoped previews actually opened: five sheet entries plus all_experiments I1:P10, feature_increment I1:T10, target_comparison G1:R10 and gpu_count_slices I1:U10. Headers dark/high contrast; metric values, signed deltas and percentile bounds readable. Pair sign explicitly visible (B-A / negative improves). Rows/models supports distinguishable. Evidence index points to eight separate full-evidence books. Long JSON model-ID lists in GPU slice preview partly clip vertically; full text remains in the canonicalCSV and cell (use formula bar/expand row). Cosmetic, no missing canonical value or numeric concealment. No scientific correction needed.
2. `05_development/reports/dummy_mean_evidence.xlsx`: all6scoped previews actually opened: experiments, oof_predictions, inner_cv_results, outer_fold_metrics entry ranges; OOF J1:U10 and inner J1:U10. Run keys and model IDs readable; first P0001 measured511.2587/predicted2221.8626/positive residual1710.6039 appear consistently; this is a baseline, not a model error to repair. Inner reports show candidatec00, explicit training/validation counts and no failure; long model lists wrap without numeric overlap. Outer MAE/RMSE/bias-related columns align. Integer trailing decimalpoint is a display-only minor.
3. `05_development/reports/ridge_evidence.xlsx`: all6scoped previews actually opened, same six categories as Dummy. First OOF row measured511.2587/predicted948.7904/residual437.5317 and candidatec04; saved selected parameter hash readable. Inner alpha parameter and group/sample counts visible, no blank metric column or shifted header. Outer fold metrics legible. Long lineage/model membership remains diagnostic evidence, not an input predictor.

4. `05_development/reports/elastic_net_evidence.xlsx`: all6scoped previews actually opened. Eight main/target entry rows and fullsupport identifiers readable; OOF first measured511.2587/predicted927.2593/residual416.0006, candidatec00. Inner alpha/l1_ratio JSON wraps; inner total vs perGPU MAE and explicit group counts legible. Outerfold metrics align with headers. No new material display defect.

## Coverage complete

All57scoped previews from9workbooks actually opened and inspected. All37worksheet entries plus20critical metric/CI/prediction ranges covered. Full saved-cell comparison independently verified1193691cells. Visual coverage is bounded as stated above, not everycell.

5. `05_development/reports/random_forest_evidence.xlsx`: all6scoped previews actually opened. Parameter JSON (max_depth/max_features/min_samples/600trees), inner fold numbers, counts and total/perGPU errors legible. OOF first measured511.2587/predicted751.2187/residual239.9600, candidatec03; both positive and negative residuals visible. Main/support entry and outerfold metrics readable. No material new issue.

6. `05_development/reports/extra_trees_evidence.xlsx`: all6scoped previews actually opened. OOF first measured511.2587/predicted752.4877/residual241.2290, candidatec07; negative residuals retained. Inner hyperparameter JSON/counts/metrics and outerfold metrics readable. No blank/shifted metric, no new material issue.

7. `05_development/reports/hist_gradient_boosting_evidence.xlsx`: all6scoped previews actually opened. Long algorithm identifiers wrap into multiple lines without hiding metrics. OOF first measured511.2587/predicted738.2584/residual226.9997, candidatec02; inner parameter JSON, counts and error columns align; outerfold metric entry readable. No new material defect.

8. `05_development/reports/xgboost_evidence.xlsx`: all6scoped previews actually opened. First OOF measured511.2587/predicted684.4909/residual173.2322, candidatec06; source run/model identities readable. Inner candidate parameter JSON and group counts visible; total vsperGPU units distinguishable. Outerfold MAE/RMSE/R2/MdAPE readable; no new material issue.

9. `05_development/reports/catboost_evidence.xlsx`: all6scoped previews actually opened. First OOF measured511.2587/predicted751.0185/residual239.7598, candidatec00; subsequent negative residuals retained. Inner depth/iterations/l2/learning-rate/random-strength JSON wraps, metrics/counts/hashes align. All four sheet entries and both critical ranges legible; no new material issue.
