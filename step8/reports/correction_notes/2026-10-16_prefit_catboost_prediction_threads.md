# Pre-fit CatBoost prediction thread correction

Observed nativeCatBoost1.2.8 predict signature defaults thread_count=-1. The new wrapper initially set training thread_count=1 but forwarded predict without an explicit limit. A regression spy wraps real native prediction and demonstrated the missing resource-control argument (None rather than1). Fixed wrapper to predict(thread_count=1). This is a resource-control defect, not a candidate/feature/target revision.

No complete prefit protocol, real fit, OOF, selection lock or Confirmatory evaluation existed. Original57-candidate synthetic smoke receipt is preserved byte-for-byte under reports/correction_notes/receipts/. All57 original synthetic candidates are rerun under corrected engine code, producing a new smoke receipt. Candidate values/seeds and canonical data unchanged. Downstream real-model chain is empty, so no real experiments require repetition.

Test: test_catboost_prediction_emits_single_thread_native_resource_contract RED→GREEN, while executing the actual native model. Existing native model serialization roundtrips remain in suite.
