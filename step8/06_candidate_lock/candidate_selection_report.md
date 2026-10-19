# Development-only candidate selection

No global Primary level. Fixed Confirmatory is historically exposed; no Confirmatory outcomes used for these locks.

|Level|Algorithm|Target|Dev rows/models|OOF MAE(W)|Tie reason|
|---|---|---|---|---|---|
|L0|XGBoost|G-perGPU|449/21|320.359|mae_total_w|
|L0A|CatBoost|G-perGPU|449/21|304.097|mae_total_w|
|L1|CatBoost|G-perGPU|449/21|213.862|mae_total_w|
|L2|RandomForest|G-perGPU|341/15|234.128|mae_total_w|
|L3|RandomForest|T-total|341/15|224.905|mae_total_w|
|L4|XGBoost|G-perGPU|271/12|246.849|mae_total_w|

Five B-optimal same-algorithm/same-target transition comparators:

- L0_to_L0A: CatBoost, G-perGPU; both train on D_e8e47a4514f6fc30, evaluate on C_2b9309629e90df68.
- L0A_to_L1: CatBoost, G-perGPU; both train on D_e8e47a4514f6fc30, evaluate on C_2b9309629e90df68.
- L1_to_L2: RandomForest, G-perGPU; both train on D_62534407d65413d5, evaluate on C_10ef066be4c4fe7c.
- L2_to_L3: RandomForest, T-total; both train on D_62534407d65413d5, evaluate on C_10ef066be4c4fe7c.
- L3_to_L4: XGBoost, G-perGPU; both train on D_74968e9ee15ad2a8, evaluate on C_a21a2d463b8ab4a9.
