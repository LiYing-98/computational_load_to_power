# Pre-fit evidence adjudication — 2026-10-16

This adds method evidence without altering the original81-source Task1 manifest. Original small configs/architecture/planned lengths remain the data source; additional local pinned benchmark deployment YAML objects and existing Transformers4.57.1 architecture source are separately byte-frozen in method_evidence_manifest. The aggregate prefit protocol will bind both manifests. No new run, target, timeline, model weight or refreshed metadata is acquired.

## Units

Both parameter-per-layer fields use billions of (activated) parameters per layer, matching taskbook§9.4. Example14B/40=.35 billion/layer. Step7 method contract did not specify a unit for these fields; report a transparent canonical normalization, not a claim that its final numeric results were replicated.

## Unknown versus N/A

An explicit use_sliding_window=false takes precedence over a retained numeric window size. Absent/null metadata remains unknown. An attention variant alone never establishes shared-expert absence. Qwen3 MoE architecture evidence is the pinned existing Transformers4.57.1 Qwen3MoeSparseMoeBlock implementation (routed expert list and weighted routing output), not an inference from GQA or missing n_shared_experts. This evidence permits the zero shared-expert term for this known model_type only; it does not rewrite the raw absent config field into an observed count. DeepSeek explicit shared count is retained but MLA is outside compact GQA physics.

Hybrid Nemotron uses an explicit separate Mamba/attention/MLP block schedule; pure Transformer dense/MoE whole-layer composition ratios are structural N/A with applicability0, not measured dense/MoE counts. Restricted Llama detailed fields remain unknown and excluded from detailed-static support; basic public benchmark size/precision remains usable.

## KV/cache precision

Weight storage precision is never used as KV precision. The frozen benchmark deployment YAML dtype is authoritative first. Explicit bfloat16 resolves16bits; auto is resolved only where the pinned model config explicitly supplies a known dtype. GPT-OSS auto with missing config dtype remains unknown. No inference from MXFP4 or FP8 weight labels.

To interpret cache auto, one targeted lookup of the official pinned [vLLM0.11.1 cache configuration](https://docs.vllm.ai/en/v0.11.1/api/vllm/config/cache/#vllm.config.cache.CacheConfig.cache_dtype) confirmed that the default uses model dtype. This is a documented method-rule check, not a source-data refresh. The initial Task1 receipt's network_reads=0 describes that completed source-copy phase, not this later documentation lookup. Runtime argv/environment overrides beyond the frozen published configuration cannot be ruled out; these remain protocol-derived proxies, not observed cache telemetry. All such method references are bound by the prefit freeze, never selected by outcome.

## Compact proxy scope

Pure GQA stacks with known requisite config/deployment dtype and complete benchmark lengths only. Projection/MLP are deterministic matmul operation proxies; attention is the declared full-square theoretical proxy, not exact causal/sliding-window kernel work. KV proxy omits allocator/page overhead. Uniform routed-only MoE needs direct model-type implementation evidence, active-expert width/count and layer composition. No MLA/hybrid GQA or full-square substitutions. No actual output length or runtime performance enters any proxy.
