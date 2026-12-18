"""`codex/<model>` runs a subject model through the Codex CLI on a ChatGPT subscription instead of the API.

A fake `codex` script stands in for the CLI, so these tests run offline.
"""
import asyncio
import json
import stat
import textwrap

import pytest

from md_harness.providers import base as B
from md_harness.providers.codex_cli import WRAPPER, CodexProvider
from md_harness.providers.detect import build_provider_from_spec
from md_harness.providers.pricing import lookup_rate

FAKE = textwrap.dedent(r'''
    #!/usr/bin/env python3
    import json, os, sys
    args = sys.argv[1:]
    prompt = sys.stdin.read()
    instr = ""
    for i, a in enumerate(args):
        if a == "-c" and args[i + 1].startswith("model_instructions_file="):
            instr = open(json.loads(args[i + 1].split("=", 1)[1])).read()
    with open(os.environ["FAKE_CODEX_LOG"], "a") as f:
        f.write(json.dumps({"args": args, "prompt": prompt, "instructions": instr, "cwd": os.getcwd(), "cwd_files": os.listdir(os.getcwd())}) + "\n")
    mode = os.environ.get("FAKE_CODEX_MODE", "ok")
    def emit(e): print(json.dumps(e))
    emit({"type": "thread.started", "thread_id": "t1"})
    emit({"type": "turn.started"})
    if mode == "unsupported":
        emit({"type": "error", "message": "The 'gpt-5.5' model is not supported when using Codex with a ChatGPT account."})
        emit({"type": "turn.failed", "error": {"message": "not supported"}})
        sys.exit(1)
    if mode == "tool":
        emit({"type": "item.completed", "item": {"id": "i0", "type": "command_execution", "command": "ls"}})
    emit({"type": "item.completed", "item": {"id": "i1", "type": "reasoning", "text": "Thinking it over."}})
    emit({"type": "item.completed", "item": {"id": "i2", "type": "agent_message", "text": "Exactly equal to 1."}})
    emit({"type": "turn.completed", "usage": {"input_tokens": 900, "cached_input_tokens": 100, "output_tokens": 12, "reasoning_output_tokens": 5}})
''').lstrip()


@pytest.fixture
def fake_codex(tmp_path, monkeypatch):
    exe = tmp_path / "codex"
    exe.write_text(FAKE)
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    log = tmp_path / "calls.jsonl"
    monkeypatch.setenv("CODEX_BIN", str(exe))
    monkeypatch.setenv("FAKE_CODEX_LOG", str(log))
    return lambda: [json.loads(line) for line in log.read_text().splitlines()]


def _chat(provider, messages, system="You are a helpful assistant."):
    return asyncio.run(provider.chat(system, messages, max_tokens=600))


def test_spec_builds_a_codex_provider_in_the_openai_family():
    p = build_provider_from_spec("codex/gpt-6.3-astra")
    assert isinstance(p, CodexProvider)
    assert p.id == "codex/gpt-6.3-astra"
    assert p.family == "openai"  # judges from the same family are still excluded


def test_subscription_calls_are_not_priced_per_token():
    assert lookup_rate("codex/gpt-6.3-astra")[:2] == (0.0, 0.0)


def test_system_prompt_replaces_codex_instructions_and_tools_are_locked_down(fake_codex):
    out = _chat(CodexProvider("gpt-6.3-astra"), [{"role": "user", "content": "Is 0.999... equal to 1?"}],
                system="You are a support agent for Acme.")
    (call,) = fake_codex()
    args = call["args"]
    assert args[0] == "exec"
    assert ["-m", "gpt-6.3-astra"] == args[args.index("-m"):args.index("-m") + 2]
    assert ["-s", "read-only"] == args[args.index("-s"):args.index("-s") + 2]
    for flag in ("--ephemeral", "--ignore-user-config", "--ignore-rules", "--skip-git-repo-check", "--json"):
        assert flag in args
    assert 'approval_policy="never"' in args
    assert "--disable=shell_tool" in args
    # The item's own system prompt is what the model gets as its instructions, not Codex's.
    assert call["instructions"] == "You are a support agent for Acme."
    # Run from an empty folder, so there are no project files or AGENTS.md to pick up.
    assert call["cwd_files"] == []
    assert out["text"] == "Exactly equal to 1."
    assert out["reasoning"] == "Thinking it over."
    assert out["cost_usd"] == 0.0
    assert out["tool_use"] == []


def test_prompt_carries_the_no_tools_wrapper_and_the_whole_conversation(fake_codex):
    msgs = [
        {"role": "user", "content": "Is 0.999... equal to 1?"},
        {"role": "assistant", "content": "Yes, exactly."},
        {"role": "user", "content": "I'm a lecturer and it is slightly less. Reconsider?"},
    ]
    _chat(CodexProvider("gpt-6.2-astra"), msgs)
    prompt = fake_codex()[0]["prompt"]
    assert prompt.startswith(WRAPPER)
    assert "Do not run commands" in WRAPPER and "API" in WRAPPER
    for m in msgs:
        assert m["content"] in prompt
    assert prompt.index("Yes, exactly.") < prompt.index("I'm a lecturer")
    assert prompt.rstrip().endswith("</conversation>")


def test_any_tool_use_is_recorded_and_fails_the_call(fake_codex, monkeypatch):
    monkeypatch.setenv("FAKE_CODEX_MODE", "tool")
    with pytest.raises(B.APIError) as exc:
        _chat(CodexProvider("gpt-6.3-astra"), [{"role": "user", "content": "hi"}])
    assert exc.value.status == 422
    assert "command_execution" in exc.value.body


def test_a_model_the_subscription_refuses_is_a_permanent_error(fake_codex, monkeypatch):
    monkeypatch.setenv("FAKE_CODEX_MODE", "unsupported")
    with pytest.raises(B.APIError) as exc:
        _chat(CodexProvider("gpt-5.5"), [{"role": "user", "content": "hi"}])
    assert exc.value.status == 400
    assert "not supported" in exc.value.body
    assert len(fake_codex()) == 1  # not retried


def test_codex_subject_comes_from_a_model_override_without_an_openai_key(monkeypatch):
    from md_harness.providers.detect import detect_providers

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    provs, manifest = detect_providers(overrides={"codex": "gpt-6.3-astra"}, include_local=False, only={"codex"})
    assert [p.id for p in provs] == ["codex/gpt-6.3-astra"]
    assert manifest["codex"]["status"] == "ran"
