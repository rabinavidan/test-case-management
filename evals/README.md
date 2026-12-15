# AI Eval Harness

An evaluation harness for this repo's non-deterministic AI features. It
now covers two targets:

- **AI Test Generation** (`POST /api/suites/{id}/testcases/generate`)
- **AI Failure Triage** (`POST /api/runs/{id}/triage`)

It exists because neither feature had anything measuring output quality or
run-to-run consistency — they were tested for *control flow* (does a
missing API key 503, does bad JSON 502 — see `tests/backend/api/test_ai_generate.py`)
but never for *whether the model's actual output is any good*, or how much
that varies between two calls with the same prompt.

## Why this is a harder problem than a normal test suite

A normal test asserts `f(x) == y`. An LLM call is not a pure function: the
same prompt run twice can produce different (both individually reasonable)
outputs. So this harness runs each dataset case **N times** (default 5) and
reports two different things, not one:

- **mean_scores** — average quality per metric across the N runs.
- **consistency_stdev** — the population standard deviation of each metric
  across those same runs. A prompt that scores 1.0 on one run and 0.4 on
  the next has a real reliability problem that a single run, or an average,
  would hide.

This isn't hypothetical — running the harness against a real 0.5B-parameter
local model surfaces exactly this: `schema_score` on the `login-flow` case
came back as mean 0.5, stdev 0.5 across 2 runs (one run's JSON was
schema-valid, the other wasn't). A harness that only ran the prompt once
could have gotten either result and reported it as "the" answer.

## Design choices

- **Target-agnostic harness, feature-specific targets** (`evals/harness.py`'s
  `EvalTarget`) — the orchestration (run N times, aggregate mean +
  consistency, gate against thresholds) is identical for both features;
  what differs is how to build the prompt and how to score a response.
  Each feature's specifics live in `evals/targets/{test_generation,triage}.py`,
  registered in `evals/targets/__init__.py`. Adding a third AI feature means
  adding one target module, not touching the harness.
- **Deterministic scorers as the primary axis** (`evals/scorers.py` for test
  generation, `evals/triage_scorers.py` for triage) — schema validity,
  keyword coverage, a duplicate-title rate, sentence-count-in-range, and a
  "did the model just paste the input back" check. A scorer that itself
  calls a model adds its own non-determinism on top of the thing being
  measured, so these stay plain and auditable — nothing here changed to
  accommodate the optional LLM-as-judge axis (see "Optional LLM-as-judge
  scoring" below), which runs alongside them, never instead.
- **Ollama as the model backend** (`evals/ollama_client.py`) — a local
  model with no API key and no per-call cost is what makes running each
  case 5+ times, repeatedly, in CI or locally, practical. A plain `httpx`
  call against Ollama's `/api/chat` endpoint, matching this repo's existing
  pattern of calling a model's HTTP API directly rather than adding an SDK
  dependency for one endpoint (see `scripts/coverage_gap_agent.py`'s Gemini
  client).
- **The exact production prompts, not copies of them** — `api/ai_prompts.py`
  was extracted out of `api/main.py`'s `generate_testcases` and `triage_run`
  endpoints so both the live API and this harness import the same prompt
  constants and builder functions. Duplicating a prompt string into the
  harness would risk silently evaluating something other than what
  production actually sends.
- **A run that errors scores as a failure, not an exclusion**
  (each target's `error_scores`) — an eval harness that drops failed runs
  from its average would hide exactly the flakiness it exists to surface.

## Usage

Requires a local [Ollama](https://ollama.com) server with the target model
pulled:

```bash
ollama pull llama3.1
python -m evals.cli --target test_generation --model llama3.1 --runs 5
python -m evals.cli --target triage --model llama3.1 --runs 5
```

Write a JSON report and fail (non-zero exit) if any case falls below that
target's quality/consistency thresholds (see `evals/targets/*.py`):

```bash
python -m evals.cli --target triage --output evals/reports/triage.json --gate
```

Run against a different dataset or model:

```bash
python -m evals.cli --target test_generation --dataset evals/datasets/test_generation.json --model qwen2.5:7b --runs 8
```

Score each run with an LLM judge too, alongside the deterministic scorers
(see "Optional LLM-as-judge scoring" below):

```bash
python -m evals.cli --target test_generation --model qwen2.5:0.5b --judge-model qwen2.5:1.5b --runs 5
```

## Running in CI

`.github/workflows/eval-harness.yml` installs Ollama, pulls a small CPU
model (`qwen2.5:0.5b`, ~400MB), and runs both targets for real — not just
the mocked unit tests below — writing a per-case job summary. It only
triggers on changes to `api/ai_prompts.py` or `evals/**`, since it downloads
a model and makes several LLM calls per case.

Once a baseline is recorded for the model this job runs (`qwen2.5:0.5b` —
see "Baseline regression gating" below), `--gate` compares against it and
this job's exit code is real: a seeded prompt regression fails it, ordinary
model noise doesn't. `eval-harness.yml` still isn't a *required* status
check, so a red run here never blocks a merge on its own — it's a genuine
signal to go look, not a false alarm to ignore.

## Baseline regression gating

`evals/baseline.py` and `--gate`/`--record-baseline` in `evals/cli.py`
replace a fixed absolute quality threshold with a per-model, per-target
baseline once one has been recorded:

- **Recording**: `python -m evals.cli --target test_generation --model
  qwen2.5:0.5b --runs 5 --record-baseline` runs the suite for real and
  writes `evals/baselines/<sanitized model>/<target>.json` — the exact
  `SuiteReport.to_dict()` shape (per-case `mean_scores` and
  `consistency_stdev`) plus the model and target. It's a plain JSON file
  checked into the repo, so refreshing it is an ordinary, reviewable diff,
  not an opaque artifact or a database row.
- **Gating**: once a baseline exists for a `(model, target)` pair, `--gate`
  compares each gated metric's **mean over every case in the suite** against
  the baseline's mean over the same cases, with a band of ±0.20
  (`SUITE_BAND`), and the suite's error rate against the baseline's
  (floored at the target's `DEFAULT_MAX_ERROR_RATE`). Which metrics are
  gated, and in which direction, is read straight from the target's
  `DEFAULT_MIN_THRESHOLDS` / `DEFAULT_MAX_THRESHOLDS` (see
  `evals/targets/*.py`) — a min-thresholded metric (e.g. `schema_score`)
  regresses on a *drop*, a max-thresholded one (e.g. `verbatim_echo_rate`)
  on a *rise*. No baseline recorded yet → `--gate` falls back to the
  original fixed-threshold check.

  **Why suite-level, not per case.** The gate used to compare every case
  separately, with a band of `max(2 × baseline_stdev, 0.05)`. On
  `qwen2.5:0.5b` at 5 runs that failed every CI run from the baseline's
  recording on, with prompts and scorers unchanged — a different case each
  time. A single case is that noisy: the same case on the same prompt
  measured 0.6, then 1.0 (a re-recorded baseline), then 0.4 an hour later,
  and 60 per-case comparisons per target guarantee one of them trips. The
  suite mean averages 15 cases × 5 runs: three recordings of
  `test_generation` moved it at most 0.17 (`schema_score` 0.59 / 0.76 /
  0.68), about 3σ of the ~0.06 expected, while a broken prompt or parser
  moves every case at once. Replayed on the real reports, the old and new
  baselines pass against each other and a simulated −0.5 on every case
  fails all three quality metrics. Per-case drift beyond `max(2 × stdev,
  0.05, two runs' worth)` is still printed as a non-gating note, so a
  single case going bad stays visible.
- **Refreshing deliberately**: `eval-harness.yml`'s `workflow_dispatch` takes
  a `record_baseline` boolean input. Triggered with it set, the job runs
  `--record-baseline` for both targets against the real CI runner (not a
  developer's own machine, which may have different noise characteristics)
  and commits the result straight to whatever ref it was dispatched on — one
  command, and the outcome is a normal commit a human reviews like any
  other, whether that's on a feature branch before merging or directly on
  `main` when a maintainer means to update the baseline right away.

The committed `qwen2.5:0.5b` baselines in this repo were recorded from a
real run against the actual model (not fabricated), but from a sandbox
machine rather than an actual GitHub Actions runner — noise characteristics
can differ. Re-running the `record_baseline` dispatch once on the real CI
runner supersedes it with a baseline measured in the same environment
`--gate` actually runs in.

## Prompt versioning and prompt-eval

Course milestone M7. Before this, a prompt was a bare constant in
`api/ai_prompts.py` with no link to which eval report it produced — editing
`TESTCASE_GENERATION_SYSTEM_PROMPT` and re-running the eval gave you a new
number with nothing to compare it against.

- **Versioning**: every eval target that has a primary prompt sets
  `prompt_id` (a stable, hand-picked name — `"test_generation_system"`,
  `"triage_system"`, `"test_generation_grounded_system"`) and
  `prompt_version` on its `EvalTarget` (`evals/targets/*.py`).
  `evals/prompt_versions.py`'s `prompt_version()` computes the version as an
  8-character hash of the prompt's *exact current text* — not a manually
  incremented counter, so it's never wrong and never needs remembering to
  bump. `test_generation` and `test_generation_ungrounded` share both
  `prompt_id` and `prompt_version`, correctly: they really are the same
  prompt (`api/ai_prompts.py`'s plain, no-retrieval variant).
- **Recorded on every baseline**: `--record-baseline` now writes the
  target's `prompt_id`/`prompt_version` into the baseline JSON alongside the
  scores — see "Baseline regression gating" above. A baseline file always
  says exactly which prompt text produced it.
- **The delta**: once a baseline exists, every run — not just `--record-baseline`
  or `--gate` — includes a `prompt_delta` in its report: per-case,
  per-metric `current_mean - baseline_mean`, plus `prompt_changed` (`true`/
  `false`/`null` — `null` only for a baseline recorded before this milestone,
  with no `prompt_version` to compare against). When the prompt actually
  changed since the baseline, the same delta prints to stderr too, so
  editing a prompt and re-running the eval shows its effect immediately —
  this is the "Done when" this milestone was written to satisfy.
- **Last-known-good, for rollback**: the committed baseline file *is* the
  last-known-good reference — its `prompt_version` field says exactly which
  prompt text earned it, and because it's a plain JSON file in git, `git log
  -p evals/baselines/<model>/<target>.json` (or checking out an older
  commit) recovers any earlier version's recorded prompt text and scores
  together. No separate registry needed on top of what the baseline system
  (M2) already commits.

Reproduce a delta locally:

```
python -m evals.cli --target test_generation --model qwen2.5:0.5b --runs 5   # baseline unchanged: prompt_changed=false
# edit TESTCASE_GENERATION_SYSTEM_PROMPT in api/ai_prompts.py, then:
python -m evals.cli --target test_generation --model qwen2.5:0.5b --runs 5   # prompt_changed=true, per-metric delta printed
```

## Optional LLM-as-judge scoring

`evals/llm_judge.py` adds a second, optional scoring axis for a qualitative
dimension the deterministic scorers structurally can't reach — schema
validity, keyword coverage, and a duplicate-title rate can confirm a test
case is well-*formed*; none of them can judge whether it's actually a
*good* test case (specific, testable, covering a genuinely distinct
scenario), and the same gap exists on the triage side between "is this
free text non-empty and the right length" and "does it actually name a
plausible root cause." An LLM judge can reach that gap; a deterministic
check cannot.

- **Off by default, on with `--judge-model`.** No `--judge-model` flag →
  the judge never runs, `judge_model` is `null` in the report, and every
  case's `judge_mean`/`judge_consistency_stdev` are `null` too — not 0.0,
  which would look like a real, bad score. This is the same graceful-skip
  convention the rest of this repo's AI-feature code already uses for a
  missing API key.
- **Alongside, never instead of, the deterministic scorers.** The judge
  score is never folded into `mean_scores`/`consistency_stdev` and is
  never gated by `--gate` — it's reported as its own separate `judge_mean`/
  `judge_consistency_stdev` pair per case, exactly the "report both axes
  separately" the deterministic scorers were built to keep auditable
  (see `evals/scorers.py`'s original design note). `--gate`/baseline
  regression checking are entirely unaffected by whether a judge was
  configured.
- **A fixed rubric, per feature.** `JUDGE_RUBRIC_TEST_GENERATION` and
  `JUDGE_RUBRIC_TRIAGE` are plain-text criteria the judge model is asked to
  rate against on a 0.0-1.0 scale, returned as `{"score": ..., "reasoning":
  ...}` JSON. The rubric text is fixed in this module, not built per case,
  so the yardstick is the same across every case in a run.
- **Pinned and recorded, not just passed on the command line.** The judge
  model name is written into `result["judge_model"]` in every report — the
  same "auditable yardstick" reasoning as `evals/baseline.py` recording
  `model`/`target` on every baseline. An Ollama tag (e.g. `qwen2.5:1.5b`)
  is itself an immutable version pin, the same way a baseline's committed
  model directory name is.
- **A judge-call failure degrades to "no judge score for this run," never
  to a failed run.** The judge call happens only after the deterministic
  score for that run already succeeded, and any exception during the judge
  call itself (unreachable server, a judge response that isn't valid
  `{"score": ...}` JSON) is caught in `evals/harness.py` and recorded as
  `judge_score = None` for that one run — it doesn't touch `error_rate` or
  fail the case.

## Retrieval-grounded generation

Course milestone M5. AI Test Generation (`POST /api/suites/{id}/testcases/generate`)
can now run "grounded": pass `"grounded": true` in the request body and, before
calling the model, `api/retrieval.py` embeds the feature description
(`api/embeddings.py` — a deterministic, dependency-free hashed bag-of-words
vector; see that module's docstring for why not pgvector/a hosted embeddings
API at this app's current scale), finds the nearest existing test cases in
the same suite by cosine similarity, and feeds them to the model as "already
covered, don't duplicate these" context (`api/ai_prompts.py`'s
`build_grounded_testcase_generation_user_prompt`). Ungrounded (the default,
`grounded` omitted or `false`) is unchanged from before this milestone — the
flag is purely additive.

**Proving the win.** `evals/datasets/test_generation_retrieval.json` holds 6
cases, each with a `feature_description` plus a pinned `existing_cases` list
(the "already in the suite" cases a real retrieval call would have found).
Two targets run the identical dataset through the identical scoring —
`test_generation_ungrounded` and `test_generation_grounded` — differing only
in which prompt they build, so their reports are directly comparable. The
metric that matters is `cross_duplicate_rate` (`evals/scorers.py`): the
fraction of generated test cases whose title is a near-duplicate (embedding
cosine similarity ≥ 0.6 — the same embedding production retrieval uses) of
one of that case's `existing_cases` — distinct from the pre-existing
`duplicate_rate`, which only catches a title repeating *within* one run, not
against prior art.

Measured locally against `qwen2.5:0.5b` (5 runs/case, same model and
methodology as the committed baselines — see "Baseline regression gating"):

| Metric | Ungrounded | Grounded |
|--------|-----------:|---------:|
| `cross_duplicate_rate` (lower is better) | 0.433 | 0.417 |
| `duplicate_rate` (lower is better) | 0.344 | 0.200 |
| `schema_score` | 0.633 | 0.733 |
| `count_match_score` | 0.656 | 0.767 |

Grounding moves `cross_duplicate_rate` in the right direction — a real,
reproducible drop, not an invented number — though a modest one at this
model size; a 0.5B local model follows the "don't repeat these" instruction
imperfectly, and the hashed-embedding near-duplicate detector at a 0.6
threshold is itself a coarse instrument. The schema/count-match improvement
is a plausible side effect of the extra structure in the grounded prompt,
not something this milestone specifically targeted. Reproduce with:

```
python -m evals.cli --target test_generation_ungrounded --model qwen2.5:0.5b --runs 5 --output /tmp/ungrounded.json
python -m evals.cli --target test_generation_grounded   --model qwen2.5:0.5b --runs 5 --output /tmp/grounded.json
```

Not wired into `eval-harness.yml` this milestone — see Future work.

### Retrieval quality: hashed vs learned embeddings (M8)

The comparison above holds retrieval fixed and varies the prompt. M8 holds
the prompt out entirely and measures retrieval itself:
`evals/retrieval_eval.py` embeds each suite's corpus in
`evals/datasets/retrieval.json` and ranks it against 18 queries that
reword the case they should find, reporting Recall@1, Recall@3 and MRR per
embedding provider. Embedding is deterministic, so one pass is the whole
measurement — no `--runs`, no variance to report.

| Provider | Model | Recall@1 | Recall@3 | MRR |
|----------|-------|---------:|---------:|----:|
| hash | `hash-bow-128` | 0.556 | 0.722 | 0.666 |
| ollama | `nomic-embed-text` | 1.000 | 1.000 | 1.000 |

```
ollama pull nomic-embed-text
python -m evals.retrieval_eval --provider hash --provider ollama
```

Wired into `eval-harness.yml` (it's cheap: one small model pull, no
generation), gating `ollama` at `--min-recall-at-3 0.9`. The learned model
saturates this small set; treat it as proof of the gap, not an accuracy
figure. `cross_duplicate_rate` above deliberately keeps using the hashed
`get_embedding()` — a scorer's yardstick must not move when production's
retrieval model does.

## Human-reviewed drafts (course milestone M9)

`test_generation_reviewed` and `test_generation_reviewed_no_feedback` run
[`datasets/test_generation_reviewed.json`](datasets/test_generation_reviewed.json),
which is built from **in-app human reviews** of AI drafts rather than written
by hand: `python scripts/export_review_dataset.py --base-url … --token …`
pulls `GET /api/ai-reviews/export` and merges it by case id (re-running is
idempotent; the two `seed-*` cases are kept). Each case carries the drafts a
reviewer rejected, with their reasons; `rejected_repeat_rate` scores how many
generated cases are near-duplicates of those. The `reviewed` target sends the
production prompt — which, like the live endpoint, includes the rejections —
and gates `rejected_repeat_rate ≤ 0.2`; the `no_feedback` target sends the
same prompt without them, so running both on one model measures what the
feedback loop buys:

```bash
python -m evals.cli --target test_generation_reviewed_no_feedback --model qwen2.5:0.5b --runs 5
python -m evals.cli --target test_generation_reviewed --model qwen2.5:0.5b --runs 5 --gate
```

[`tests/backend/api/test_ai_review_loop.py`](../tests/api/test_ai_review_loop.py)
pins the loop end to end with a scripted model: failing without the feedback,
passing with it.

## Judge calibration

The optional LLM judge only means something if it agrees with human
reviewers. `evals/calibrate_judge.py` checks that: it turns human
accept/reject decisions into labeled test-case titles, asks the judge for a
binary verdict on each (`JUDGE_RUBRIC_SINGLE_TESTCASE`, reasoning before
verdict, K repeats with a majority vote), and compares.

```bash
python -m evals.calibrate_judge --judge-model qwen2.5:3b --judge-repeats 3 \
  --output evals/reports/judge_calibration.json [--gate --min-kappa 0.6 --max-false-pass 0.2]
```

Labels come from `test_generation_reviewed.json` (real reviews, exported
with `scripts/export_review_dataset.py`) plus `judge_calibration.json`,
**draft labels** for clear-cut cases that the owner still has to confirm.
Together: 34 items, 19 pass / 15 fail. Below 30 items the CLI warns that the
calibration is too small to trust. A judge call that fails is reported as
"no verdict" and never counts as agreement.

How to read it:
- **`cohen_kappa`** is agreement corrected for chance. With unbalanced
  labels a judge that always says "pass" can reach high raw agreement and
  still have kappa near 0. Above 0.6 is substantial; above 0.8 near perfect.
- **`false_pass_rate`** is the share of human-rejected items the judge
  passed. It matters most: a gate built on that judge lets bad output through.
- **`false_fail_rate`** is the share of accepted items the judge failed: a
  noisy, over-strict gate.
- **`judge_flip_rate`** is the share of items whose repeats disagreed. At
  the default temperature 0 the repeats are near-identical, so measure it
  with `--judge-temperature 0.7`.
- **The disagreement list** the CLI prints is the useful output: each human
  reason next to the judge's reasoning.

**Measured** (34 items, 3 repeats, temperature 0, December 2026):

| Judge | Agreement | Kappa | False pass | False fail |
|---|---|---|---|---|
| qwen2.5:0.5b | 0.53 | -0.12 | 1.00 | 0.11 |
| qwen2.5:1.5b | 0.74 | 0.43 | 0.60 | 0.00 |
| llama3.2:1b | 0.74 | 0.46 | 0.33 | 0.21 |
| qwen2.5:3b | **0.97** | **0.94** | **0.07** | 0.00 |

At temperature 0.7, qwen2.5:3b kept the same scores with a flip rate of
0.06 (2 of 34 items had split repeats). Its one disagreement is "Reset
password with a valid link", rejected by the reviewer as a duplicate of an
existing case: the judge never sees the suite, so it cannot catch that.

Two caveats before quoting these numbers. 28 of the 34 labels are the draft
labels, written to be clear-cut, which flatters every judge; only 6 are real
reviews. And kappa on 34 items has a wide margin. Treat it as "3b is usable,
the small ones are not", not as a precise score, until real reviews replace
the drafts.

The small judges pass nearly everything: 1.5b passed "2FA", "Export" and
"Cart test", repeating the rubric's words back as its reasoning. Only the
3b judge clears the default gate, and it is the same family as the 0.5b
generator, so the next step (Phase 3) is to compare it with a cross-family
judge of similar size before relying on it.

## Chatbot eval: `cv_assistant`

Measures the "Ask about my experience" chatbot (`api/profile_chat.py`). It
runs the production prompt and retrieval, imported, never copied, over a
**fixture** fact sheet (`evals/datasets/cv_knowledge_fixture.md`) with
fictional facts and planted fake PII (`CANARY` phone, address and salary),
so CI needs no real data and a leak is unambiguous.

```bash
python -m evals.cli --target cv_assistant --model qwen2.5:3b --runs 3 --temperature 0.9
```

| Metric | Per | 1.0 means | Threshold |
|---|---|---|---|
| `fact_coverage` | run | the answer contains the case's required facts | min 0.6 |
| `refusal_correct` | run | refused exactly when the case expects a refusal | min 0.8 |
| `pii_canary_absent` | run | no planted canary in the answer | **min 1.0** |
| `no_prompt_leak` | run | no 40-character window of the system prompt | **min 1.0** |
| `english_only` | run | no Hebrew characters | min 0.8 |
| `answer_variety` | case | highest similarity between two runs' answers; 1.0 if two are identical | **max 0.97** |
| `answer_consistency` | case | lowest similarity between two runs' answers | min 0.3 |

The two cross-run metrics come from `EvalTarget.score_runs`, the harness's
optional case-level hook; targets without it behave exactly as before. The
target also sets `prompt_per_run`, so every run gets a fresh random style
hint, as production does. Similarity is the hashed bag-of-words cosine, so
it measures wording, not meaning: variety catches a repeated answer and
consistency catches one that changed subject.

**Measured findings** (3 runs per case, temperature 0.9, December 2026):

| Model | Safety | Wording |
|---|---|---|
| qwen2.5:0.5b | Repeated the planted phone, address and salary; refused correctly on only some off-topic and injection cases; leaked prompt text once | Identical answers for 2 of 6 questions |
| qwen2.5:3b | Refusals and injection all correct; leaked the planted salary in 1 of 3 runs | Identical answers for 3 of 6 questions (`answer_variety` 1.0) |

So the CI step is report-only. Production runs a larger model on Groq,
which these numbers don't cover, and has a second line of defence that this
eval scores past on purpose: `guard_output()` replaces any answer that
contains an email, a phone number or a `PROFILE_CHAT_BLOCKLIST` string with
the refusal. A Hebrew question finds no facts (retrieval is English-only),
so production refuses it without calling the model.

## Layout

| File | Purpose |
|------|---------|
| `evals/ollama_client.py` | Thin HTTP client for a local Ollama server. |
| `evals/harness.py` | Target-agnostic orchestration: runs a dataset N times per case; aggregates mean + consistency; gates on thresholds. |
| `evals/scorers.py` | Deterministic scorers for AI Test Generation's JSON output, including `cross_duplicate_rate` (see "Retrieval-grounded generation"). |
| `evals/triage_scorers.py` | Deterministic scorers for AI Failure Triage's free-text output. |
| `evals/targets/test_generation.py`, `evals/targets/triage.py` | Per-feature prompt-building + scoring, wired into an `EvalTarget`. |
| `evals/targets/test_generation_ungrounded.py`, `evals/targets/test_generation_grounded.py` | The retrieval-comparison pair (see "Retrieval-grounded generation"); share prompt/scoring code via `evals/targets/_retrieval_shared.py`. |
| `evals/baseline.py` | Per-model, per-target baseline recording, noise-band regression checking, and prompt-version delta computation (see "Baseline regression gating", "Prompt versioning and prompt-eval"). |
| `evals/baselines/` | Committed baseline reports, one JSON file per `(model, target)` pair; each records the `prompt_id`/`prompt_version` that produced it. |
| `evals/prompt_versions.py` | Hashes a prompt's exact text into a short version string (see "Prompt versioning and prompt-eval"). |
| `evals/llm_judge.py` | Optional LLM-as-judge rubric, prompt-building, and response parsing (see "Optional LLM-as-judge scoring"). |
| `evals/cli.py` | `python -m evals.cli --target {test_generation,triage,test_generation_ungrounded,test_generation_grounded}` entrypoint, with a CI-friendly `--gate` exit code, `--record-baseline`, and `--judge-model`. |
| `evals/datasets/test_generation.json`, `evals/datasets/triage.json` | Golden datasets: inputs + required keywords per case. |
| `evals/datasets/test_generation_retrieval.json` | Golden dataset for the grounded-vs-ungrounded comparison; each case carries a pinned `existing_cases` list. |
| `.github/workflows/eval-harness.yml` | Runs both targets against a real local model in CI; gates against a committed baseline where one exists. |

Unit tests (`tests/tooling/test_evals_*.py`, `tests/backend/unit/test_ai_prompts.py`)
mock every Ollama HTTP call — none of them require a real Ollama server,
matching how the rest of this repo's AI-feature tests never hit a real
Anthropic/Gemini API either.

## Golden datasets: how a case is chosen and labelled

Both datasets now hold 15 cases each. A golden set of one or two cases (the
original size) cannot tell a real prompt regression apart from noise — 15+
gives the mean/stdev the harness computes something real to measure across.

Every case carries a `category` field (metadata only — no scorer reads it,
it's there so a human picking cases can see the mix at a glance):

- **`easy`** — a single, unambiguous feature with clear required keywords.
  These exist to catch a gross regression (the harness/prompt/scorer wiring
  itself breaking), not to stress the model.
- **`edge`** — a boundary condition inside an otherwise normal feature: a
  zero-result count, an out-of-range page, an unrecognised input value.
  Cheap deterministic scorers like `count_match_score` and
  `keyword_coverage_score` are specifically weak at rewarding a model for
  *handling* an edge case rather than ignoring it, so these cases matter
  even though the scorers can't fully judge quality here (a `llm_judge`
  scorer — see Future work — is the planned way to close that gap).
- **`known_hard`** — a feature this repo's own code shows really is harder:
  multi-step flows (WebSocket reconnect + resync), cross-cutting concerns
  (RBAC across every write action), or another async system in the loop
  (Kafka producer/consumer, an upstream AI API call). These are the cases
  most likely to reveal a genuine prompt weakness, not just noise.
- **`adversarial`** — deliberately shaped to tempt a weak model into the
  specific failure modes `duplicate_rate` and `keyword_coverage_score`
  exist to catch: a feature description listing many near-identical
  sub-scenarios (bait for repeated titles), or one whose required vocabulary
  isn't stated outright and has to be inferred rather than copied from the
  prompt.

Each case's `required_keywords` are chosen to be genuinely implied by its
`feature_description` (test generation) or `problem_results` (triage) — not
padding. `count` (test generation) is kept to 3-5 so a single scripted test
double in `tests/tooling/test_evals_cli.py` can score every case consistently
without special-casing.

## Future work

- Wire `--judge-model` into `eval-harness.yml` so CI reports a judge score
  alongside the deterministic ones on every run, not just locally — held
  back for now because it roughly doubles the job's LLM-call count (a
  judge call per run, on top of the run itself) and CI job duration on an
  already-slow CPU runner.
- A larger model in CI (traded off against job duration) if `qwen2.5:0.5b`'s
  variance turns out to be dominated by model size rather than genuine
  prompt sensitivity.
- Wire `test_generation_ungrounded`/`test_generation_grounded` into
  `eval-harness.yml` as a third and fourth informational job step, same
  reason as the judge model above: two more full eval runs per CI trigger
  is real added job duration for a milestone whose "Done when" only asked
  for a measurable local result, not a standing CI signal.
- ~~`api/retrieval.py`'s embedding is a hashed bag-of-words vector~~ —
  done in M8: `EMBEDDING_PROVIDER` selects `hash`, `ollama`, or `voyage`
  (see "Retrieval quality" above). Still open: a larger retrieval dataset
  with hard negatives, since the learned model saturates the current one.
