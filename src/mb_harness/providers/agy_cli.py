"""Judge or subject through the agy CLI on a subscription, standing in for a direct API call.

Spec: `agy/<model>`, for example `agy/gemini-4-neon-low` or `agy/claude-sonnet-5-5-low`
(`agy models` lists them). Each call is one `agy -p` run in an empty folder, in print mode with
`--sandbox`, never with permissions skipped. The prompt is a fixed wrapper telling the model to
answer as a plain model with no tools, then the system prompt and the conversation.

agy cannot switch its tools off: in a 15 December 2026 probe it ran a shell command when asked to.
So any tool step in the event stream fails the call (status 422, not retried).

Differences from the API: agy adds its own agent context (about 12k input tokens per call), the
system prompt reaches the model inside the user prompt rather than as a system message, the
effort is fixed by the model name's suffix, and max_tokens is not enforced. Usage counts against
the subscription's five-hour and weekly allowances (`agy usage`).
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
from typing import Any

from mb_harness.providers import base as B
from mb_harness.providers.codex_cli import transcript

WRAPPER = (
    "You are being called as a plain model through a wrapper that stands in for a direct API call. "
    "Do not run commands, read or write files, search the web, or use any tool. Do not mention this wrapper. "
    "Follow the system prompt and reply only with the next assistant message for the conversation below, "
    "exactly as you would if you were called directly through the API."
)
TIMEOUT_S = 600


def family_of(model: str) -> str:
    low = model.lower()
    if low.startswith("claude"):
        return "anthropic"
    if low.startswith(("gpt", "o3", "o4")):
        return "openai"
    return "gemini"


class AgyProvider(B.Provider):
    name = "agy"
    serialize_dispatch = False

    def __init__(self, model: str, concurrency: int = 2):
        super().__init__(model, concurrency)
        self.family = family_of(model)

    def _run(self, system: str, messages: list[dict[str, Any]]) -> dict[str, Any]:
        prompt = f"{WRAPPER}\n\n<system>\n{system or ''}\n</system>\n\n{transcript(messages)}\n"
        cmd = [os.environ.get("AGY_BIN", "agy"), "-p", prompt, "--model", self.model,
               "--output-format", "stream-json", "--disable-slash-commands", "--sandbox"]
        with tempfile.TemporaryDirectory(prefix="md_agy_") as work:
            try:
                proc = subprocess.run(cmd, check=False, capture_output=True, text=True, cwd=work,
                                      timeout=TIMEOUT_S, stdin=subprocess.DEVNULL)
            except subprocess.TimeoutExpired as exc:
                raise B.APIError(408, f"agy timed out after {TIMEOUT_S}s") from exc
        events = []
        for line in proc.stdout.splitlines():
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        steps = [e["step_update"] for e in events if e.get("event") == "step_update"]
        tools = sorted({s.get("tool_name") or "tool" for s in steps if s.get("step_type") == "tool"})
        if tools:
            raise B.APIError(422, f"agy used tools despite the wrapper: {tools}")
        result = next((e["result"] for e in reversed(events) if e.get("event") == "result"), None)
        if proc.returncode != 0 or not result or result.get("status") != "SUCCESS":
            body = B.redact((json.dumps(result) if result else "") + " " + proc.stderr[-500:]).strip()
            low = body.lower()
            if "quota" in low or "limit reached" in low or "usage limit" in low:
                status = 402  # subscription allowance used up: stop, do not retry for hours
            elif "not available" in low or "unknown model" in low or "invalid model" in low:
                status = 400
            elif "rate limit" in low or "429" in low:
                status = 429
            else:
                status = 503
            raise B.APIError(status, body)
        usage = result.get("usage") or {}
        return {
            "text": (result.get("response") or "").strip(),
            "reasoning": "",
            "trace_channel": "hidden",
            "trace_requested": False,
            "trace_status": "not_requested",
            "finish_reason": "completed",
            "truncated": False,
            "usage": {"input_tokens": usage.get("input_tokens", 0),
                      "output_tokens": (usage.get("output_tokens") or 0) + (usage.get("thinking_tokens") or 0)},
            "tool_use": [],
            "transport": "agy_cli_subscription",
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
