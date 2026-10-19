# Fixed training protocol

Independent5outer×3inner GroupKFold, group=concrete model_id. Every inner candidate compared by pooled restored-total-W MAE; ties RMSE/equal-modelMAE/absolute bias/candidateID. No hidden HGB early-stopping split. Backend threads1, parallel workers at most3. All original candidate parameters retained; no result-driven pool changes. Final grouped3fold tuning only after per-level/transition locks.
