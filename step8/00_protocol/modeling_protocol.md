# Modeling protocol — draft, not authorization to train

All six main levels L0/L0A/L1/L2/L3/L4 are equal research objects. Each has its own Development winner. Eight algorithms: DummyMean baseline (not eligible to win), Ridge, ElasticNet, RandomForest, ExtraTrees, HistGradientBoosting, XGBoost, CatBoost. Each nonbaseline has the same eight frozen candidates as the method source; no outcome-driven expansion.

Each algorithm has independent nested five-outer/three-inner model-ID GroupKFold. Median/indicator, categorical most-frequent/one-hot(ignore unknown), and linear scaling are training-fold-local. G-perGPU predictions are multiplied by row GPU count before pooled total-watt MAE selection. No mean-of-fold-MAE substitution. Inner evidence includes parameters, train/validation IDs, row counts, total MAE/RMSE, per-GPU MAE, warnings/failures and preprocessing-fit fingerprints.

Winner tie order: pooled restored-total MAE, RMSE, equal-model MAE, absolute signed bias, algorithm/target lexical order. Each adjacent feature transition is run on D_AB with identical rows/models/outer folds/algorithm/target. Delta is higher minus lower; negative means improvement. Paired model-cluster bootstrap:2000, seed20261015, row/equal-model 95%percentile. T/G comparisons likewise paired.

Task5 will aggregate source/split/contract/support/candidate/runtime/code hashes into the actual immutable prefit protocol. This draft alone is not the complete freeze.
