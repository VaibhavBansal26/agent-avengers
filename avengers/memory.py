"""Persistent long-term memory for the team (a small JSON keyword store)."""
from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path

DEFAULT_PATH = Path(os.environ.get("AVENGERS_MEMORY", Path.home() / ".agent_avengers" / "memory.json"))


class MemoryStore:
    def __init__(self, path: Path | str = DEFAULT_PATH):
        self.path = Path(path)
        self._lock = threading.Lock()

    def _load(self) -> list[dict]:
        if not self.path.exists():
            return []
        try:
            return json.loads(self.path.read_text())
        except json.JSONDecodeError:
            return []

    def _save(self, items: list[dict]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(items, indent=2))
        tmp.replace(self.path)

    def save(self, topic: str, content: str, tags: list[str] | None = None) -> str:
        with self._lock:
            items = self._load()
            items.append({"id": len(items) + 1, "topic": topic, "content": content,
                          "tags": tags or [], "ts": time.strftime("%Y-%m-%d %H:%M")})
            self._save(items)
        return f"Saved memory #{len(items)} under '{topic}'."

    def search(self, query: str, limit: int = 5) -> str:
        words = {w for w in re.findall(r"[a-z0-9]+", query.lower()) if len(w) > 2}
        with self._lock:
            items = self._load()
        if not items:
            return "Memory is empty."
        scored = []
        for it in items:
            hay = f"{it['topic']} {it['content']} {' '.join(it['tags'])}".lower()
            score = sum(1 for w in words if w in hay)
            if score:
                scored.append((score, it))
        scored.sort(key=lambda s: (-s[0], -s[1]["id"]))
        if not scored:
            return "No relevant memories found."
        return "\n".join(f"#{it['id']} [{it['topic']}] {it['content']} ({it['ts']})" for _, it in scored[:limit])

    def all(self) -> list[dict]:
        with self._lock:
            return self._load()

    def run_tool(self, name: str, inp: dict) -> str:
        if name == "save_memory":
            return self.save(inp["topic"], inp["content"], inp.get("tags"))
        if name == "search_memory":
            return self.search(inp["query"])
        raise ValueError(f"unknown memory tool {name}")
