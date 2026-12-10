"""Model access: the real Claude API backend and an offline mock backend.

Both return objects with `.content` (list of blocks), `.stop_reason`, `.usage`.
Blocks may be SDK objects or plain dicts; use `bget()` to read them either way.
"""
from __future__ import annotations

import os
import threading
import time
from dataclasses import dataclass, field
from typing import Any

DEFAULT_MODEL = os.environ.get("AVENGERS_MODEL", "claude-opus-5-5")
FALLBACK_BETA = "server-side-fallback-2026-07-01"


def bget(block: Any, key: str, default: Any = None) -> Any:
    if isinstance(block, dict):
        return block.get(key, default)
    return getattr(block, key, default)


def text_of(content: list) -> str:
    return "\n".join(bget(b, "text", "") for b in content if bget(b, "type") == "text").strip()


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_input_tokens: int = 0

    def add(self, other: Any) -> None:
        if other is None:
            return
        self.input_tokens += bget(other, "input_tokens", 0) or 0
        self.output_tokens += bget(other, "output_tokens", 0) or 0
        self.cache_read_input_tokens += bget(other, "cache_read_input_tokens", 0) or 0

    def as_dict(self) -> dict:
        return {
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "cache_read_input_tokens": self.cache_read_input_tokens,
        }


class ClaudeBackend:
    """Calls the Claude Messages API.

    - Adaptive thinking is always on for Claude Opus 5.5; depth is set via effort.
    - Server-side refusal fallbacks are enabled ("default" routing).
    - The system prompt + tools are cached (they are identical on every turn).
    """

    name = "claude"

    def __init__(self, model: str = DEFAULT_MODEL):
        import anthropic  # imported lazily so mock mode works without the SDK

        self.anthropic = anthropic
        self.client = anthropic.Anthropic(max_retries=3)
        self.model = model

    def call(self, *, system: str, messages: list, tools: list, effort: str,
             max_tokens: int = 16000, container: str | None = None):
        kwargs: dict[str, Any] = dict(
            model=self.model,
            max_tokens=max_tokens,
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            messages=messages,
            output_config={"effort": effort},
            betas=[FALLBACK_BETA],
            fallbacks="default",
        )
        if tools:
            kwargs["tools"] = tools
        if container:  # code execution: reuse the same sandbox across turns
            kwargs["container"] = container
        return self.client.beta.messages.create(**kwargs)


# --------------------------------------------------------------------------- mock


@dataclass
class MockResponse:
    content: list
    stop_reason: str
    usage: dict = field(default_factory=lambda: {"input_tokens": 0, "output_tokens": 0})


class MockBackend:
    """Deterministic offline backend that exercises every code path of the team:
    parallel delegation, local tool calls (memory), a critic review, and a debrief."""

    name = "mock"

    def __init__(self, delay: float | None = None):
        # Small pause so the live dashboard visibly animates; 0 in tests.
        self.delay = float(os.environ.get("AVENGERS_MOCK_DELAY", 0.8)) if delay is None else delay
        self._lock = threading.Lock()
        self._ids = 0

    def _id(self) -> str:
        with self._lock:
            self._ids += 1
            return f"toolu_mock_{self._ids:04d}"

    def _tool(self, name: str, inp: dict) -> dict:
        return {"type": "tool_use", "id": self._id(), "name": name, "input": inp}

    def call(self, *, system: str, messages: list, tools: list, effort: str,
             max_tokens: int = 16000, container: str | None = None):
        if self.delay:
            time.sleep(self.delay)
        rounds = sum(1 for m in messages if m["role"] == "assistant")
        objective = messages[0]["content"] if isinstance(messages[0]["content"], str) else "the mission"
        if "You are the COMMANDER" in system:
            return self._leader(rounds, objective)
        for codename in ("SCOUT", "FORGE", "ORACLE", "SENTINEL", "SCRIBE", "ARCHIVIST"):
            if f"Codename: {codename}" in system:
                return self._hero(codename, rounds, objective)
        return MockResponse([{"type": "text", "text": "(mock) ok"}], "end_turn")

    def _leader(self, rounds: int, objective: str) -> MockResponse:
        if rounds == 0:
            return MockResponse(
                [
                    {"type": "text", "text": "Plan: Archivist recalls context; Scout researches while Oracle quantifies; Scribe drafts; Sentinel reviews."},
                    self._tool("assign_mission", {"hero": "archivist", "brief": f"Recall anything relevant to: {objective}"}),
                    self._tool("assign_mission", {"hero": "scout", "brief": f"Research the key facts for: {objective}"}),
                    self._tool("assign_mission", {"hero": "oracle", "brief": f"Quantify the main trade-offs for: {objective}"}),
                ],
                "tool_use",
            )
        if rounds == 1:
            return MockResponse(
                [self._tool("assign_mission", {"hero": "scribe", "brief": "Draft the deliverable from the findings."})],
                "tool_use",
            )
        if rounds == 2:
            return MockResponse(
                [self._tool("assign_mission", {"hero": "sentinel", "brief": "Review the draft against the objective."})],
                "tool_use",
            )
        if rounds == 3:
            return MockResponse(
                [self._tool("assign_mission", {"hero": "archivist", "brief": "Remember: user liked concise briefs with tables."})],
                "tool_use",
            )
        return MockResponse(
            [{"type": "text", "text": f"## Mission complete (mock)\n\nDeliverable for: **{objective}**\n\n"
              "This is an offline simulation: no model was called.\n\n"
              "### Team log\n- Archivist: recalled context, saved a lesson\n- Scout: research\n"
              "- Oracle: analysis\n- Scribe: draft\n- Sentinel: PASS 9/10"}],
            "end_turn",
        )

    def _hero(self, codename: str, rounds: int, objective: str) -> MockResponse:
        if codename == "ARCHIVIST" and rounds == 0:
            if "Remember" in objective:
                return MockResponse(
                    [self._tool("save_memory", {"topic": "preferences", "content": "User likes concise briefs with tables.", "tags": ["style"]})],
                    "tool_use",
                )
            return MockResponse([self._tool("search_memory", {"query": objective[:60]})], "tool_use")
        canned = {
            "SCOUT": "Found 3 credible sources (mock). Key fact: X. Sources: https://example.com",
            "ORACLE": "| Option | Score |\n|---|---|\n| A | 7.5 |\n| B | 6.1 |\nConfidence: medium (mock).",
            "SCRIBE": "# Draft\nA crisp write-up of the findings (mock).",
            "SENTINEL": "VERDICT: PASS\nSCORE: 9\nISSUES:\n- none\nFIXES:\n- none",
            "FORGE": "```python\nprint('hello')\n```\nRan OK: hello (mock).",
            "ARCHIVIST": "Memory operation complete (mock).",
        }
        return MockResponse([{"type": "text", "text": canned[codename]}], "end_turn")


def make_backend(mock: bool = False, model: str = DEFAULT_MODEL):
    return MockBackend() if mock else ClaudeBackend(model)
