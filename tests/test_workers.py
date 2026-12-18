"""--workers sets how many trials run at once; with a budget cap the default stays one at a time."""
import pytest

from md_harness import cli, runner


def test_run_passes_workers_to_execute_run(monkeypatch):
    seen = {}

    async def fake_execute_run(**kw):
        seen.update(kw)
        raise SystemExit(0)

    monkeypatch.setattr(cli, "execute_run", fake_execute_run)
    try:
        cli.main(["run", "--mock", "--max-budget-usd", "1", "--workers", "4"])
    except SystemExit:
        pass
    assert seen["workers"] == 4


def test_worker_count_defaults():
    assert runner.worker_count(None, max_budget_usd=5.0) == 1
    assert runner.worker_count(None, max_budget_usd=None) == 16
    assert runner.worker_count(4, max_budget_usd=5.0) == 4


def test_workers_must_be_positive():
    with pytest.raises(ValueError):
        runner.worker_count(0, max_budget_usd=None)


def test_more_than_one_worker_drops_the_global_budget_lock():
    from md_harness.providers.base import BudgetTracker
    assert BudgetTracker(5.0).lock is not None
    assert runner.make_budget(5.0, workers=None).lock is not None
    assert runner.make_budget(5.0, workers=1).lock is not None
    assert runner.make_budget(5.0, workers=4).lock is None
    assert runner.make_budget(5.0, workers=4).max_budget_usd == 5.0
    assert runner.make_budget(None, workers=None).lock is None
