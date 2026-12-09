# Story 003: Qwen4 bake-off — battlemage-llama vs Intel Strata (SYCL)

## Status

Approved

<!-- Draft -> Approved -> InProgress -> Review -> Done. Keep README.md table in sync. -->

## Story

**As a** solo developer on an Arc Pro B70,
**I want** a fair, repeatable performance comparison of **Qwen4-35B-A3B** on our
**llama.cpp SYCL engine (direct)** versus **Intel-oriented Strata SYCL (direct)**,
each in its **best practical coding config**,
**so that** I can decide whether to dedicate the card to a faster single-model
Strata setup (likely behind LiteLLM later, or direct if the proxy hurts).

> Constraint from product owner: **single-model exclusivity is acceptable** if
> Strata is meaningfully faster. Multi-model swap ergonomics are out of scope for
> the decision criterion.

## Locked decisions (2026-12-09)

| # | Topic | Decision |
|---|---|---|
| 1 | Comparison surface | **Direct to engine** on both arms — bypass LiteLLM for the timed runs (keep it simple). |
| 2 | MTP / speculative decoding | **Best practical config per engine** — enable MTP / drafting / whatever each stack needs to be fastest *and* still accurate on the coding task. |
| 3 | Weights | **Best per engine, may differ** — try multiple quants / sidecars per arm if needed; pick the winner config for the 5× timed set (or report a short config bake-off then 5× on the winner). |
| 4 | Primary metric | **Accurate at a reasonable wall clock** — correctness first (checker must pass); among passing runs, rank by wall-clock (median). Tok/s is supporting evidence only. |
| 5 | Strata install | **Docker if available; build from source if necessary** — Qwen4 is new; prefer a maintained image, fall back to bleeding-edge source build when the release package is too old / broken. |
| 6 | If Strata wins | **Likely Strata single-model behind LiteLLM**; willing to run **direct to engine** if LiteLLM is a problem. Follow-up story after RESULTS. |

## Acceptance Criteria

1. A **fixed medium-difficulty programming prompt** is checked into
   `docs/investigations/qwen4-strata-bakeoff/` (prompt text + expected
   correctness checks + how to score a run).
2. **Arm A — llama.cpp SYCL (direct)** runs that prompt **5 times** with the
   chosen best Qwen4 config **preloaded** (no cold-start in the timed window),
   recording wall clock, token counts, any server-reported tok/s, and pass/fail
   correctness. Hits `llama-server` / llama-swap OpenAI port **directly** — not
   via LiteLLM.
3. **Arm B — Strata SYCL (direct)** serves its best Qwen4 config on this B70
   (quant / MTP / flags may differ from Arm A) and runs the **same** prompt
   **5 times** under the same preload / scoring rules, also **not** via LiteLLM.
4. Optional short **config bake-offs** per arm (e.g. UD-Q4_K_XL±MTP,
   UD-IQ4_XS±MTP) are documented; the official 5× tables use the selected
   winner config for that arm.
5. Results are written into
   `docs/investigations/qwen4-strata-bakeoff/RESULTS.md` with: machine
   snapshot, software pins, per-run table, pass rates, median wall clock among
   **passing** runs, supporting tok/s, and a one-paragraph recommendation.
6. The bake-off does **not** require preserving multi-model swap during Arm B;
   after the trial, either restore battlemage-llama or plan the Strata
   single-model path (LiteLLM upstream preferred; direct OK).
7. Story Status moves to **Review** only when RESULTS.md is filled and the
   recommendation is explicit (keep / switch / inconclusive + why).

## Tasks / Subtasks

- [x] **Lock protocol** (AC: 1–3) — decisions recorded 2026-12-09
  - [ ] Pin exact Arm A serve command (direct to llama-swap/`llama-server`,
        best MTP/quant flags once chosen)
  - [ ] Pin Strata version + Docker or source build recipe + serve command
- [ ] **Author the programming test** (AC: 1)
  - [ ] Freeze LRU+TTL prompt + checker under
        `docs/investigations/qwen4-strata-bakeoff/`
  - [ ] Dry-run once on Arm A: confirm not trivial, not length-starved
- [ ] **Arm A config bake-off → 5×** (AC: 2, 4)
  - [ ] Candidates: current UD-Q4_K_XL (baseline); enable MTP/draft if
        llama.cpp v1.1.1 supports it cleanly on SYCL; optionally UD-IQ4_XS
  - [ ] Pick winner (fastest among configs that stay coherent + pass dry-run)
  - [ ] Preload; 5 timed trials direct to engine; save `runs/arm-a/`
  - [ ] Score with checker
- [ ] **Stand up Strata on this B70** (AC: 3, 5, 6)
  - [ ] Search for official/community Docker image; else build SYCL engine
        from recent source (bleeding edge OK for Qwen4)
  - [ ] GGUF route: `strata launch` and/or split/pack/profile; try
        UD-Q4_K_XL and UD-IQ4_XS **with MTP** first (community best)
  - [ ] Coherence smoke; confirm Level Zero sees the B70
  - [ ] Stop battlemage-llama so the card is exclusive during Arm B
- [ ] **Arm B config bake-off → 5×** (AC: 3, 4)
  - [ ] Pick winner config; preload; 5 timed trials; save `runs/arm-b/`
  - [ ] Score with the same checker
- [ ] **Write up + decide** (AC: 5, 7)
  - [ ] Fill RESULTS.md; story → Review
  - [ ] If switching: follow-up for Strata-behind-LiteLLM (or direct)

## Programming test (frozen candidate)

**Goal:** medium difficulty, deterministic to grade, long enough that decode
speed matters, short enough for config probes + 5×2 timed runs in one session.

**Task — “bounded LRU + TTL cache”**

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
service. Easy to auto-check by running the model’s `__main__` (or extracting
the class into a fixed checker).

**Timing protocol (both arms, after config winner is chosen)**

1. Preload model (discard warmup) — direct OpenAI-compatible chat to the engine.
2. For trial `i` in 1..5:
   - Send the **identical** user message.
   - Record: wall time, `usage`, finish reason, engine tok/s if present, full
     assistant text on disk.
3. Score: extract code → run self-test / checker. **Pass = exit 0.**
4. **Decision metric:** median wall clock among **passing** runs; report fail
   count. Tok/s is secondary.
5. An arm is “viable” only if ≥3/5 runs pass; otherwise treat as inaccurate
   regardless of speed.

Thinking mode: each stack’s best **thinking-on** sampling for Qwen4 coding
(ours baseline: temp 1.0 / top_p 0.95 / top_k 20 / deepseek reasoning). Cap
`max_tokens` high enough that length-finish is rare (start 4096; raise after
dry-run if needed).

## Dev Notes

### Context — Arm A (llama.cpp SYCL, direct)

- Hardware: Intel Arc Pro B70 32 GB (BMG-G31), `xe` driver.
- Image (as of 2026-12-09): llama.cpp **`v1.1.1`**, llama-swap **`280`**,
  Engram via `--lazy-mode on -ot per_layer_token_embd=CPU`.
- Model on disk: `unsloth/Qwen4-35B-A3B-GGUF` **UD-Q4_K_XL** (+ Engram shard);
  may download **UD-IQ4_XS** and/or MTP sidecars if they win the config probe.
- Baseline measured here (no MTP): **tg128 ≈ 76 t/s**, **pp512 ≈ 943 t/s**.
- Timed path: `http://localhost:11434/v1/chat/completions` (or the active
  llama-server port) — **do not** route through LiteLLM for bake-off numbers.
- Config probe should try enabling MTP / `--spec-*` if supported on this build
  without breaking coherence.

### Context — Arm B (Strata SYCL, direct)

- Upstream: [Niko1221/Strata](https://github.com/Niko1221/Strata).
- Docs: [`INTEL_ARC.md`](https://github.com/Niko1221/Strata/blob/main/docs/INTEL_ARC.md),
  [`QWEN4_35B.md`](https://github.com/Niko1221/Strata/blob/main/docs/QWEN4_35B.md).
- Linux SYCL **GGUF route**; released package historically supports
  **UD-Q4_K_XL** / **UD-IQ4_XS**. Prefer Docker; **source-build** if the
  package is older than needed for Qwen4/MTP on B70.
- Community B70 ([#7973](https://github.com/Niko1221/Strata/issues/7973)):

  | Config | short decode t/s |
  |---|---:|
  | UD-IQ4_XS + MTP | **~116** |
  | UD-IQ4_XS, no draft | ~80 |
  | UD-Q4_K_XL, no draft | ~77.5 |

  Start Arm B probes at **UD-IQ4_XS + MTP**, then UD-Q4_K_XL + MTP; keep
  whatever stays accurate on our checker and is fastest.

### Risks

- **Release vs source:** A770 saw gibberish on some prebuilds (#8077); B70
  reports look good — still smoke-test; escalate to source build quickly.
- **GPU exclusivity:** stop `docker compose` battlemage-llama during Arm B.
- **Thinking verbosity:** wall clock includes reasoning tokens; identical
  prompt + high `max_tokens` on both arms.
- **Best-config asymmetry is intentional** — we are choosing a daily driver,
  not publishing a paper-fair iso-flag benchmark.

### Testing

- Arm A warmup: direct 1-token chat to `qwen4-35b-a3b` (or the probe alias).
- Checker gate: ≥3/5 pass to rank an arm; median wall clock among passes wins.
- Dockerfile / LiteLLM wiring changes belong in a **follow-up** after RESULTS.

## Change Log

| Date | Version | Description | Author |
|------|---------|-------------|--------|
| 2026-12-09 | 0.1 | Initial draft — research + open questions | Cursor agent |
| 2026-12-09 | 0.2 | Lock decisions (direct, best-config, accuracy+wall, Docker/source, LiteLLM follow-up); Status → Approved | Cursor agent |

## Dev Agent Record

### Completion Notes

### File List

- `docs/improvements/003-qwen4-strata-bakeoff.md` (this story)
- `docs/improvements/README.md` (tracker row)
- _(planned)_ `docs/investigations/qwen4-strata-bakeoff/PROMPT.md`
- _(planned)_ `docs/investigations/qwen4-strata-bakeoff/check_lru_ttl.py` (or similar)
- _(planned)_ `docs/investigations/qwen4-strata-bakeoff/RESULTS.md`
- _(planned)_ `docs/investigations/qwen4-strata-bakeoff/runs/`

## QA Results
