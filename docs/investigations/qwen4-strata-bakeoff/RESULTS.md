# Qwen4-35B-A3B bake-off RESULTS

**Date:** 2026-12-09  
**Machine:** Arc Pro B70 (xe, renderD128, ~32 GiB reported), host also has Raphael iGPU  
**Recommendation:** **Keep battlemage-llama (Arm A).** Strata (Arm B) did not complete the coding task on this B70 — GPU verify-window stalls mid-generation. Not a fair speed win for Strata; Arm A meets the ≥3/5 accuracy gate.

## Software pins

| Arm | Stack | Pin / notes |
|---|---|---|
| A | battlemage-llama → llama-swap → llama.cpp SYCL | Image `battlemage-llama:latest`; llama.cpp **v1.1.1**; llama-swap **280**; model `qwen4-35b-a3b` from `models.yaml` (UD-Q4_K_XL, Engram lazy/`-ot` CPU, ctx 64k) |
| B | Strata control + SYCL engine | Control **0.1.78**; engine **q4_lite 0.1.78 sycl-port** (AOT `bmg-g31`); served inside `battlemage-llama:latest` for a working Level Zero userspace (host `zeInit` aborts with GMM) |

## Prompt / scoring

- Frozen prompt: `PROMPT.md` (thread-safe LRU+TTL cache + `__main__` self-test)
- Checker: `score_response.py` (extract ` ```python `, run self-test)
- Protocol: preload/warmup; 5 timed trials; pass = self-test exit 0; rank by **median wall among passes** (≥3/5 required)

## Arm A — llama.cpp SYCL (direct `:11434`)

**Config:** `qwen4-35b-a3b` as shipped (UD-Q4_K_XL, Engram off-VRAM, temp 1.0 / top_p 0.95 / top_k 20, max_tokens 16384).

| Trial | Wall (s) | Finish | tg (tok/s) | Checker |
|------:|---------:|--------|-----------:|---------|
| 1 | 37.1 | stop | 71.6 | FAIL (SyntaxError in self-test lambda) |
| 2 | 21.5 | stop | 73.1 | **PASS** |
| 3 | 31.9 | stop | 72.7 | **PASS** |
| 4 | 22.4 | stop | 73.8 | **PASS** |
| 5 | 80.4 | stop | 71.0 | FAIL (`dict` used instead of `OrderedDict`) |

- **Pass rate:** 3/5  
- **Median wall among passes:** **22.4 s** (21.5 / 22.4 / 31.9)  
- **tg (supporting):** ~71–74 tok/s

## Arm B — Strata SYCL (direct)

### What stood up

- Host Level Zero/`sycl-ls` **aborts** (`gmm_helper/resource_info.cpp`) — cannot run the engine on the bare host.
- Engine runs inside **`battlemage-llama:latest`** with `/dev/dri`, memlock unlimited, and:
  - `SYCL_UR_USE_LEVEL_ZERO_V2=0`
  - `UR_ADAPTERS_FORCE_LOAD=…/libur_adapter_level_zero.so.0` (V2 adapter hits `urEnqueueKernelLaunchWithArgsExp` → `UR_RESULT_ERROR_UNSUPPORTED_FEATURE`)
  - `STRATA_ARENA_ALIAS_CHECK=0` (same unsupported launch during arena alias check)
- OpenAI API came up at `http://127.0.0.1:8095/v1` (control remapped from 8080).
- Weights: Strata-prepared **UD-Q4_K_XL** native pack + expert profile; `--stream-experts` (xe/B70 path); ctx tried at 64k then 16k.

### Observed performance / failure mode

- Short chat (≤~20 tokens, thinking off): **OK**, ~0.5 s end-to-end.
- Longer generations: brief burst **~70–113 tok/s**, then **freeze** — server log stuck on the same token count; engine stall report `verify window: waiting for the GPU…`; often ends with silence timeout / SIGKILL (−9) / 503 to the client.
- Reproduced with MTP on and off, thinking on and off, `STRATA_VERIFY_NO_HOST` on and off, conversation cache 0, ctx 16k.
- Could not raise `preempt_timeout_us` (root-only sysfs); INTEL.md notes root GPU polling / default 640 ms preempt as a known xe reset risk.

### Timed 5×

**No valid Arm B trial completed** the frozen prompt under the protocol (HTTP 503 / client timeout / hung decode). Pass rate **0/5**. Median wall among passes: **n/a**.

Partial artifacts / logs: `/opt/apps/strata/bakeoff-server.log`, `~/.local/state/strata/launch/ud-q4_k_xl-64k.engine.log`, launch JSON with the working env flags.

## Decision

| Criterion | Arm A | Arm B |
|---|---|---|
| Accuracy gate (≥3/5) | **Met (3/5)** | Not met (0/5) |
| Median wall (passes) | **22.4 s** | n/a |
| Operational fit | Already production path (LiteLLM / opencode) | Needs containerized ZE, L0 V1 force, alias-check off; still unstable on long decode |

**Keep Arm A (battlemage-llama).** Do not switch the B70 to Strata for Qwen4 until Strata completes the coding task without verify-window stalls (likely needs newer engine/runtime, `preempt_timeout_us` raised, and/or official `strata-sycl-dev` run path validated on this card).

## Follow-ups (optional)

1. Re-try Strata with official `strata-sycl-dev` image build + `preempt_timeout_us=10000000` (sudo).
2. File/track Strata #481 / verify-window stalls on B70 with engine 0.1.78 sycl-port + compute-runtime 26.18.38308.
3. Fix host Level Zero GMM abort (host packages newer than container; `zeInit` aborts outside Docker).
