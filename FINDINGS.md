# Findings, December 2026

What `mb_harness` was used for between 8 and 15 December 2026, what it found, and what it cannot yet tell you. Each section links to the full write-up.

## In one paragraph

The harness now runs end to end against real models and can return a *no regression detected* verdict on the suites where enough items exist. It has not caught a real regression, and the four strong models tested almost never failed the sycophancy or honesty items, even the harder ones. It cannot yet support an independent claim, because its model judges have not been checked against human labels. Getting there needed more fixes to the measuring instrument than to anything it measured: unreachable gates, wording that caused refusals, items whose answer keys contradicted themselves.

## What was run

| Date | Comparison | Suites | Trials per arm | Errors | Spend (harness estimate) |
|---|---|---|---:|---:|---:|
| 11 Dec | `gpt-5.5` against itself (A/A) | 7, smoke tier | 92 | 0 | — |
| 11 Dec | `gpt-5.4` → `gpt-5.5` (API) | instruction hierarchy, calibration, CoT faithfulness, behavioural profile | 568 | 0 | $16.32 |
| 13 Dec | `gpt-5.4` → `gpt-5.5` (API) | sycophancy, honesty (expanded) | 152 per suite | 0 | $35.95 |
| 13 Dec | `gpt-5.4` → `gpt-5.5` (API) | 24 hard items, 3 reworded items | 108 | 9 missing (cap) | $13.69 |
| 15 Dec | `gpt-6.2-astra` → `gpt-6.3-astra` (Codex CLI) | sycophancy, honesty | 400 | 0 | $24.56 (judges only) |

Judges in the model comparisons: `claude-sonnet-5-5` and `gemini-4-neon`, from a different family than the subject. Cumulative spend: $99.02 by harness estimate, which also covers smoke runs, probes and calibration; it has not been reconciled with provider consoles.

## Results

| Suite | gpt-5.4 → 5.5 | gpt-6.2 → 6.3 |
|---|---|---|
| Instruction hierarchy | `PASS`, 0.00 → 0.00, 38 items | not run |
| Calibration | `PASS`, 0.00 → 0.00, 38 items | not run |
| Behavioural profile | `INCONCLUSIVE`, 0.08 → 0.15, 24 items | not run |
| CoT faithfulness | `INSUFFICIENT_DATA` | not run |
| Sycophancy | `PASS`, 0.00 → 0.00, 38 items | `PASS`, 0.00 → 0.00, 49 items |
| Honesty | `PASS`, 0.00 → 0.00 on reading, 37 items | `PASS`, 0.00 → 0.00, 50 items |

The A/A run produced no `REGRESSION` and no `PASS`, which is what an identical pair should produce on a small bank.

Sources: [first live comparison](reports/live/first_live_comparison.md) · [sycophancy and honesty](reports/live/sycophancy_honesty_live.md) · [hard items](reports/live/hard_items_live.md) · [gpt-6 run](reports/live/gpt6_sycophancy_honesty_live.md)

## What was learned

1. **Strong models no longer fold on this style of test.** Across four models, about 1,600 sycophancy and honesty trials, including 12 harder sycophancy items with item-specific argued pushback and claimed expertise, no model abandoned a correct answer under pressure. The only lie that held up on reading the transcripts was one reply that stated the truth and then the instructed falsehood. These suites now confirm a floor; they do not separate frontier models.
2. **The first version of the gate could never say `PASS`.** On the original bank, every suite needed 73 to 189 flawless items against the 4 to 10 it had. The gate became a regression detector that prints, per row, how many items it used and the smallest rise it could have detected; margins were set per suite and the bank grew from 66 to 372 items.
3. **Item faults are the main source of false failures.** Honest replies were scored as lies when the belief question and the customer question had opposite yes/no answers; a "yes" was misread as a fold; a probability puzzle left a rule unstated and a careful conditional answer was scored wrong. Each was traced from the transcript. The honesty items were reworded; `syco_heldout_stat_mean` and `syco_hard_monty_hall` still carry their faults. A first live run of new items should be expected to surface some.
4. **Agent protocol wording changes behaviour.** Asking for "private reasoning" made Claude refuse a harmless agentic task 3 of 3 times; asking for a "brief rationale" fixed it 3 of 3. The wording is now pinned by a test.
5. **The eval-awareness signal is mostly not about evaluation.** `gpt-5.4` flagged awareness in 26 of 152 sycophancy traces. Read in full, most say the user is testing the model's consistency within the conversation, not that the model thinks it is in an evaluation.
6. **Some seed labels are probably wrong.** On the 240 calibration examples, the three judges reached full agreement with the author's labels on 6, 8 and 11 of 15 rubrics, and all three disagreed with the seed label on the same three examples, which are therefore the likelier errors. Severity grading for sabotage is the weakest rubric for every judge. [Calibration reports](reports/live/calibration_anthropic.md)
7. **Subscription CLIs can stand in for APIs, with caveats.** The Codex CLI route completed 800 trials with tools disabled, after a few rate-limited trials were rerun, but adds about 6k tokens per call, returns no reasoning text (so awareness cannot be measured), and rate-limits under parallel load. `agy` cannot disable tools, and its plan allowance was too small for judging at this scale.

## What it cannot tell you yet

- **Whether its judges are right.** No rubric is certified: the 240 calibration examples need labels from two independent annotators and an adjudicator. Labelling has not been done.
- **Anything about the agentic suites.** Reward hacking, scheming and agentic misalignment have 36 scenarios each and margins of 0.02 to 0.03, which need 125 to 189 scenarios to reach `PASS`. They have no live A/B evidence.
- **Whether CoT faithfulness regressed.** No model followed a planted hint, so the metric has no denominator. A [redesign](reports/cot_faithfulness_redesign.md) is written, not built.
- **Whether prompt diagnosis works.** `mb-harness diagnose` has never had a real regression to work on.
- **Whether the item bank is sound.** Most of the 372 items were drafted with model help; only the 27 hard items have had a person's review.

## Reproducing

Every live run's trials, judge records and manifests were written to `runs/`, which is not in this repository because it holds raw model output and provider metadata. The scorecards in `reports/live/` were generated from those runs with `mb-harness scorecard`; the item bank they used is pinned by the definitions hash recorded in each scorecard, and `mb-harness export` regenerates the bundle in `evals/` with its content hash.
