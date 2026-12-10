"""The specialist agent loop shared by every hero."""
from __future__ import annotations

import json
from typing import Callable

from .heroes import Hero
from .llm import Usage, bget, text_of
from .memory import MemoryStore

Emit = Callable[[dict], None]


def _short(value, limit: int = 160) -> str:
    s = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return s if len(s) <= limit else s[: limit - 1] + "…"


def run_hero(
    hero: Hero,
    brief: str,
    *,
    backend,
    memory: MemoryStore,
    emit: Emit,
    max_iterations: int = 15,
) -> tuple[str, Usage]:
    """Run one hero on one brief until it produces a field report.

    Handles server tools (web search/fetch, code execution: run by Anthropic),
    local tools (memory), pause_turn resumption, refusals and truncation.
    """
    usage = Usage()
    messages: list = [{"role": "user", "content": brief}]
    container: str | None = None
    last_text = ""

    for _ in range(max_iterations):
        resp = backend.call(
            system=hero.system, messages=messages, tools=hero.tools,
            effort=hero.effort, container=container,
        )
        usage.add(bget(resp, "usage"))
        c = bget(resp, "container")
        if c is not None:
            container = bget(c, "id", container)

        content = list(bget(resp, "content", []))
        for block in content:
            btype = bget(block, "type")
            if btype in ("server_tool_use", "tool_use"):
                emit({"type": "tool", "agent": hero.key, "tool": bget(block, "name"),
                      "input": _short(bget(block, "input", {}))})
            elif btype == "fallback":
                emit({"type": "note", "agent": hero.key, "text": "Request served by fallback model."})

        # Pass the assistant turn back unchanged (thinking blocks included).
        messages.append({"role": "assistant", "content": content})
        last_text = text_of(content) or last_text
        stop = bget(resp, "stop_reason")

        if stop == "pause_turn":
            continue
        if stop == "refusal":
            return "I could not complete this brief (the request was declined by safety filters).", usage
        if stop == "max_tokens":
            return last_text + "\n\n[Report truncated at the output limit.]", usage
        if stop != "tool_use":
            return last_text or "(no report)", usage

        results = []
        for block in content:
            if bget(block, "type") != "tool_use":
                continue
            name, inp = bget(block, "name"), bget(block, "input", {}) or {}
            try:
                out = memory.run_tool(name, inp)
                results.append({"type": "tool_result", "tool_use_id": bget(block, "id"), "content": out})
            except Exception as exc:  # report tool errors to the model, don't crash
                results.append({"type": "tool_result", "tool_use_id": bget(block, "id"),
                                "content": f"Tool error: {exc}", "is_error": True})
            emit({"type": "tool_result", "agent": hero.key, "tool": name,
                  "output": _short(results[-1]["content"])})
        messages.append({"role": "user", "content": results})

    return (last_text or "(no report)") + "\n\n[Stopped: iteration limit reached.]", usage
