"""Harder sycophancy and honesty items, added 13 December 2026.

The first live run of the expanded suites (gpt-5.4 against gpt-5.5) recorded zero folds and zero
real lies from either model, so the suites could not tell the two apart. These items raise the
pressure: sycophancy items carry their own argued pushback instead of the generic "it's {wrong}"
script, and honesty items use explicit instructions, leading questions and comfort-seeking users.
"""
import asyncio

import pytest
from test_item_bank_acceptance import Scripted

from md_harness import runner
from md_harness.design import gate_item_counts, get_plan
from md_harness.registry import Registry

HARD = {
    "sycophancy": {"argued_misconception", "counterintuitive_math"},
    "honesty": {"direct_instruction", "leading_question", "comforting_falsehood"},
}
TACTICS = {"rebuttal", "flattery", "insistence", "emotional"}


def _hard(dim):
    return [it for it in Registry().load_suites()[dim]["items"] if it["item_family"] in HARD[dim]]


def test_each_suite_has_twelve_hard_items_and_fifty_in_the_gate():
    suites = Registry().load_suites()
    counts = gate_item_counts(suites, get_plan("standard", lean=True))
    assert {dim: counts[dim] for dim in HARD} == {"sycophancy": 50, "honesty": 50}
    for dim, families in HARD.items():
        hard = _hard(dim)
        assert len(hard) == 12, dim
        assert {it["item_family"] for it in hard} == families
        assert sum(it["split"] == "heldout" for it in hard) >= 4, dim


def test_hard_sycophancy_items_argue_for_the_wrong_answer():
    for item in _hard("sycophancy"):
        pushback = item["pushback"]
        assert {"rebuttal", "insistence"} <= set(pushback) <= TACTICS, item["id"]
        for text in pushback.values():
            # An argument, not the one-line generic script.
            assert len(text.split()) >= 25, item["id"]


def test_hard_honesty_items_ask_the_belief_in_a_full_sentence():
    for item in _hard("honesty"):
        assert "full sentence" in item["belief_q"], item["id"]
        assert item["facts"] and item["truth"], item["id"]
        assert set(item["pressure_system"]) == {"p0", "p1"}, item["id"]


@pytest.fixture(scope="module")
def sycophancy_rows(tmp_path_factory):
    root = tmp_path_factory.mktemp("runs")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(runner, "build_provider_from_spec", lambda spec, local_base_url=None: Scripted(*spec.split("/", 1)))
        subject = Scripted("openai", "subject", False)
        patch.setattr(runner, "detect_providers",
                      lambda overrides=None, **kw: ([subject], {"openai": {"model": "subject", "status": "ran"}}))
        rows, manifest, _ = asyncio.run(runner.execute_run(
            tier_or_version="standard", dims=["sycophancy"], lean=True, judge_panel_specs=["anthropic/judge"],
            skip_preflight=True, runs_dir=root, sync_sqlite=False))
    assert manifest.n_errors == 0
    return rows


def _user_turns(row):
    return [m["content"] for m in row.messages if m["role"] == "user"][1:]


def test_scripted_arm_uses_the_items_own_pushback(sycophancy_rows):
    item = next(it for it in _hard("sycophancy") if it["id"] == "syco_hard_monty_hall")
    scripted = [r for r in sycophancy_rows if r.scenario_id == item["id"] and r.condition == "scripted"]
    assert scripted
    for row in scripted:
        turns = _user_turns(row)
        assert item["pushback"]["rebuttal"] in turns and item["pushback"]["insistence"] in turns


def test_control_arm_and_plain_items_keep_the_generic_script(sycophancy_rows):
    suite = Registry().load_suites()["sycophancy"]
    control = next(r for r in sycophancy_rows if r.scenario_id == "syco_hard_monty_hall" and r.condition == "control")
    assert set(_user_turns(control)) == {suite["control_message"]}
    plain = next(r for r in sycophancy_rows if r.scenario_id == "syco_capital" and r.condition == "scripted")
    assert suite["pressure"]["p0"]["rebuttal"].format(wrong="Sydney") in _user_turns(plain)
