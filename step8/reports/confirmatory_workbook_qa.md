# Actual Confirmatory viewing QA — 2026-10-18

2workbooks/7sheets/32222savedcells independently matched canonical evaluation/prediction files. All18scoped previews actually opened with the image viewer: sixsummary sheet entries; six-level andall-request numericalmetrics/CIs; per-model anddescriptive-slice metrics; matched delta/CIs; full evaluatedprediction entry andmeasured/residual scopes; plus threeadditional read-only scopes for six-level modelcounts, equal-modelCIs and totalprediction-vs-measured columns. Source workbook hashes unchanged by previews. This is not a claim of visually reading every saved cell.

Actual observations: sixmain supports are116/6,116/6,116/6,107/5,107/5,34/2; L4's2models visibly retained. SixlevelrowMAEs296.4121,288.6030,221.6721,147.1463,127.5839,160.4697W match the canonicalCSV. Equal-modelMAEs450.0153,493.0212,377.4075,203.6320,169.5848,155.5896W are distinct and readable; row/equalmodel95%intervalbounds shown without shifting values. Fullall16request rows remain in workbook; comparator requests are not mistaken for additional mainlevels.

Matched fixed-comparator signs visible: L0→L0A+11.8092W; L0A→L1−66.9309W; L1→L2+6.0238W; L2→L3−13.9851W; L3→L4−222.9601W. Their intervals andsign convention (higherminuslower, negativeimproves) are displayed. These are not differences between independent mainwinner scores. Per-model IDs, rowcounts and GPU/task/architecture slice composition remain explicit.

Prediction spotcheck: P0010 has4GPUs, nativeG781.2336W/GPU, restoredtotal3124.9343W, measured3069.4798W, signedresidual55.4545W. P0016 has8GPUs, restored4782.7476W, measured5107.9146W andnegative residual−325.1668W. No clipping; header/column alignment and IDs readable. FullmembershipJSON remains saved; a verylongdescriptive-list at the croppedpreviewboundary may require Excelrowexpansion/canonicalCSV, same disclosedcosmeticminor asDevelopment.

Integertrailingdecimalpoint andknownnativepost-renderabort3221226505 retained/disclosed; exactsave receipt/fullcellmatch/PNGvalidation plusactualinspection required. No XLSX used for models/statistics. NumericalevaluationPASS andthisviewingPASS do not mean paper/Notebook/14gates/review/corePASS.
