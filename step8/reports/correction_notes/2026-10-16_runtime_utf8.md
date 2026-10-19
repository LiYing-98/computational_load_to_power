# Runtime UTF-8 correction — before main worker dispatch

## Observed cause and impact

Main driver actualPID36208, started2026-10-16T10:28:49CST, exited10:29:16 before ProcessPoolExecutor creation. Reading `reports/pipeline_state.json` with pathlib's Windows-defaultGBK failed on the saved UTF-8 Chinese human approval. The saved stack trace identifies `_update_state`/`path.read_text()`; a UTF-8 human-approval fixture reproduced exactly the UnicodeDecodeError before the fix.

Only the already completed L0/DummyMean/T-total baseline had fitted (20fits). No other main experiment had started. No candidate locks/final fits/Confirmatory predictions/evaluation existed.

## Preservation and correction scope

Before editing, archived all five actual-stage source files, original stage freeze, original baseline20fit tree and resume receipt, first-real-fit marker, owner/matrix/log records in `reports/correction_notes/2026-10-16_runtime_utf8_evidence/`. Original stage content hash: f6968c6175180eec6f6e1d89a0f89aef4948a369647780b6e44a8fba8ffe0319; original freeze file SHA256: ddb46e7cecf06ac5427d7c656366337cc09deca51f8de14652a51ba6aeeae5d4. Copies/moves stayed inside newStep8; no upstream or user archive files were moved.

New orchestration JSON reads explicitly specify UTF-8. The original Task5 scientific protocol, sources, split, feature contract, support, exact candidate pools, algorithms/statistical rules and registry remain unchanged. This is an I/O bug, not a model/feature adjustment after outcomes.

Because actual orchestration hashes changed, create a new actual-stage freeze explicitly linked by this correction record, regenerate the full affected chain (the20fit baseline, its independent audit and resume0fit proof), then execute96main under the new stage hash. Old baseline artifacts are retained only as invalidated correction evidence, never reused as current scientific results. No manual hash-only resealing of results.

Regression: `DriverTests.test_progress_state_preserves_utf8_human_approval` RED(errorGBK)→GREEN, followed by full suite and regenerated real baseline evidence. Final regenerated receipt will record actual new hashes/counts.
