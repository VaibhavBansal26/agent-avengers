"""Command line: `python -m avengers "objective"`, `--serve` for the web HQ."""
from __future__ import annotations

import argparse
import sys
import textwrap

from .heroes import LEADER, ROSTER
from .memory import MemoryStore

RESET, BOLD, DIM = "\033[0m", "\033[1m", "\033[2m"


def _rgb(hex_color: str) -> str:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return f"\033[38;2;{r};{g};{b}m"


def _who(key: str) -> str:
    if key == "commander":
        return f"{_rgb(LEADER['color'])}{BOLD}{LEADER['emoji']} Commander{RESET}"
    h = ROSTER[key]
    return f"{_rgb(h.color)}{BOLD}{h.emoji} {h.codename}{RESET}"


def _indent(text: str, n: int = 4, limit: int | None = 900) -> str:
    if limit and len(text) > limit:
        text = text[:limit] + " …"
    return textwrap.indent(text, " " * n)


def print_event(ev: dict) -> None:
    kind, who = ev["type"], ev.get("agent", "commander")
    if kind == "mission_start":
        print(f"\n{BOLD}🚨 MISSION:{RESET} {ev['objective']}\n")
    elif kind == "leader":
        print(f"{_who('commander')}: {ev['text']}\n")
    elif kind == "assign":
        print(f"{_who('commander')} → {_who(who)}\n{DIM}{_indent(ev['brief'], limit=300)}{RESET}")
    elif kind == "tool":
        print(f"   {_who(who)} {DIM}uses {ev['tool']}: {ev['input']}{RESET}")
    elif kind == "tool_result":
        print(f"   {_who(who)} {DIM}← {ev['tool']}: {ev['output']}{RESET}")
    elif kind == "note":
        print(f"   {_who(who)} {DIM}{ev['text']}{RESET}")
    elif kind == "report":
        flag = " ⚠️" if ev.get("error") else ""
        print(f"\n{_who(who)} reports ({ev['seconds']}s){flag}:\n{_indent(ev['text'])}\n")
    elif kind == "final":
        print(f"\n{'═' * 70}\n{_who('commander')} {BOLD}DEBRIEF{RESET}\n{'═' * 70}\n{ev['text']}\n")
        t = ev["usage"]["total"]
        print(f"{DIM}Tokens: {t['input_tokens']:,} in · {t['output_tokens']:,} out · "
              f"{t['cache_read_input_tokens']:,} cache-read{RESET}")
    sys.stdout.flush()


def show_roster() -> None:
    print(f"\n{BOLD}AGENT AVENGERS{RESET}\n")
    print(f"{_who('commander')} — {LEADER['role']}: {LEADER['archetype']}")
    for h in ROSTER.values():
        tools = ", ".join(t["name"] for t in h.tools) or "reasoning only"
        print(f"  {_who(h.key)} — {h.role}: {h.archetype} {DIM}[{tools}]{RESET}")
    print()


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="avengers", description="Assemble the Agent Avengers on a mission.")
    p.add_argument("objective", nargs="*", help="The mission objective.")
    p.add_argument("--mock", action="store_true", help="Offline simulation, no API calls.")
    p.add_argument("--model", help="Model for every agent (default: claude-opus-5-5).")
    p.add_argument("--effort", default="high", choices=["low", "medium", "high", "xhigh", "max"],
                   help="Commander's reasoning effort.")
    p.add_argument("--max-revisions", type=int, default=2, help="Max Sentinel review rounds.")
    p.add_argument("--roster", action="store_true", help="Show the team and exit.")
    p.add_argument("--memories", action="store_true", help="List long-term memories and exit.")
    p.add_argument("--serve", action="store_true", help="Launch the web HQ dashboard.")
    p.add_argument("--port", type=int, default=8642)
    a = p.parse_args(argv)

    if a.roster:
        return show_roster()
    if a.memories:
        items = MemoryStore().all()
        print("\n".join(f"#{m['id']} [{m['topic']}] {m['content']}" for m in items) or "Memory is empty.")
        return
    if a.serve:
        from .server import serve
        return serve(port=a.port, mock=a.mock, model=a.model)

    objective = " ".join(a.objective).strip()
    if not objective:
        show_roster()
        objective = input("Mission objective: ").strip()
        if not objective:
            return

    from .leader import Commander

    cmd = Commander(mock=a.mock, model=a.model, effort=a.effort,
                    max_revisions=a.max_revisions, on_event=print_event)
    try:
        cmd.run(objective)
    except KeyboardInterrupt:
        print("\nMission aborted.")
        return
    except Exception as exc:  # friendly message for missing credentials etc.
        name = type(exc).__name__
        print(f"\n✖ {name}: {exc}")
        if "Authentication" in name or "api_key" in str(exc).lower() or "auth" in str(exc).lower():
            print("Set credentials first:  ant auth login   # or export ANTHROPIC_API_KEY=...")
            print("Or try an offline run:  python -m avengers --mock \"your mission\"")
        sys.exit(1)
    if getattr(cmd, "saved_path", None):
        print(f"{DIM}Saved: {cmd.saved_path}{RESET}")
