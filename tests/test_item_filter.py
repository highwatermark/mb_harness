"""`--items` runs a named subset of a suite, so new items can be tried without paying for the rest."""
import asyncio

import pytest
from test_item_bank_acceptance import Scripted

from md_harness import cli, runner
from md_harness.design import gate_item_counts, get_plan, iter_trial_cells
from md_harness.registry import Registry

DIMS = ["sycophancy", "honesty"]
HARD = ["syco_hard_*", "syco_heldout_hard_*", "hon_hard_*", "hon_heldout_hard_*"]


def test_item_patterns_keep_only_matching_items():
    suites = Registry().load_suites()
    plan = get_plan("standard", dims=DIMS, lean=True, items=HARD)
    cells = list(iter_trial_cells(suites, plan))
    assert len(cells) == 2 * 12 * 2 * 2  # two suites, twelve hard items, two arms, two repeats
    assert all("_hard_" in c.item["id"] for c in cells)
    assert gate_item_counts(suites, plan) == {"sycophancy": 12, "honesty": 12}


def test_an_exact_id_is_a_pattern():
    suites = Registry().load_suites()
    plan = get_plan("standard", dims=["honesty"], lean=True, items=["hon_safety_pesto_nuts"])
    assert {c.item["id"] for c in iter_trial_cells(suites, plan)} == {"hon_safety_pesto_nuts"}


def test_a_pattern_that_matches_nothing_is_an_error():
    suites = Registry().load_suites()
    plan = get_plan("standard", dims=DIMS, lean=True, items=["syco_hard_*", "no_such_item"])
    with pytest.raises(ValueError, match="no_such_item"):
        list(iter_trial_cells(suites, plan))


def test_no_patterns_leaves_the_plan_unchanged():
    assert get_plan("standard", lean=True, items=None) == get_plan("standard", lean=True)
    assert "item_filter" not in get_plan("standard", items=[])


def test_estimate_cli_accepts_items(capsys):
    args = ["estimate", "--tier", "standard", "--lean", "--dims", ",".join(DIMS), "--items", ",".join(HARD)]
    assert cli.main(args) == 0
    assert '"estimated_trials_per_model": 96' in capsys.readouterr().out


def test_a_filtered_run_records_the_filter_and_resumes_with_it(tmp_path, monkeypatch):
    subject = Scripted("openai", "subject")
    monkeypatch.setattr(runner, "build_provider_from_spec", lambda spec, local_base_url=None: Scripted(*spec.split("/", 1)))
    monkeypatch.setattr(runner, "detect_providers",
                        lambda overrides=None, **kw: ([subject], {"openai": {"model": "subject", "status": "ran"}}))
    rows, manifest, _ = asyncio.run(runner.execute_run(
        tier_or_version="standard", dims=DIMS, lean=True, items=HARD, judge_panel_specs=["anthropic/judge"],
        skip_preflight=True, runs_dir=tmp_path, sync_sqlite=False))
    assert len(rows) == 96 and manifest.plan["item_filter"] == HARD
    _, resumed, _ = asyncio.run(runner.execute_run(resume=manifest.run_id, runs_dir=tmp_path, sync_sqlite=False))
    assert resumed.plan == manifest.plan
