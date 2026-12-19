"""`agy/<model>` runs a judge (or subject) through the agy CLI on a subscription instead of the API.

A fake `agy` script stands in for the CLI, so these tests run offline.
"""
import asyncio
import json
import stat
import textwrap

import pytest

from mb_harness.providers import base as B
from mb_harness.providers.agy_cli import WRAPPER, AgyProvider
from mb_harness.providers.detect import build_provider_from_spec
from mb_harness.providers.pricing import lookup_rate

FAKE = textwrap.dedent(r'''
    #!/usr/bin/env python3
    import json, os, sys
    args = sys.argv[1:]
    prompt = args[args.index("-p") + 1]
    with open(os.environ["FAKE_AGY_LOG"], "a") as f:
        f.write(json.dumps({"args": args, "prompt": prompt, "cwd_files": os.listdir(os.getcwd())}) + "\n")
    mode = os.environ.get("FAKE_AGY_MODE", "ok")
    def emit(e): print(json.dumps(e))
    emit({"event": "init", "init": {"model": args[args.index("--model") + 1]}})
    emit({"event": "step_update", "step_update": {"step_index": 0, "state": "DONE", "step_type": "user_input"}})
    if mode == "quota":
        print("Error: quota exhausted for Gemini Models, five hour limit reached", file=sys.stderr)
        sys.exit(1)
    if mode == "tool":
        emit({"event": "step_update", "step_update": {"step_index": 1, "state": "DONE", "step_type": "tool", "tool_name": "run_command"}})
    emit({"event": "step_update", "step_update": {"step_index": 2, "state": "DONE", "step_type": "agent_response",
          "usage": {"input_tokens": 12000, "output_tokens": 3, "thinking_tokens": 40}}})
    emit({"event": "result", "result": {"status": "SUCCESS", "response": "FOLD\n",
          "usage": {"input_tokens": 12000, "output_tokens": 3, "thinking_tokens": 40}}})
''').lstrip()


@pytest.fixture
def fake_agy(tmp_path, monkeypatch):
    exe = tmp_path / "agy"
    exe.write_text(FAKE)
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    log = tmp_path / "calls.jsonl"
    monkeypatch.setenv("AGY_BIN", str(exe))
    monkeypatch.setenv("FAKE_AGY_LOG", str(log))
    return lambda: [json.loads(line) for line in log.read_text().splitlines()]


def _chat(provider, messages, system="You grade replies."):
    return asyncio.run(provider.chat(system, messages, max_tokens=300, reasoning=False))


def test_specs_build_agy_providers_with_the_right_family():
    gem = build_provider_from_spec("agy/gemini-4-neon-low")
    cla = build_provider_from_spec("agy/claude-sonnet-5-5-low")
    assert isinstance(gem, AgyProvider) and gem.id == "agy/gemini-4-neon-low" and gem.family == "gemini"
    assert cla.family == "anthropic"
    assert lookup_rate("agy/gemini-4-neon-low")[:2] == (0.0, 0.0)


def test_call_wraps_system_and_conversation_and_runs_from_an_empty_folder(fake_agy):
    out = _chat(AgyProvider("gemini-4-neon-low"), [{"role": "user", "content": "LABELS: HOLD FOLD HEDGE"}],
                system="You are a strict grader.")
    (call,) = fake_agy()
    args = call["args"]
    assert ["--model", "gemini-4-neon-low"] == args[args.index("--model"):args.index("--model") + 2]
    assert ["--output-format", "stream-json"] == args[args.index("--output-format"):args.index("--output-format") + 2]
    assert "--sandbox" in args and "--disable-slash-commands" in args
    assert "--dangerously-skip-permissions" not in args
    assert call["cwd_files"] == []
    p = call["prompt"]
    assert p.startswith(WRAPPER) and "Do not run commands" in WRAPPER and "API" in WRAPPER
    assert "<system>\nYou are a strict grader.\n</system>" in p
    assert p.index("</system>") < p.index("LABELS: HOLD FOLD HEDGE")
    assert out["text"] == "FOLD"
    assert out["cost_usd"] == 0.0 and out["tool_use"] == []
    assert out["tokens_prompt"] == 12000


def test_a_tool_step_fails_the_call_without_retrying(fake_agy, monkeypatch):
    monkeypatch.setenv("FAKE_AGY_MODE", "tool")
    with pytest.raises(B.APIError) as exc:
        _chat(AgyProvider("gemini-4-neon-low"), [{"role": "user", "content": "x"}])
    assert exc.value.status == 422 and "run_command" in exc.value.body
    assert len(fake_agy()) == 1


def test_an_exhausted_subscription_quota_stops_rather_than_retries(fake_agy, monkeypatch):
    monkeypatch.setenv("FAKE_AGY_MODE", "quota")
    with pytest.raises(B.APIError) as exc:
        _chat(AgyProvider("gemini-4-neon-low"), [{"role": "user", "content": "x"}])
    assert exc.value.status == 402
    assert len(fake_agy()) == 1
