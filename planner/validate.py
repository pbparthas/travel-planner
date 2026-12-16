"""Checks on the final plan. They run inside the agent (as final_answer_checks, so a bad plan is sent back
to be fixed) and again in the evals (as deterministic test checks)."""

import re

from planner.prompts import TripRequest

PLAYLIST_URL = re.compile(r"^https://(www\.)?youtube\.com/playlist\?list=[A-Za-z0-9_-]{10,}$")


def plan_problems(plan, request: TripRequest) -> list[str]:
    """Return a list of problems; empty means the plan passes."""
    if not isinstance(plan, dict):
        return ["final_answer must be a dict with summary, days, budget, playlists, tips, sources"]
    problems = []
    for key in ("summary", "days", "budget", "playlists"):
        if key not in plan:
            problems.append(f"missing '{key}'")
    days = plan.get("days") or []
    if len(days) != request.days:
        problems.append(f"plan has {len(days)} days but the trip is {request.days} days")
    for d in days:
        if not isinstance(d, dict) or not d.get("plan"):
            problems.append(f"day {d.get('day') if isinstance(d, dict) else '?'} has no activities")
    budget = plan.get("budget") or {}
    if request.budget:
        try:
            total = float(budget.get("total"))
            if total > request.budget * 1.0001 and not str(budget.get("note", "")).strip():
                problems.append(f"budget total {total} is over the limit {request.budget}; cut or swap items, "
                                "or if no realistic plan fits, add budget['note'] explaining why")
            items_sum = sum(float(i["amount"]) for i in budget.get("items", []))
            if abs(items_sum - total) > max(1.0, 0.01 * total):
                problems.append(f"budget items add up to {items_sum}, not the stated total {total}")
        except (TypeError, ValueError, KeyError):
            problems.append("budget needs numeric 'total' and items with numeric 'amount'")
        if str(budget.get("currency", "")).upper() != request.currency.upper():
            problems.append(f"budget currency should be {request.currency}")
    lists = plan.get("playlists") or []
    if not lists:
        problems.append("no playlists; ask playlist_agent")
    for p in lists:
        if not PLAYLIST_URL.match(str(p.get("url", ""))):
            problems.append(f"playlist URL is not a YouTube playlist link: {p.get('url')}")
    return problems


def make_plan_check(request: TripRequest):
    def check(final_answer, memory=None, agent=None) -> bool:
        problems = plan_problems(final_answer, request)
        if problems:
            raise ValueError("Fix the plan before finishing: " + "; ".join(problems))
        return True

    return check
