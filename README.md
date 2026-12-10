# ⭐ Agent Avengers

A leader-led team of specialist AI agents on the Claude API. You give the
**Commander** an objective. It plans the work, sends briefs to specialists that
run in parallel, has a critic review the result, and gives you the final
deliverable.

```
                       ┌────────────── ⭐ COMMANDER ──────────────┐
   your objective ───▶ │ plan → delegate → review → remember →    │ ──▶ debrief
                       │ debrief                                  │
                       └──┬──────┬──────┬───────┬───────┬───────┬─┘
                          ▼      ▼      ▼       ▼       ▼       ▼
                      🛰️ Scout 🛠️ Forge 📊 Oracle 🛡️ Sentinel ✒️ Scribe 🗄️ Archivist
```

## The team

| Agent | Role | Agent pattern | Tools |
|---|---|---|---|
| ⭐ **Commander** | Leader | Planning, routing, orchestrator-workers, evaluator-optimizer | `assign_mission` (runs heroes in parallel) |
| 🛰️ **Scout** | Research | Web research agent (ReAct: search, read, reason, with citations) | `web_search`, `web_fetch` |
| 🛠️ **Forge** | Engineering | Coding agent (write, run, fix until tests pass) | `code_execution` sandbox |
| 📊 **Oracle** | Data and analysis | Analyst agent (every number is computed in code) | `code_execution` sandbox |
| 🛡️ **Sentinel** | Quality | Critic / reflection agent (returns a PASS/REVISE verdict, a score and fixes) | none (reasoning only) |
| ✒️ **Scribe** | Writing | Content and summarization agent | none (reasoning only) |
| 🗄️ **Archivist** | Memory | Long-term memory agent (memory persists between missions) | `save_memory`, `search_memory` |

### How a mission runs
1. **Recall:** the Archivist checks long-term memory for relevant context.
2. **Plan:** the Commander splits the objective into sub-missions.
3. **Delegate:** independent briefs go out in the same turn and run concurrently.
4. **Review loop:** Sentinel grades the draft. A REVISE verdict sends the fixes back to the right hero, for up to `--max-revisions` rounds.
5. **Remember:** lessons and preferences are saved for future missions.
6. **Debrief:** you get the full deliverable plus a team log, also saved under `missions/`.

## Quick start

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

**Try it offline first.** Mock mode is a scripted simulation that makes no API calls and needs no key:

```bash
.venv/bin/python -m avengers --mock "Should our startup use Postgres or MongoDB?"
```

**Run it live.** Credentials: `ant auth login` (Claude Console sign-in), or `export ANTHROPIC_API_KEY=...`

```bash
.venv/bin/python -m avengers "Research the 3 best open-source vector databases and recommend one for a 10M-doc RAG app"
```

**Web HQ dashboard.** Shows each hero's live status, a streaming mission feed, the memory panel and the debrief:

```bash
.venv/bin/python -m avengers --serve
```

Then open http://127.0.0.1:8642. Add `--mock` to run the dashboard offline.

### Other commands
| Command | What it does |
|---|---|
| `python -m avengers --roster` | Show the team |
| `python -m avengers --memories` | List long-term memories |
| `--effort {low,medium,high,xhigh,max}` | Commander reasoning depth (default `high`) |
| `--max-revisions N` | Maximum Sentinel review rounds (default 2) |
| `--model ID` | Model for all agents (default `claude-opus-5-5`) |
| `AVENGERS_MEMORY=path` | Memory file location (default `~/.agent_avengers/memory.json`) |

### Use it as a library
```python
from avengers import Commander

cmd = Commander(on_event=print)          # or Commander(mock=True)
print(cmd.run("Write and test a Python function that groups anagrams"))
print(cmd.usage_summary())               # token use per agent
```

## Design notes
- **Model:** every agent uses Claude Opus 5.5. Thinking is always on, and each hero has an
  `effort` level for its job: Forge and Sentinel run at `high`, Archivist at `low`.
- **Refusal fallbacks** are on (`fallbacks: "default"`), so if the model declines a request
  on safety grounds, the API retries it on a fallback model.
- The **system prompt is cached** with `cache_control`, so repeated turns cost less.
- **Server tools** (web search, web fetch, code execution) run on Anthropic's infrastructure.
  The code-execution container ID is reused across turns, and `pause_turn` is resumed.
- **Isolation:** a hero sees only the brief it was given, never the Commander's
  conversation. Briefs therefore have to be self-contained, which keeps each hero's context small.
- **Error handling:** tool errors go back to the model as `is_error` results and do not crash
  the run. A hero that fails mid-mission is reported to the Commander as an error.
- **Cost:** a live mission makes many calls (the Commander plus several heroes, each looping).
  The token total is printed at the end of every mission.

## Add your own hero
Add a `Hero(...)` entry to `ROSTER` in `avengers/heroes.py`, with a system prompt, tools and
an effort level. The Commander's tool schema and team briefing update automatically.
To add a local tool, give its schema in `local_tools` and handle it in `MemoryStore.run_tool`,
or add a dispatcher of your own.

## Tests
```bash
.venv/bin/python -m unittest discover -s tests -v
```

## Project layout
```
avengers/
  heroes.py    roster, prompts, tool definitions
  leader.py    the Commander (planning, parallel delegation, review loop)
  agent.py     the specialist loop (server tools, local tools, pause/refusal handling)
  llm.py       Claude backend + offline mock backend
  memory.py    persistent JSON memory store
  cli.py       terminal interface
  server.py    web HQ (stdlib HTTP + Server-Sent Events)
  static/index.html
tests/test_team.py
```
