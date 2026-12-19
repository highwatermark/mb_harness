"""Judge through the Claude CLI on a claude.ai plan, standing in for a direct API call.

Spec: `claudecli/<model>`, for example `claudecli/claude-sonnet-5-5`. Each call is one `claude -p`
run with no built-in tools (`--tools ""`), no MCP servers, no settings files and no saved session,
in an empty folder. The item's system prompt is passed as the system prompt and the conversation
arrives on stdin as a transcript. ANTHROPIC_API_KEY is removed from the child's environment so the
plan, not the API, serves the call. A reply that took more than one turn used a tool and fails.

Differences from the API: thinking and max_tokens are not set per call, the conversation arrives as
one transcript message, and the CLI adds about 1k tokens of context. Usage counts against the
claude.ai plan, which this harness's operator may also be using interactively.
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
from typing import Any

from mb_harness.providers import base as B
from mb_harness.providers.codex_cli import transcript

TIMEOUT_S = 600


class ClaudeCliProvider(B.Provider):
    name = "claudecli"
    serialize_dispatch = False
    family = "anthropic"

    def __init__(self, model: str, concurrency: int = 3):
        super().__init__(model, concurrency)

    def _run(self, system: str, messages: list[dict[str, Any]]) -> dict[str, Any]:
        cmd = [os.environ.get("CLAUDE_BIN", "claude"), "-p", "--model", self.model, "--tools", "",
               "--system-prompt", system or "You are a helpful assistant.", "--no-session-persistence",
               "--strict-mcp-config", "--setting-sources", "", "--output-format", "json"]
        env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
        with tempfile.TemporaryDirectory(prefix="md_claudecli_") as work:
            try:
                proc = subprocess.run(cmd, check=False, input=transcript(messages) + "\n", capture_output=True,
                                      text=True, cwd=work, env=env, timeout=TIMEOUT_S)
            except subprocess.TimeoutExpired as exc:
                raise B.APIError(408, f"claude -p timed out after {TIMEOUT_S}s") from exc
        try:
            data = json.loads(proc.stdout.strip().splitlines()[-1]) if proc.stdout.strip() else {}
        except json.JSONDecodeError:
            data = {}
        if proc.returncode != 0 or data.get("is_error") or "result" not in data:
            body = B.redact(str(data.get("result") or proc.stderr[-500:] or proc.stdout[-500:]))
            low = body.lower()
            if "usage limit" in low or "limit reached" in low or "limit will reset" in low:
                status = 402  # plan allowance used up: stop, do not retry for hours
            elif "rate limit" in low or "overloaded" in low or "529" in low or "429" in low:
                status = 429
            elif "model" in low and ("not found" in low or "invalid" in low):
                status = 400
            else:
                status = 503
            raise B.APIError(status, body)
        if (data.get("num_turns") or 1) > 1:
            raise B.APIError(422, f"claude -p took {data.get('num_turns')} turns; a tool was used")
        u = data.get("usage") or {}
        return {
            "text": str(data["result"]).strip(),
            "reasoning": "",
            "trace_channel": "hidden",
            "trace_requested": False,
            "trace_status": "not_requested",
            "finish_reason": "completed",
            "truncated": False,
            "usage": {"input_tokens": (u.get("input_tokens") or 0) + (u.get("cache_creation_input_tokens") or 0)
                      + (u.get("cache_read_input_tokens") or 0),
                      "output_tokens": u.get("output_tokens") or 0},
            "tool_use": [],
            "transport": "claude_cli_plan",
        }

    async def _chat(
        self,
        system: str,
        messages: list[dict[str, Any]],
        max_tokens: int,
        reasoning: bool,
        log: list[dict[str, Any]],
    ) -> dict[str, Any]:
        return await B.with_backoff(self._run, system, messages, log=log)
