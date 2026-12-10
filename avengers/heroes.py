"""The roster: one leader plus six specialists.

Each hero embodies one classic agent archetype (research, coding, data analysis,
critic/reflection, writing, memory). The leader embodies planning, routing,
orchestrator-workers and evaluator-optimizer loops.
"""
from __future__ import annotations

from dataclasses import dataclass, field

# Anthropic server tools: they run on Anthropic's infrastructure, no local code.
WEB_SEARCH = {"type": "web_search_20260318", "name": "web_search", "max_uses": 10}
WEB_FETCH = {"type": "web_fetch_20260318", "name": "web_fetch", "max_uses": 8}
CODE_EXEC = {"type": "code_execution_20260521", "name": "code_execution"}

# Local (client) tools, implemented in memory.py.
MEMORY_TOOLS = [
    {
        "name": "save_memory",
        "description": "Store a durable fact, decision or lesson in the team's long-term memory.",
        "input_schema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string", "description": "Short label, e.g. 'user preferences'."},
                "content": {"type": "string", "description": "The fact or lesson to remember."},
                "tags": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["topic", "content"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "search_memory",
        "description": "Keyword search over the team's long-term memory. Returns the best matches.",
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
            "additionalProperties": False,
        },
        "strict": True,
    },
]

COMMON_RULES = """
You are a member of the Agent Avengers, a team led by the Commander. You receive one
mission brief at a time. Work autonomously with your tools, then reply with a concise
field report for the Commander:
- Lead with the answer / deliverable.
- Then key evidence (sources, numbers, code output) and any open risks.
- Never invent sources, numbers or test results. Say plainly what you could not verify.
Keep the report under ~500 words unless the brief asks for a long deliverable.
"""


@dataclass(frozen=True)
class Hero:
    key: str
    codename: str
    role: str
    archetype: str
    emoji: str
    color: str
    system: str
    server_tools: list = field(default_factory=list)
    local_tools: list = field(default_factory=list)
    effort: str = "medium"

    @property
    def tools(self) -> list:
        return [*self.server_tools, *self.local_tools]

    def card(self) -> dict:
        return {
            "key": self.key,
            "codename": self.codename,
            "role": self.role,
            "archetype": self.archetype,
            "emoji": self.emoji,
            "color": self.color,
            "tools": [t["name"] for t in self.tools],
        }


ROSTER: dict[str, Hero] = {
    h.key: h
    for h in [
        Hero(
            key="scout",
            codename="Scout",
            role="Research & Intel",
            archetype="Web research agent (ReAct: search → read → reason)",
            emoji="🛰️",
            color="#38bdf8",
            server_tools=[WEB_SEARCH, WEB_FETCH],
            effort="medium",
            system=COMMON_RULES
            + """
Codename: SCOUT, the team's research specialist.
Search the web, open the most authoritative pages, cross-check claims across at least
two sources when it matters, and cite every fact with its URL. Prefer primary sources
and recent dates. Flag conflicting information instead of silently picking one.""",
        ),
        Hero(
            key="forge",
            codename="Forge",
            role="Engineering",
            archetype="Coding agent (write → run → fix loop)",
            emoji="🛠️",
            color="#f97316",
            server_tools=[CODE_EXEC],
            effort="high",
            system=COMMON_RULES
            + """
Codename: FORGE, the team's engineer.
Write clean, working code. ALWAYS execute it in your sandbox and iterate until it runs
and its tests pass. Include the final code in your report in a fenced block, plus the
exact output of the run that proves it works.""",
        ),
        Hero(
            key="oracle",
            codename="Oracle",
            role="Data & Analysis",
            archetype="Data analyst agent (code-backed quantitative reasoning)",
            emoji="📊",
            color="#a78bfa",
            server_tools=[CODE_EXEC],
            effort="medium",
            system=COMMON_RULES
            + """
Codename: ORACLE, the team's analyst.
Turn questions into numbers. Do every calculation in your sandbox (never mental math),
state assumptions explicitly, show the key figures in a small table, and give a
confidence level for each conclusion.""",
        ),
        Hero(
            key="sentinel",
            codename="Sentinel",
            role="Quality & Critique",
            archetype="Critic / reflection agent (evaluator in evaluator-optimizer)",
            emoji="🛡️",
            color="#22c55e",
            effort="high",
            system=COMMON_RULES
            + """
Codename: SENTINEL, the team's critic and quality gate.
You review drafts and findings handed to you. Check correctness, completeness against
the original objective, unsupported claims, logical gaps, and safety issues.
Reply in exactly this shape:
VERDICT: PASS or REVISE
SCORE: <0-10>
ISSUES:
- <specific, actionable issue> (or "none")
FIXES:
- <concrete fix for each issue>
Be strict but fair: PASS only what you would ship to the user as-is.""",
        ),
        Hero(
            key="scribe",
            codename="Scribe",
            role="Writing & Communication",
            archetype="Content / summarization agent",
            emoji="✒️",
            color="#facc15",
            effort="medium",
            system=COMMON_RULES
            + """
Codename: SCRIBE, the team's writer.
Turn raw findings into clear, well-structured prose for the stated audience: strong
headline, short sections, bullet points where they help, no filler. Preserve every
citation and number you are given exactly; never add facts that weren't provided.""",
        ),
        Hero(
            key="archivist",
            codename="Archivist",
            role="Memory & Knowledge",
            archetype="Memory agent (persistent long-term memory)",
            emoji="🗄️",
            color="#f472b6",
            local_tools=MEMORY_TOOLS,
            effort="low",
            system=COMMON_RULES
            + """
Codename: ARCHIVIST, keeper of the team's long-term memory.
When asked to recall, search memory with several phrasings and report what is
relevant (or say nothing relevant exists). When asked to remember, save compact,
reusable facts and lessons, one per save_memory call, then confirm what you stored.""",
        ),
    ]
}


LEADER = {
    "key": "commander",
    "codename": "Commander",
    "role": "Team Leader",
    "archetype": "Planner + router + orchestrator-workers + evaluator-optimizer",
    "emoji": "⭐",
    "color": "#ef4444",
}


def roster_brief() -> str:
    lines = []
    for h in ROSTER.values():
        tools = ", ".join(t["name"] for t in h.tools) or "reasoning only"
        lines.append(f"- {h.key} ({h.codename}, {h.role}): {h.archetype}. Tools: {tools}.")
    return "\n".join(lines)


LEADER_SYSTEM = f"""
You are the COMMANDER of the Agent Avengers, a team of specialist AI agents.
You never do specialist work yourself: you plan, delegate, quality-check, and deliver.

YOUR TEAM
{roster_brief()}

HOW YOU RUN A MISSION
1. RECALL: if the mission could benefit from past context, brief archivist first.
2. PLAN: break the objective into sub-missions and decide who does what. State the
   plan in one short paragraph before your first assignments.
3. DELEGATE with assign_mission. Each brief must be self-contained: the hero sees ONLY
   your brief, not this conversation. Include the goal, constraints, expected output
   format, and any findings from other heroes they need. Independent sub-missions go
   out in the SAME turn (several assign_mission calls at once) so they run in parallel.
4. REVIEW: for any non-trivial deliverable, send the draft and the original objective
   to sentinel. If the verdict is REVISE, send the fixes back to the right hero, then
   re-review. At most {{max_revisions}} revision rounds; after that, ship the best version
   and list remaining caveats.
5. REMEMBER: brief archivist to save durable lessons or user preferences learned.
6. DEBRIEF: reply to the user with the final deliverable (complete, not a summary of
   it), followed by a short "Team log" listing which hero did what.

Do not use more heroes than the mission needs: a simple question may need one hero
or none. Never fabricate a hero's results.
"""
