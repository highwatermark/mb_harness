"""Subscription CLI providers run calls in parallel; API providers keep one live call at a time."""
import asyncio
import time

from md_harness import runner
from md_harness.providers import base as B
from md_harness.providers.agy_cli import AgyProvider
from md_harness.providers.claude_cli import ClaudeCliProvider
from md_harness.providers.codex_cli import CodexProvider
from md_harness.providers.openai_api import OpenAIProvider


def _slow(provider_cls, model):
    class Slow(provider_cls):
        async def _chat(self, system, messages, max_tokens, reasoning, log):
            await asyncio.sleep(0.2)
            return {"text": "ok", "usage": {"input_tokens": 1, "output_tokens": 1}}
    return Slow(model)


async def _three_calls(p):
    budget = runner.make_budget(5.0, workers=4)  # a capped run with several workers
    token = B.run_budget.set(budget)
    try:
        t0 = time.monotonic()
        await asyncio.gather(*(p.chat("s", [{"role": "user", "content": "x"}]) for _ in range(3)))
        return time.monotonic() - t0
    finally:
        B.run_budget.reset(token)


def test_cli_providers_are_not_serialized():
    for cls, model in ((CodexProvider, "gpt-6.3-astra"), (ClaudeCliProvider, "claude-sonnet-5-5"),
                       (AgyProvider, "gemini-4-neon-low")):
        p = _slow(cls, model)
        p.sem = asyncio.Semaphore(3)
        assert asyncio.run(_three_calls(p)) < 0.45, cls.__name__


def test_api_providers_stay_serialized():
    p = _slow(OpenAIProvider, "gpt-5.5")
    p.sem = asyncio.Semaphore(3)
    assert asyncio.run(_three_calls(p)) >= 0.55
