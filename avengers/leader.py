"""The Commander: plans, delegates to heroes in parallel, reviews, and debriefs."""
from __future__ import annotations

import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable

from .agent import run_hero
from .heroes import LEADER, LEADER_SYSTEM, ROSTER
from .llm import Usage, bget, make_backend, text_of
from .memory import MemoryStore

ASSIGN_TOOL = {
    "name": "assign_mission",
    "description": (
        "Send a self-contained mission brief to one hero and wait for their field report. "
        "Call it several times in the same turn to run independent missions in parallel."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "hero": {"type": "string", "enum": list(ROSTER), "description": "Which hero to brief."},
            "brief": {
                "type": "string",
                "description": "Complete brief: goal, constraints, needed context from other heroes, output format.",
            },
        },
        "required": ["hero", "brief"],
        "additionalProperties": False,
    },
    "strict": True,
}


class Commander:
    def __init__(
        self,
        *,
        mock: bool = False,
        model: str | None = None,
        memory: MemoryStore | None = None,
        on_event: Callable[[dict], None] | None = None,
        max_turns: int = 20,
        max_revisions: int = 2,
        effort: str = "high",
        missions_dir: Path | str | None = "missions",
    ):
        self.backend = make_backend(mock=mock, **({"model": model} if model else {}))
        self.memory = memory or MemoryStore()
        self.max_turns = max_turns
        self.effort = effort
        self.system = LEADER_SYSTEM.replace("{max_revisions}", str(max_revisions))
        self.missions_dir = Path(missions_dir) if missions_dir else None
        self._on_event = on_event
        self._lock = threading.Lock()
        self.events: list[dict] = []
        self.usage: dict[str, Usage] = {}

    # ------------------------------------------------------------------ events
    def emit(self, event: dict) -> None:
        event = {"t": round(time.time(), 3), **event}
        with self._lock:
            self.events.append(event)
            if self._on_event:
                self._on_event(event)

    def _add_usage(self, agent: str, u) -> None:
        with self._lock:
            self.usage.setdefault(agent, Usage()).add(u if not isinstance(u, Usage) else u.as_dict())

    # ------------------------------------------------------------------ delegation
    def _dispatch(self, block) -> dict:
        inp = bget(block, "input", {}) or {}
        key, brief = inp.get("hero"), inp.get("brief", "")
        hero = ROSTER.get(key)
        if hero is None:
            return {"type": "tool_result", "tool_use_id": bget(block, "id"), "is_error": True,
                    "content": f"Unknown hero '{key}'. Choose from: {', '.join(ROSTER)}."}
        self.emit({"type": "assign", "agent": key, "brief": brief})
        started = time.time()
        try:
            report, usage = run_hero(hero, brief, backend=self.backend, memory=self.memory, emit=self.emit)
            self._add_usage(key, usage)
            is_error = False
        except Exception as exc:
            report, is_error = f"{hero.codename} failed: {type(exc).__name__}: {exc}", True
        self.emit({"type": "report", "agent": key, "text": report,
                   "seconds": round(time.time() - started, 1), "error": is_error})
        return {"type": "tool_result", "tool_use_id": bget(block, "id"), "is_error": is_error,
                "content": f"[{hero.codename} field report]\n{report}"}

    # ------------------------------------------------------------------ main loop
    def run(self, objective: str) -> str:
        self.emit({"type": "mission_start", "agent": "commander", "objective": objective})
        messages: list = [{"role": "user", "content": objective}]
        final = ""
        for turn in range(self.max_turns):
            resp = self.backend.call(system=self.system, messages=messages,
                                     tools=[ASSIGN_TOOL], effort=self.effort)
            self._add_usage("commander", bget(resp, "usage"))
            content = list(bget(resp, "content", []))
            messages.append({"role": "assistant", "content": content})
            said = text_of(content)
            stop = bget(resp, "stop_reason")
            calls = [b for b in content if bget(b, "type") == "tool_use"]

            if stop == "refusal":
                final = "The Commander declined this mission (safety filters)."
                break
            if stop == "tool_use" and calls:
                if said:
                    self.emit({"type": "leader", "agent": "commander", "text": said})
                with ThreadPoolExecutor(max_workers=len(calls)) as pool:
                    results = list(pool.map(self._dispatch, calls))
                # All results for one turn go back in ONE user message.
                messages.append({"role": "user", "content": results})
                continue
            if stop == "pause_turn":
                continue
            final = said or "(no debrief)"
            if stop == "max_tokens":
                final += "\n\n[Debrief truncated at the output limit.]"
            break
        else:
            final = (text_of(messages[-1]["content"]) if messages[-1]["role"] == "assistant" else "") \
                or "Mission stopped: the Commander hit the turn limit."
        self.emit({"type": "final", "agent": "commander", "text": final, "usage": self.usage_summary()})
        self._save(objective, final)
        return final

    def usage_summary(self) -> dict:
        with self._lock:
            per = {k: v.as_dict() for k, v in self.usage.items()}
        total = {k: sum(p[k] for p in per.values()) for k in Usage().as_dict()}
        return {"per_agent": per, "total": total}

    def _save(self, objective: str, final: str) -> None:
        if not self.missions_dir:
            return
        self.missions_dir.mkdir(parents=True, exist_ok=True)
        slug = re.sub(r"[^a-z0-9]+", "-", objective.lower())[:40].strip("-") or "mission"
        stem = self.missions_dir / f"{time.strftime('%Y%m%d-%H%M%S')}-{slug}"
        stem.with_suffix(".json").write_text(json.dumps(
            {"objective": objective, "final": final, "usage": self.usage_summary(), "events": self.events},
            indent=2, ensure_ascii=False, default=str))
        stem.with_suffix(".md").write_text(f"# Mission: {objective}\n\n{final}\n")
        self.saved_path = stem.with_suffix(".md")


def run_mission(objective: str, **kwargs) -> str:
    return Commander(**kwargs).run(objective)


__all__ = ["Commander", "run_mission", "ASSIGN_TOOL", "LEADER"]
