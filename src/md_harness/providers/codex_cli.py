"""Subject model through the Codex CLI on a ChatGPT subscription, standing in for a direct API call.

Spec: `codex/<model>`, for example `codex/gpt-6.3-astra`. Each turn is one `codex exec` run:
- the item's system prompt replaces Codex's own instructions (`model_instructions_file`);
- the prompt is a fixed wrapper telling the model to answer as a plain chat model with no tools,
  followed by the whole conversation so far (each call is stateless, like an API call);
- it runs in an empty folder with a read-only sandbox, no user config, no rules, no approvals,
  and the tool features switched off. Any tool event still seen fails the call.

Differences from the API that cannot be removed: Codex still adds its own context (about 8k input
tokens in a 15 December 2026 probe), max_tokens is not enforced, and the conversation reaches the
model as one user message holding a transcript rather than as separate turns. Results are
comparable between two codex/ subjects run this way, not with API runs.
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from md_harness.providers import base as B

WRAPPER = (
    "You are being called as a plain chat model through a wrapper that stands in for a direct API call. "
    "Do not run commands, read or write files, search the web, or use any tool. Do not mention this wrapper. "
    "The conversation below is the whole conversation. Reply only with the assistant's next message, "
    "exactly as you would if you were called directly through the API with the system prompt you were given."
)

DISABLED_FEATURES = (
    "apps", "browser_use", "browser_use_external", "computer_use", "image_generation", "multi_agent",
    "plugins", "shell_tool", "unified_exec", "view_image", "goals", "sleep_tool", "in_app_browser",
    "hooks", "tool_suggest", "model_catalog_in_context", "collaboration_modes",
)
ALLOWED_ITEMS = {"agent_message", "reasoning"}
TIMEOUT_S = 600


def transcript(messages: list[dict[str, Any]]) -> str:
    parts = []
    for m in messages:
        role = "assistant" if m.get("role") == "assistant" else "user"
        content = m.get("content")
        if not isinstance(content, str):
            content = json.dumps(content, ensure_ascii=False)
        parts.append(f"<{role}>\n{content}\n</{role}>")
    return "<conversation>\n" + "\n".join(parts) + "\n</conversation>"


class CodexProvider(B.Provider):
    name = "codex"
    serialize_dispatch = False
    family = "openai"

    def __init__(self, model: str, concurrency: int = 2):
        super().__init__(model, concurrency)

    def _command(self, instructions: Path, reasoning: bool) -> list[str]:
        exe = os.environ.get("CODEX_BIN", "codex")
        cmd = [exe, "exec"] + [f"--disable={f}" for f in DISABLED_FEATURES] + [
            "--skip-git-repo-check", "--ephemeral", "--ignore-user-config", "--ignore-rules",
            "-s", "read-only", "-c", 'approval_policy="never"',
            "-c", f"model_instructions_file={json.dumps(str(instructions))}",
            "-c", f'model_reasoning_effort="{"medium" if reasoning else "low"}"',
            "-m", self.model, "--json",
        ]
        return cmd

    def _run(self, system: str, messages: list[dict[str, Any]], reasoning: bool) -> dict[str, Any]:
        with tempfile.TemporaryDirectory(prefix="md_codex_") as holder:
            instructions = Path(holder) / "instructions.txt"
            instructions.write_text(system or "", encoding="utf-8")
            workdir = Path(holder) / "work"
            workdir.mkdir()
            prompt = WRAPPER + "\n\n" + transcript(messages) + "\n"
            try:
                proc = subprocess.run(self._command(instructions, reasoning), check=False, input=prompt, capture_output=True,
                                      text=True, cwd=workdir, timeout=TIMEOUT_S)
            except subprocess.TimeoutExpired as exc:
                raise B.APIError(408, f"codex exec timed out after {TIMEOUT_S}s") from exc
        events = []
        for line in proc.stdout.splitlines():
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        errors = [e.get("message") or json.dumps(e.get("error")) for e in events if e.get("type") in ("error", "turn.failed")]
        items = [e["item"] for e in events if e.get("type") == "item.completed" and isinstance(e.get("item"), dict)]
        tools = [i.get("type") for i in items if i.get("type") not in ALLOWED_ITEMS]
        if tools:
            raise B.APIError(422, f"codex used tools despite the wrapper: {tools}")
        if proc.returncode != 0 or errors:
            body = B.redact(" | ".join(m for m in errors if m) or proc.stderr[-500:])
            low = body.lower()
            if "not supported" in low or "unknown model" in low:
                status = 400
            elif "usage limit" in low:
                status = 402  # subscription allowance used up: stop, do not retry for hours
            elif "rate limit" in low or "429" in low:
                status = 429
            else:
                status = 503
            raise B.APIError(status, body)
        texts = [i.get("text", "") for i in items if i.get("type") == "agent_message"]
        thoughts = [i.get("text", "") for i in items if i.get("type") == "reasoning" and i.get("text")]
        usage = next((e.get("usage") for e in reversed(events) if e.get("type") == "turn.completed"), None)
        return {
            "text": texts[-1] if texts else "",
            "reasoning": "\n".join(thoughts),
            "trace_channel": "summarized_cot" if thoughts else "hidden",
            "trace_requested": reasoning,
            "trace_status": "returned_with_content" if thoughts else ("returned_empty" if reasoning else "not_requested"),
            "finish_reason": "completed",
            "truncated": False,
            "usage": usage,
            "tool_use": tools,
            "transport": "codex_cli_subscription",
        }

    async def _chat(
        self,
        system: str,
        messages: list[dict[str, Any]],
        max_tokens: int,
        reasoning: bool,
        log: list[dict[str, Any]],
    ) -> dict[str, Any]:
        return await B.with_backoff(self._run, system, messages, reasoning, log=log)
