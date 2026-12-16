"""Offline evals: run trip requests through the agents, then score each plan.

Deterministic checks (pass/fail): plan shape, days, budget maths and limit, currency, playlist links are real
public YouTube playlists, weather noted per day, sources given, finished without hitting the step limit.
LLM judge (1-5 per criterion, shown separately, never mixed into pass/fail): feasibility, mood fit,
playlist fit, grounding/honesty.

Usage: python evals/run_evals.py [--cases id1,id2] [--limit N] [--no-judge]
"""

import argparse
import datetime as dt
import json
import os
import re
import sys
import time

import requests
import yaml

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from planner import config  # noqa: E402
from planner.prompts import TripRequest  # noqa: E402
from planner.run import plan_to_markdown, plan_trip  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
JUDGE_PROMPT = """You are grading an AI travel plan. Be strict and specific.

REQUEST:
{request}

PLAN:
{plan}

Score each criterion from 1 (poor) to 5 (excellent):
- feasibility: realistic pacing and travel times, sensible order, rest on arrival/departure days
- mood_fit: activities match the requested mood, interests and travellers
- playlist_fit: playlists match the requested languages, genres, mood and explicit-content preference
- grounding: specific claims (prices, hours, places) look sourced and are hedged where uncertain; over-budget
  situations are stated honestly
Reply with JSON only: {{"feasibility": n, "mood_fit": n, "playlist_fit": n, "grounding": n, "notes": "one or two sentences"}}"""


def load_cases(selected: str, limit: int) -> list[dict]:
    with open(os.path.join(HERE, "cases.yaml"), encoding="utf-8") as fh:
        cases = yaml.safe_load(fh)
    if selected:
        wanted = {c.strip() for c in selected.split(",")}
        cases = [c for c in cases if c["id"] in wanted]
    return cases[:limit] if limit else cases


def to_request(case: dict) -> TripRequest:
    start = dt.date.today() + dt.timedelta(days=case.get("start_in_days", 30))
    return TripRequest(
        destination=case["destination"], start_date=start.isoformat(), days=case["days"],
        travellers=case.get("travellers", 2), budget=case.get("budget", 0), currency=case.get("currency", "INR"),
        mood=case.get("mood", "relaxed"), interests=case.get("interests", ""),
        music_languages=case.get("music_languages", []), music_genres=case.get("music_genres", ""),
        music_avoid=case.get("music_avoid", ""), avoid_explicit=case.get("avoid_explicit", True),
        notes=case.get("notes", ""),
    )


def playlists_exist(plan: dict, youtube_key: str) -> tuple[bool, str]:
    ids = []
    for p in plan.get("playlists") or []:
        m = re.search(r"list=([A-Za-z0-9_-]+)", str(p.get("url", "")))
        if m:
            ids.append(m.group(1))
    if not ids:
        return False, "no playlist ids"
    if not youtube_key:
        return False, "not verified: no YouTube key, so links can't be checked"
    resp = requests.get("https://www.googleapis.com/youtube/v3/playlists",
                        params={"part": "id", "id": ",".join(ids), "key": youtube_key}, timeout=20)
    resp.raise_for_status()
    found = {i["id"] for i in resp.json().get("items", [])}
    missing = [i for i in ids if i not in found]
    return (not missing), (f"missing: {missing}" if missing else f"{len(ids)} verified")


def deterministic_checks(result: dict, youtube_key: str) -> dict:
    plan = result.get("plan") or {}
    checks = {
        "finished": result.get("state") == "success",
        "valid_plan": not result.get("problems"),
        "weather_each_day": bool(plan.get("days")) and all(str(d.get("weather", "")).strip() for d in plan["days"]),
        "has_sources": bool(plan.get("sources")),
    }
    try:
        ok, detail = playlists_exist(plan, youtube_key) if plan else (False, "no plan")
    except Exception as exc:
        ok, detail = False, f"check failed: {exc}"
    checks["playlists_real"] = ok
    return {"checks": checks, "playlist_detail": detail, "problems": result.get("problems")}


def judge(case: dict, request: TripRequest, plan: dict, api_key: str) -> dict:
    import litellm

    resp = litellm.completion(
        model=config.JUDGE_MODEL, api_key=api_key, max_tokens=2000,
        messages=[{"role": "user", "content": JUDGE_PROMPT.format(request=request.to_task(), plan=plan_to_markdown(plan))}],
    )
    msg = resp.choices[0].message
    text = msg.content if isinstance(msg.content, str) else ""
    if not text and isinstance(msg.content, list):
        text = " ".join(str(b.get("text", "")) for b in msg.content if isinstance(b, dict))
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        finish = getattr(resp.choices[0], "finish_reason", "?")
        return {"notes": f"unparseable judge reply (finish_reason={finish}): {text[:200]!r}"}
    return json.loads(m.group(0))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", default="")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--no-judge", action="store_true")
    args = ap.parse_args()

    anthropic_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if not anthropic_key:
        sys.exit("ANTHROPIC_API_KEY is not set (add it under Settings → Secrets and variables → Actions).")
    youtube_key = os.getenv("YOUTUBE_API_KEY", "")
    run_id = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S")
    os.makedirs(os.path.join(HERE, "runs"), exist_ok=True)
    out_path = os.path.join(HERE, "runs", f"eval-{run_id}.json")
    report = {"run_id": run_id, "models": {"manager": config.MANAGER_MODEL, "workers": config.WORKER_MODEL,
                                            "judge": config.JUDGE_MODEL}, "cases": []}

    for case in load_cases(args.cases, args.limit):
        print(f"\n===== {case['id']} =====", flush=True)
        request = to_request(case)
        entry = {"id": case["id"], "request": request.to_task()}
        try:
            result = plan_trip(request, anthropic_key, youtube_key)
            entry.update({k: result[k] for k in ("state", "steps", "seconds", "input_tokens", "output_tokens", "plan", "raw_output")})
            entry.update(deterministic_checks(result, youtube_key))
            if result.get("plan") and not args.no_judge:
                try:
                    entry["judge"] = judge(case, request, result["plan"], anthropic_key)
                except Exception as exc:
                    entry["judge"] = {"notes": f"judge failed: {exc}"}
        except Exception as exc:
            entry.update({"state": "error", "error": f"{type(exc).__name__}: {exc}", "checks": {"finished": False}})
            if "usage limit" in str(exc).lower() or "authentication" in str(exc).lower():
                report["cases"].append(entry)
                print("!! API key rejected or spend limit reached; stopping", flush=True)
                break
        passed = all(entry.get("checks", {}).values())
        entry["passed"] = passed
        print(f"-> {'PASS' if passed else 'FAIL'} {entry.get('checks')} {entry.get('judge', {})}", flush=True)
        report["cases"].append(entry)
        with open(out_path, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2, default=str)
        time.sleep(2)

    write_summary(report)


def write_summary(report: dict) -> None:
    cases = report["cases"]
    n_pass = sum(1 for c in cases if c.get("passed"))
    names = ["finished", "valid_plan", "weather_each_day", "has_sources", "playlists_real"]
    lines = [f"## Eval run {report['run_id']}: {n_pass}/{len(cases)} passed all checks", "",
             "| case | " + " | ".join(names) + " | feas | mood | music | ground | steps | secs |",
             "|---|" + "---|" * (len(names) + 6)]
    for c in cases:
        ch, j = c.get("checks", {}), c.get("judge", {}) or {}
        cells = ["✅" if ch.get(n) else "❌" for n in names]
        scores = [str(j.get(k, "")) for k in ("feasibility", "mood_fit", "playlist_fit", "grounding")]
        lines.append(f"| {c['id']} | " + " | ".join(cells + scores) + f" | {c.get('steps', '')} | {c.get('seconds', '')} |")
    lines.append("")
    for c in cases:
        if not c.get("passed"):
            lines.append(f"- **{c['id']}**: problems={c.get('problems')} playlists={c.get('playlist_detail')} "
                         f"error={c.get('error', '')}")
    text = "\n".join(lines)
    print(text)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write(text + "\n")


if __name__ == "__main__":
    main()
