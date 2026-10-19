# Step8 post-core supplementary findings

Core remains PASS; all analysis below is separate Development-only post-hoc evidence. No main candidate/Conf/model was changed.

## Source and methodology

Source audit and5contracts were frozen before new fits. All sources/hashes/unique joins, known-before-execution legality, original8candidate budget and group-local preprocessing independently checked. Effectivevectors are conditional static serving-template reconstruction, not observed server token counts. Raw-text proxy excludes completion; GPQA aggregates are permutation-invariant, raw licensed text is not redistributed.

## Sensitivity comparisons

|case|runs/models|reference→branch MAE W|B−A W [95% cluster CI]|status|
|---|---|---|---|---|
|effective_workload|315/14|284.815 → 285.475|+0.660 [-9.096, 14.896]|PASS|
|tokenizer_free|449/21|213.862 → 228.819|+14.957 [-42.008, 76.277]|PASS|
|task_label|449/21|213.862 → 226.232|+12.370 [-41.174, 77.997]|PASS|
|extended_static|341/15|234.128 → 236.041|+1.913 [-4.614, 9.678]|PASS|
|old_physics|271/12|246.849 → 256.769|+9.920 [-27.669, 62.909]|PASS|

Negative B−A improves. Intervals condition on fixed predictions/support/selection; they do not propagate all search uncertainty. Five tests are exploratory/multiple comparisons, not confirmatory discoveries. Row-weighted and equal-model effects can differ; complete equal-model statistics in sensitivity_summary.csv.

Among 5 successful sensitivity cases, 0 row intervals lie wholly below0, 0 wholly above0; the others span0. This does NOT choose an engineering winner.

Effective is an alternative workload representation; B5-style uses deterministic transforms of known physics, not new information. Tokenizer-free and task labels are task-confounded on only3fixed request populations; prediction utility is not a causal task-power effect. Extended fields have uneven source availability and remain unknown rather than fabricated absence.

## Generalization stress

Frozen 99 cases: 90PASS, 9predeclaredN/A, 0FAIL. Full per-case status/error/real group counts in stress_case_summary.csv. Nine N/A cases were identified before scoring from insufficient training groups.

Leave-parent-lineage, architecture holdout and within-task lineage splits exclude held-out model IDs from training. Fixed hyperparameters had been selected on ALL Development labels, including later stress holdouts. These are post-hoc diagnostics, NOT fresh blind/selection-independent OOD validation. Parent labels are a frozen taxonomy, not proven independent base weights. Do not feed stress results back into any main/supplementary selection.

Median case errors in stress_group_summary.csv are descriptive summaries of overlapping diagnostic cases, not a pooled new CV score or causal scaling result. Small training/test groups, hardware/task/config confounding and missingness restrict extrapolation.

## Verification and limits

Independent new nested-fit audits: 750; fixed-parameter stress-fit audits: 90; paired bootstrap draws:2000 per successful case, all independently checked. Registered core identity files preserved:14902; all888readonlyupstreamfilesunchanged. No clipping, difficult-model deletion or Conf reselection.

The single independent whole-branch review covered CORE before PASS. This post-core supplementary extension has TDD/full-suite/independent numerical and source checks, not a second independent review. All negative/failed/inapplicable findings remain visible. GPU-side stable high-load text LLM steady-state mean power only; no CPU/node/training/diffusion/full raw timelines. No GitHub upload.
