# Fixed Confirmatory procedure

Use six held-out concrete models in03_splits/confirmatory_models.json. Full stable565/27, Development449/21, Confirmatory116/6; mismatch stops modeling. Each level's actual C_L is determined by frozen feature eligibility; no assumption all levels cover116/6.

Lock six per-level candidates on their maximum D_L and five transition comparators on D_AB. Comparator algorithm/target is higher B's nonbaseline Development OOF optimum using the same tie rules. Both A and B final fits use identical D_AB, with independent original-pool three-fold grouped hyperparameter selection. Both are evaluated on C_AB. No algorithm switch inside an increment.

Complete all six final fits plus comparator fits, then generate all label-free Confirmatory predictions and freeze their hashes together, then evaluate targets in a separate step. No partial model-outcome feedback into remaining selection. Report overall/per-model/equal-model metrics, uncertainty, support, gaps and secondary paired results. Do not reselect, change support, remove errors or clip negatives. Genuine bugs require correction note and full affected-chain regeneration. Historically exposed means not a new blind test.
