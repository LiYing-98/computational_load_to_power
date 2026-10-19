# Supplementary pre-first-fit serialization correction

First actual supplementary driver23:04:01–23:04:09CST failed in repeated
`_save_frame` comparison before any fitting or core-identity snapshot: pandas3
read Parquet identity strings as StringDtype whereas the merged in-memory
run_key was object. Actual `fit_attempts.jsonl` count under11 was0. Owner lease
released_after_error; no numerical model result was produced or invalidated.

Regression test_object_identity_is_explicit_string_before_parquet_and_repeated_prepare
REDmissingnormalizer→GREEN, all4runner testsPASS5.300s. Explicit canonical
nullable string for all3identitycolumns and categorical predictors BEFORE
serialization; numeric predictors remain strictfloat, not check_dtype=False.
Derived comparison copies normalize identity strings on both sides only;
frozen core OOF files and targets are never edited. This is not relaxed
scientific-schema verification.

Entire pre-fit supplementary tree preserved under
`.runtime/supplementary_identity_before_correction`; original active registry
and10training tables moved to explicitly validated subordinate archive paths.
Five feature contracts/source feature files unchanged. New registry and typed
training files genuinely rebuilt with new runner code/data fingerprints before
the first supplementary fit; no hand-edited receipt hashes, no core refitting.
Actual original stderr retained in logs/supplementary_run_stderr.log (copy before
retry). Original runner source can be reconstructed from the exact diff and
checked against preserved registry code hash; never claim it was backed up
before editing. All core PASS/proofs/scientific files remain unchanged.
