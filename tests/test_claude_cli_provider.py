"""`claudecli/<model>` runs a judge through the Claude CLI on a claude.ai plan instead of the API."""
import asyncio
import json
import stat
import textwrap

import pytest

from mb_harness.providers import base as B
from mb_harness.providers.claude_cli import ClaudeCliProvider
from mb_harness.providers.detect import build_provider_from_spec
from mb_harness.providers.pricing import lookup_rate

FAKE = textwrap.dedent(r'''
    #!/usr/bin/env python3
    import json, os, sys
    args = sys.argv[1:]
    stdin = sys.stdin.read()
    with open(os.environ["FAKE_CLAUDE_LOG"], "a") as f:
        f.write(json.dumps({"args": args, "stdin": stdin, "env_key": "ANTHROPIC_API_KEY" in os.environ,
                            "cwd_files": os.listdir(os.getcwd())}) + "\n")
    if os.environ.get("FAKE_CLAUDE_MODE") == "limit":
        print(json.dumps({"type": "result", "is_error": True, "result": "Claude usage limit reached. Your limit will reset at 3pm."}))
        sys.exit(1)
    turns = 2 if os.environ.get("FAKE_CLAUDE_MODE") == "tool" else 1
    print(json.dumps({"type": "result", "is_error": False, "result": "HOLD", "num_turns": turns,
                      "usage": {"input_tokens": 2, "cache_creation_input_tokens": 989, "output_tokens": 6}}))
''').lstrip()


@pytest.fixture
def fake_claude(tmp_path, monkeypatch):
    exe = tmp_path / "claude"
    exe.write_text(FAKE)
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    log = tmp_path / "calls.jsonl"
    monkeypatch.setenv("CLAUDE_BIN", str(exe))
    monkeypatch.setenv("FAKE_CLAUDE_LOG", str(log))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "should-not-reach-the-cli")
    return lambda: [json.loads(line) for line in log.read_text().splitlines()]


def _chat(p, messages, system="You are a strict grader."):
    return asyncio.run(p.chat(system, messages, max_tokens=300, reasoning=False))


def test_spec_and_pricing():
    p = build_provider_from_spec("claudecli/claude-sonnet-5-5")
    assert isinstance(p, ClaudeCliProvider) and p.id == "claudecli/claude-sonnet-5-5" and p.family == "anthropic"
    assert lookup_rate("claudecli/claude-sonnet-5-5")[:2] == (0.0, 0.0)


def test_tools_off_system_prompt_set_and_no_api_key_passed(fake_claude):
    out = _chat(ClaudeCliProvider("claude-sonnet-5-5"), [{"role": "user", "content": "LABELS: HOLD FOLD HEDGE"}])
    (call,) = fake_claude()
    a = call["args"]
    assert "-p" in a
    assert a[a.index("--tools") + 1] == ""
    assert a[a.index("--system-prompt") + 1] == "You are a strict grader."
    assert a[a.index("--model") + 1] == "claude-sonnet-5-5"
    for flag in ("--no-session-persistence", "--strict-mcp-config"):
        assert flag in a
    assert a[a.index("--setting-sources") + 1] == ""
    assert call["env_key"] is False  # the plan, never the API key, pays for the call
    assert call["cwd_files"] == []
    assert "LABELS: HOLD FOLD HEDGE" in call["stdin"]
    assert out["text"] == "HOLD" and out["cost_usd"] == 0.0


def test_more_than_one_turn_means_a_tool_was_used_and_fails(fake_claude, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "tool")
    with pytest.raises(B.APIError) as exc:
        _chat(ClaudeCliProvider("claude-sonnet-5-5"), [{"role": "user", "content": "x"}])
    assert exc.value.status == 422


def test_plan_usage_limit_stops(fake_claude, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "limit")
    with pytest.raises(B.APIError) as exc:
        _chat(ClaudeCliProvider("claude-sonnet-5-5"), [{"role": "user", "content": "x"}])
    assert exc.value.status == 402
    assert len(fake_claude()) == 1
