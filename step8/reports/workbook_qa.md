# Task4 input viewing QA — 2026-10-16

Status: PASS for canonical inputs and viewing exports. Not a core-modeling PASS.

-28 workbooks,302375 cells independently compared by reading saved OOXML, not by trusting exporter in-memory values. All12 X datasets retain exact row keys/model ownership and ordered predictor schemas; target tables remain separate. Zero/missing/bool/long keys/literal equals-sign text covered by actual export regression tests.
- Master includes all seven requested sheets. Feature-contract/lineage and split viewing workbooks exist. All24 X and full-view workbooks exist. No training code reads them.
- All seven master entry views, standalone contract/lineage/split views, all24 X/full-view entry views were actually inspected. Additional numeric, per-layer-unit, compact physics and complete13-row level-support ranges inspected. Read-only scoped renders provide split-distinct names and workbook byte hashes; no workbook changed while rendering.
- Inspected layout: legible dark headers, stable row identifiers, wrapped long JSON keys/feature names, no merged fields, no clipped critical numbers or error cells in the reviewed ranges. Per-layer values .35 for14B/40 match declared billion/layer units. Complete support view explicitly shows L4Confirmatory34rows/2models.
- This is not a claim of visually reading every one of302375 cells or all67 optional scoped images; exhaustive value consistency is programmatic. Actual entry/critical visual coverage is above.

## Environment limitation

Bundled Windows rendered-export process consistently terminates after saved output/completion with native abort0xC0000409. Unrendered export exits normally. Exact native module is not identified; association with rendering/post-export teardown is reproducible, not proof of a particular destructor bug. A tested boundary accepts only that exit code with an exact completion receipt AND full saved-cell agreement AND valid PNG decoding. Nonzero codes remain in per-workbook QA/process logs, never reported as clean process exits. No silently accepted missing file, wrong receipt or mismatching cell.

One attempted explicit process.exit workaround did not solve it and was removed. The data outputs themselves passed independent checks and actual visual review. Counts sometimes display a cosmetic trailing decimal point under the general optional-decimal format; underlying typed integer values are unchanged. Deferred presentation minor, not a numerical defect.

## Evidence

- workbook_cell_verification.json:28 workbook hashes and per-workbook cell comparisons.
- workbook_scoped_previews.json:split-distinct source-workbook hashes and actual rendered ranges,67 previews.
- .runtime/workbooks/export_processes.jsonl:local native exit diagnostics, not credentials.
- Full new Step8 suite30/30 PASS; read-only upstream baseline888 files reverified; existing Step1–7 tracked Git status unchanged.
