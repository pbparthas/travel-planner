"""Run one trip request end to end and return the plan plus run metrics."""

import time

from planner.agents import build_team
from planner.prompts import TripRequest
from planner.validate import plan_problems


def plan_trip(request: TripRequest, anthropic_key: str, youtube_key: str, on_step=None) -> dict:
    team = build_team(anthropic_key, youtube_key, request, on_step=on_step)
    started = time.time()
    result = team.run(request.to_task())
    usage = result.token_usage
    plan = result.output if isinstance(result.output, dict) else None
    return {
        "plan": plan,
        "raw_output": None if plan is not None else str(result.output),
        "state": result.state,
        "problems": plan_problems(result.output, request),
        "steps": len(result.steps),
        "input_tokens": getattr(usage, "input_tokens", None),
        "output_tokens": getattr(usage, "output_tokens", None),
        "seconds": round(time.time() - started, 1),
        "trace": result.steps,
    }


def plan_to_markdown(plan: dict) -> str:
    """Readable markdown for the app, the README samples and the evals judge."""
    out = [plan.get("summary", ""), ""]
    for d in plan.get("days", []):
        out.append(f"### Day {d.get('day')} — {d.get('title', '')} ({d.get('date', '')})")
        if d.get("weather"):
            out.append(f"*Weather: {d['weather']}*")
        out += [f"- {line}" for line in d.get("plan", [])]
        out.append("")
    b = plan.get("budget") or {}
    if b:
        out.append(f"### Budget ({b.get('currency', '')})")
        out += [f"- {i.get('item')}: {i.get('amount')}" for i in b.get("items", [])]
        out.append(f"- **Total: {b.get('total')}** of {b.get('limit')}")
        out.append("")
    if plan.get("playlists"):
        out.append("### Playlists")
        for p in plan["playlists"]:
            out.append(f"- [{p.get('title')}]({p.get('url')}) — {p.get('channel', '')} · for {p.get('for', '')}: {p.get('why', '')}")
        out.append("")
    if plan.get("tips"):
        out.append("### Tips")
        out += [f"- {t}" for t in plan["tips"]]
        out.append("")
    if plan.get("sources"):
        out.append("### Sources")
        out += [f"- {s}" for s in plan["sources"]]
    return "\n".join(out)
