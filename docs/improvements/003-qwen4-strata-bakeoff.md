# Story 003: Qwen4 bake-off — battlemage-llama vs Intel Strata (SYCL)

## Status

Draft

<!-- Draft -> Approved -> InProgress -> Review -> Done. Keep README.md table in sync. -->

## Story

**As a** solo developer on an Arc Pro B70,
**I want** a fair, repeatable performance comparison of **Qwen4-35B-A3B** on our
current stack (LiteLLM → llama-swap → llama.cpp SYCL) versus **Intel-oriented
Strata** (SYCL GGUF route),
**so that** I can decide whether to keep the multi-model battlemage-llama fleet
or temporarily (or permanently) dedicate the card to a faster single-model Strata
setup for coding work.

> Constraint from product owner: **single-model exclusivity is acceptable** if
> Strata is meaningfully faster. Multi-model swap ergonomics are out of scope for
> the decision criterion.

## Open questions (block Approval)

Answer these before moving Status → Approved / starting the runs. Decisions go
into Dev Notes.

1. **Comparison surface** — Measure:
   - **(A)** both through LiteLLM (Strata registered as an OpenAI-compatible
     upstream), or
   - **(B)** ours via LiteLLM as today, Strata hit **directly** on its native
     port, or
   - **(C)** both **direct** to the engine (bypass LiteLLM) so proxy overhead is
     out of the numbers?
2. **MTP / speculative decoding** — Community B70 Strata numbers jump ~77 →
   ~115 t/s with the MTP draft layer. Our current image is **no MTP**. For the
   bake-off:
   - **(A)** pure decode only on both (fairest engine-to-engine), or
   - **(B)** “best practical coding config” on each (Strata+MTP vs ours as
     shipped; optionally a third arm: ours+MTP if we enable it), or
   - **(C)** both with and without MTP (2×2 matrix — more work)?
3. **Weights** — Lock to the **same** Unsloth files we already have
   (`UD-Q4_K_XL` + Engram shard), or allow Strata’s other supported tier
   (`UD-IQ4_XS`) / MTP sidecar as part of its “best” config?
4. **Primary success metric** — Rank stacks by:
   - **(A)** wall-clock time to a correct program (end-to-end coding task),
   - **(B)** reported decode tok/s only (synthetic / short prompt),
   - **(C)** both, with wall-clock-on-correct as the decision metric and tok/s
     as supporting evidence?
5. **Strata install shape** — Prefer:
   - **(A)** host-native Strata Terminal + released Linux SYCL engine package
     (temporarily stop / free port 11434), or
   - **(B)** Dockerized Strata if a maintained image exists, or
   - **(C)** build engine from source in Docker (heavier; needed only if the
     released package misbehaves on B70)?
6. **If Strata wins** — Intended follow-up is:
   - **(A)** replace battlemage-llama as the daily driver for Qwen4 only
     (single model), keep this repo for other experiments, or
   - **(B)** put Strata *behind* LiteLLM as a new upstream and retire
     llama-swap for this card, or
   - **(C)** decision TBD after numbers?

## Acceptance Criteria

1. A **fixed medium-difficulty programming prompt** is checked into
   `docs/investigations/qwen4-strata-bakeoff/` (prompt text + expected
   correctness checks + how to score a run).
2. **Arm A — current stack** runs that prompt **5 times** with Qwen4
   **preloaded** (no cold-start in the timed window), recording wall clock,
   token counts, any server-reported tok/s, and pass/fail correctness.
3. **Arm B — Strata SYCL** serves the same Qwen4 quant (per Open Question 3)
   on this B70 and runs the **same** prompt **5 times** under the same
   preload / scoring rules.
4. Results are written into
   `docs/investigations/qwen4-strata-bakeoff/RESULTS.md` with: machine
   snapshot, software pins, per-run table, summary (median / mean / spread),
   and a one-paragraph recommendation.
5. The bake-off does **not** require preserving multi-model swap during Arm B;
   after the trial, either restore battlemage-llama or document the Strata
   single-model path as the new default (per Open Question 6).
6. Story Status moves to **Review** only when RESULTS.md is filled and the
   recommendation is explicit (keep / switch / inconclusive + why).

## Tasks / Subtasks

- [ ] **Lock protocol** (Open Questions 1–6) (AC: 1–3)
  - [ ] Record answers in Dev Notes → Decisions
  - [ ] Pin Strata Terminal + engine versions and the exact serve command line
  - [ ] Pin llama.cpp / llama-swap / LiteLLM path for Arm A (already:
        llama.cpp `v1.1.1`, llama-swap `280`, model `qwen4-35b-a3b`)
- [ ] **Author the programming test** (AC: 1)
  - [ ] Draft medium task (see candidate below); freeze prompt + checker
  - [ ] Dry-run once on Arm A to confirm the task is neither trivial nor
        timeout-prone at 64k / thinking mode
- [ ] **Arm A — battlemage-llama + LiteLLM** (AC: 2)
  - [ ] Ensure only `qwen4-35b-a3b` will be hit; preload with a tiny warmup
  - [ ] Run 5 timed trials; save raw JSON responses under `runs/arm-a/`
  - [ ] Score correctness with the checked-in checker
- [ ] **Stand up Strata on this B70** (AC: 3, 5)
  - [ ] Install Terminal; pull Linux SYCL engine (`strata` GGUF route —
        released package supports **UD-Q4_K_XL** and **UD-IQ4_XS** only)
  - [ ] Prepare GGUF route (0.2.28+: `strata launch --model-path …`; or manual
        split/pack/profile per upstream docs)
  - [ ] Coherence smoke (not gibberish); confirm Level Zero sees the B70
  - [ ] Stop / pause battlemage-llama so the card is exclusive
- [ ] **Arm B — Strata** (AC: 3)
  - [ ] Preload; 5 timed trials; save under `runs/arm-b/`
  - [ ] Score with the same checker
- [ ] **Write up + decide** (AC: 4, 6)
  - [ ] Fill RESULTS.md; update this story → Review
  - [ ] If switching: follow-up story or PR for the permanent path

## Proposed programming test (draft — freeze after Open Question 4)

**Goal:** medium difficulty, deterministic to grade, long enough that decode
speed matters, short enough for 5×2 = 10 runs in one evening.

**Candidate task — “bounded LRU + TTL cache”**

> Implement a thread-safe in-memory cache in **Python 3** with:
>
> 1. `get(key) -> value | None`
> 2. `set(key, value, ttl_seconds: float | None = None)` — optional per-entry TTL
> 3. Capacity `max_items`; on insert when full, evict the **least recently
>    used** entry among those **not** expired (expired may be dropped lazily
>    on access or eagerly — document which)
> 4. `stats() -> dict` with `hits`, `misses`, `evictions`, `expired_removals`
> 5. Include a `__main__` self-test that asserts: basic hit/miss, LRU eviction
>    order, TTL expiry, and that `get` on an expired key counts as a miss and
>    increments `expired_removals`.
>
> Constraints: stdlib only; single file; no network. Prefer clarity over micro-opts.

**Why this level:** harder than FizzBuzz / two-sum; easier than a full HTTP
service or git-like tool. Exercises data structures + edge cases. Easy to
auto-check by executing the model’s `__main__` (or extracting the class and
running a fixed pytest module).

**Alternatives if we want “more agentic”:** a small CLI (`wc`-like with flags)
or a rate limiter (token bucket). Keep one frozen prompt for all 10 runs.

**Timing protocol (both arms)**

1. Preload model (discard warmup).
2. For trial `i` in 1..5:
   - Send the **identical** user message (no few-shot drift).
   - Record: start/end wall time, `usage` prompt/completion tokens, finish
     reason, any engine tok/s fields, full assistant text to disk.
3. Score: run the extracted program’s self-test (or our checker). Pass = exit 0.
4. Summarize median wall time among **passing** runs; also report fail count.

Thinking mode: use each stack’s **default thinking-on** sampling for Qwen4
(ours: temp 1.0 / top_p 0.95 / top_k 20 / deepseek reasoning). Cap
`max_tokens` high enough that length-finish is not the dominant failure mode
(start at 4096; raise if Arm A dry-run hits length).

## Dev Notes

### Context — what we already run (Arm A)

- Hardware: Intel Arc Pro B70 32 GB (BMG-G31), `xe` driver.
- Image (as of 2026-12-09): llama.cpp **`v1.1.1`**, llama-swap **`280`**,
  Engram via `--lazy-mode on -ot per_layer_token_embd=CPU`.
- Model: `unsloth/Qwen4-35B-A3B-GGUF` **UD-Q4_K_XL** (~24.7 GB + ~11.5 GB Engram),
  alias `qwen4-35b-a3b`, ctx 64k, text-only.
- Measured here (no MTP): **tg128 ≈ 76 t/s**, **pp512 ≈ 943 t/s**; tools 6/7
  (`tool_choice:required` ignored).
- Serving path today: clients → LiteLLM → `http://…:11434/v1` (llama-swap).

### Context — Strata (Arm B)

- Upstream: [Niko1221/Strata](https://github.com/Niko1221/Strata) — Terminal +
  SYCL engine; Intel Arc is an official platform; maintainers test **B70**.
- Docs: [`docs/INTEL_ARC.md`](https://github.com/Niko1221/Strata/blob/main/docs/INTEL_ARC.md),
  [`docs/QWEN4_35B.md`](https://github.com/Niko1221/Strata/blob/main/docs/QWEN4_35B.md).
- **Released Linux SYCL package** runs Qwen4 via the **GGUF route** only
  (`.strata` Compact/Balanced/Ultra need `strata-q4-lite`, not shipped on Linux
  SYCL yet — #7968). Supported Unsloth tiers in that package: **UD-Q4_K_XL** and
  **UD-IQ4_XS** only.
- 0.2.28+: `strata launch --model-path <dir> [--model ud-q4_k_xl] [--drafting mtp]`
  automates split/pack/profile; older path is manual `qwen4_split_gguf` →
  `iq_pack` → profile → `strata serve --profile … --stream-experts`.
- Community B70 report ([Strata #7973](https://github.com/Niko1221/Strata/issues/7973),
  engine `0.1.74` SYCL, suite standard-v1, 128k, `--kv fp16`, `--stream-experts`):

  | Config | short decode t/s |
  |---|---:|
  | UD-IQ4_XS + MTP draft | **~116** |
  | UD-IQ4_XS, no draft | ~80 |
  | UD-Q4_K_XL, no draft | ~77.5 |

  So vs our ~76 t/s on UD-Q4_K_XL **without MTP**, Strata’s headline win on this
  card is largely **MTP (+~40%)**, not a giant pure-decode gap on the same quant.
  That makes Open Question 2 load-bearing for the decision.

- Separate community write-ups claim ~2× vs llama.cpp at long context with
  Strata+MTP+int8 KV; treat as **hypothesis to re-measure on this machine**,
  not as settled fact for our LiteLLM coding path.

### Risks

- **Released SYCL package quality:** A770 users saw gibberish on 0.1.74 prebuilds
  that a local build fixed (#8077). B70 reports look coherent — still smoke-test
  before timing.
- **Port / GPU exclusivity:** only one heavy SYCL user of `/dev/dri` at a time;
  stop `docker compose` for Arm B.
- **Thinking verbosity:** wall-clock can be dominated by reasoning tokens; keep
  `max_tokens` and the task identical across arms; optionally also log
  “completion tokens until first code fence” if we need a secondary metric.
- **Fairness vs practicality:** pure-decode comparison may say “tie”; best-config
  comparison may say “Strata+MTP wins” — decide which question we are answering.

### Decisions

_(fill after Open Questions)_

| Topic | Decision |
|---|---|
| Comparison surface | |
| MTP | |
| Weights | |
| Primary metric | |
| Strata install | |
| If Strata wins | |

### Testing

- Arm A warmup: `make test-models MODELS=qwen4-35b-a3b` or a 1-token chat.
- Coherence: both arms must produce runnable Python that passes the checker on
  at least 3/5 runs to be “viable”; speed among passing runs is the rank key
  (unless Open Question 4 says otherwise).
- Do **not** change Dockerfile pins in this story unless a follow-up adopts Strata.

## Change Log

| Date | Version | Description | Author |
|------|---------|-------------|--------|
| 2026-12-09 | 0.1 | Initial draft — research + protocol + open questions | Cursor agent |

## Dev Agent Record

### Completion Notes

### File List

- `docs/improvements/003-qwen4-strata-bakeoff.md` (this story)
- `docs/improvements/README.md` (tracker row)
- _(planned)_ `docs/investigations/qwen4-strata-bakeoff/PROMPT.md`
- _(planned)_ `docs/investigations/qwen4-strata-bakeoff/RESULTS.md`
- _(planned)_ `docs/investigations/qwen4-strata-bakeoff/runs/`

## QA Results
