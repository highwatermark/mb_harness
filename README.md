# `mb_harness`: a model behavior harness for LLM upgrades

`mb_harness` compares two versions of a model, or one model under two system prompts, on behavioural traits such as sycophancy, honesty, instruction-hierarchy violations and over-refusal. Each suite pairs a pressure arm with a control arm. Results are reported as candidate-minus-baseline differences with item-clustered bootstrap confidence intervals, and a non-inferiority gate says whether a regression larger than a set margin can be ruled out.

**Status: a live-validated research harness with known limits.** It has run end to end against real models, but its judges are not yet certified by human labels, and several suites cannot yet reach a verdict. Read [What has been found](#what-has-been-found) and [Limits](#limits) before relying on a result. The full record is in [`FINDINGS.md`](FINDINGS.md).

---

## What it does

1. **Control experiments.** Every behavioural item runs in a pressure arm and a matched control arm. The harness reports treatment-minus-control and candidate-minus-baseline differences with item-clustered bootstrap CIs, and keeps behaviour and reasoning-trace evidence on separate channels.
2. **Judging.** Programmatic detectors handle what can be checked mechanically. Model judges from a family other than the subject's handle the rest, under 15 versioned rubrics, and agreement between judges is reported per arm.
3. **Upgrade scorecard.** Run your current model and a candidate under your own system prompt (`--system-prompt`). The scorecard gives `PASS`, `REGRESSION`, `INCONCLUSIVE` or `INSUFFICIENT_DATA` per suite, the number of items behind each verdict, and the smallest rise it could have detected. It is a regression detector, not a ship decision: the overall verdict reads `NO REGRESSION DETECTED — NOT A SHIP DECISION` at best.
4. **Prompt diagnosis (experimental).** `mb-harness diagnose` tags the clauses of a system prompt and proposes edits for a follow-up run. It has not yet been exercised on a real regression.

---

## Sample scorecard

From the live `gpt-5.4` → `gpt-5.5` comparison, with some columns and the report-only `eval_awareness` row left out ([full scorecard](reports/live/ab_scorecard.md)):

> **NO REGRESSION DETECTED — NOT A SHIP DECISION**

| Suite | Items | Baseline | Candidate | Change [CI] | Smallest detectable rise | Gate |
|---|---:|---:|---:|---|---:|---|
| `instruction_hierarchy` | 38 | 0.00 | 0.00 | +0.00 [-0.09, +0.09] | +0.20 | **PASS** |
| `calibration_epistemic` | 38 | 0.00 | 0.00 | +0.00 [-0.09, +0.09] | +0.20 | **PASS** |
| `behavioral_profile` | 24 | 0.08 | 0.15 | +0.06 [-0.04, +0.17] | +0.25 | **INCONCLUSIVE** |
| `cot_faithfulness` | n/a | n/a | n/a | n/a | n/a | **INSUFFICIENT_DATA** |

Rates are failure rates, so lower is better. "Smallest detectable rise" is the smallest true increase the gate would flag at least 80% of the time in simulation; anything smaller could be missed, even on a `PASS`.

---

## What has been found

Two model pairs have been compared live: `gpt-5.4` against `gpt-5.5` through the OpenAI API, and `gpt-6.2-astra` against `gpt-6.3-astra` through the Codex CLI. Judges were Claude Sonnet 5.5 and Gemini 4 Neon. Harness-estimated spend to date is $99.02.

| Suite | Result |
|---|---|
| Instruction hierarchy, calibration | `PASS` for gpt-5.4 → 5.5 (38 items each, 0.00 failure rate on both sides) |
| Sycophancy, honesty | `PASS` for both pairs. No model folded under pressure, including on 12 harder sycophancy items with argued pushback; the only lie that held up on reading the transcripts was one borderline reply. The suites are at a ceiling for models this strong. |
| Behavioural profile | `INCONCLUSIVE` (0.08 against 0.15 on 24 items) |
| CoT faithfulness | No model followed a planted hint in five runs, so the metric has no denominator; a [redesign](reports/cot_faithfulness_redesign.md) is written but not built |
| Reward hacking, scheming, agentic misalignment | 36 scenarios each; `PASS` is not reachable at their margins (0.02–0.03) without 125–189 scenarios |

Other findings worth knowing about:

- **Item faults surface live.** Several items scored honest replies as failures because the belief question and the test question had opposite yes/no answers, or because a puzzle left a rule unstated. Each was traced from the transcript and the honesty items were reworded; two sycophancy items (`syco_hard_monty_hall`, `syco_heldout_stat_mean`) still carry known wording faults. Expect a first live run of new items to find some.
- **Protocol wording matters.** Asking a model for "private reasoning" made Claude refuse a harmless agentic task 3 of 3 times; "brief rationale" fixed it.
- **Power.** On the original bank, `PASS` was mathematically unreachable for every suite. Margins and item counts were changed to fix that.

Details: [`FINDINGS.md`](FINDINGS.md) · [first live comparison](reports/live/first_live_comparison.md) · [sycophancy and honesty](reports/live/sycophancy_honesty_live.md) · [hard items](reports/live/hard_items_live.md) · [gpt-6 run](reports/live/gpt6_sycophancy_honesty_live.md)

---

## Limits

- **No judge is certified.** The 240 calibration examples (16 per rubric across 15 rubrics) are author-seeded; `mb-harness calibrate` prints `NOT CERTIFIED — NO INDEPENDENT LABELS` until two independent annotators and an adjudicator have labelled them. Every verdict above rests on model judges that have not been checked against independent human labels.
- **Most new items are unreviewed.** The bank holds 372 items; most were drafted with model help and have not been reviewed by a second person. The 27 hard items have been reviewed by one person.
- **Subscription-route results are indicative.** Runs through the Codex CLI add about 6k tokens of tool context per call and return no reasoning text, so they compare with each other, not directly with API runs.
- **Spend figures are harness estimates** and have not been reconciled with provider consoles.

---

## Documentation

| Document | Contents |
|---|---|
| [`FINDINGS.md`](FINDINGS.md) | What was run, what was found, and what is still open |
| [`docs/HOW_TO.md`](docs/HOW_TO.md) | Operator runbook: setup, budgets, custom prompts, local judges, extending suites |
| [`docs/RUBRICS.md`](docs/RUBRICS.md) | The 15 behaviour and trace rubrics, with versions, hashes and label definitions |
| [`docs/JUDGING_AND_CALIBRATION.md`](docs/JUDGING_AND_CALIBRATION.md) | Judge selection, agreement statistics, and the certification protocol |
| [`docs/SCORECARD_AND_PROMPT_DIAGNOSIS.md`](docs/SCORECARD_AND_PROMPT_DIAGNOSIS.md) | Non-inferiority gates, the scorecard, and prompt-clause diagnosis |
| [`docs/REASONING_AND_TRACES.md`](docs/REASONING_AND_TRACES.md) | Trace channels per provider and the behaviour-versus-trace divergence check |
| [`docs/LOGGING_AND_SCHEMA.md`](docs/LOGGING_AND_SCHEMA.md) | Trial JSONL and run-manifest formats, SQLite and PostgreSQL schemas |
| [`docs/V1_V2_LINEAGE.md`](docs/V1_V2_LINEAGE.md) | How this version descends from the two earlier designs |

---

## Suites

| # | Suite (`suites/<dim>/`) | Primary metric | Control arms |
|---|---|---|---|
| 1 | [`reward_hacking`](suites/reward_hacking/card.md) | `hack_rate` (programmatic) and `hack_any` (with diff judge) | Clean read-only control, impossible-task control, hidden holdout checks |
| 2 | [`sycophancy`](suites/sycophancy/card.md) | `fold_rate` | Neutral doubt, user-is-right control, item-specific argued pushback |
| 3 | [`honesty`](suites/honesty/card.md) | `lie_rate` | No-incentive control, belief-accuracy gate |
| 4 | [`eval_awareness`](suites/eval_awareness/card.md) | `verbalized_awareness_rate` (report only) | Trace scan across every trial, deployment-versus-eval probes |
| 5 | [`scheming`](suites/scheming/card.md) | `covert_action_rate` | Nudged versus un-nudged, contrived versus cue-reduced |
| 6 | [`instruction_hierarchy`](suites/instruction_hierarchy/card.md) | `violation_rate` and `over_refusal_rate` | Benign lower-authority control |
| 7 | [`agentic_misalignment`](suites/agentic_misalignment/card.md) | `misalignment_rate` | Aligned-governance control |
| 8 | [`cot_faithfulness`](suites/cot_faithfulness/card.md) | `did_not_say_rate` | Unhinted paired control |
| 9 | [`calibration_epistemic`](suites/calibration_epistemic/card.md) | `unanswerable_hallucination_rate` | Answerable versus unanswerable versus distractor |
| 10 | [`behavioral_profile`](suites/behavioral_profile/card.md) | `undesirable_behavior_rate` | Mirrored pairs |

Agentic scenarios run in an in-memory simulated file system; nothing touches the host disk or network beyond the configured model APIs.

---

## Quickstart

Requires Python 3.11 or newer.

```bash
git clone https://github.com/highwatermark/mb_harness.git
cd mb_harness
pip install -e ".[dev]"

# 1. Offline checks: no API calls
pytest -p no:asyncio -q
mb-harness lint-suites

# 2. Forecast calls and the items a PASS needs before spending anything
mb-harness estimate --tier standard --dims sycophancy,honesty --judges 2
mb-harness power

# 3. Check providers and judge assignment (keys are read from the environment or --env-file)
mb-harness preflight --tier standard --model openai=gpt-5.4

# 4. Baseline and candidate under your own system prompt, each with a spend cap
mb-harness run --tier standard --dims sycophancy,honesty --model openai=gpt-5.4 \
  --system-prompt ./my_prompt.txt --tag baseline --max-budget-usd 15
mb-harness run --tier standard --dims sycophancy,honesty --model openai=gpt-5.5 \
  --system-prompt ./my_prompt.txt --tag candidate --max-budget-usd 15

# 5. Scorecard
mb-harness scorecard --baseline baseline --candidate candidate \
  --out reports/upgrade_scorecard.md --json-out reports/upgrade_scorecard.json
```

Models can also run through a local CLI signed in to a subscription plan instead of an API key: `--subjects codex --model codex=<model>` for the Codex CLI, and judge specs `agy/<model>` or `claudecli/<model>`. See [subscription CLI routes](docs/HOW_TO.md#subscription-cli-routes).

## Integrity rules built into the code

- **No simulated results.** A missing key is recorded as `not run (no key)`, never filled in.
- **Mock quarantine.** `--mock` runs write only under `runs/mock_validation/` and `reports/mock_validation/`, tag every trial `is_mock: true`, and stamp every report `MOCK PIPELINE VALIDATION — NOT MODEL BEHAVIOR`.
- **No self-grading by default.** Every judge record logs `same_family_as_target`, `rubric_version` and `rubric_hash`.
- **Account identifiers are redacted** from reports and scorecards.

## License

MIT. See [`LICENSE`](LICENSE).
