"""Offline tests: no API keys, no network."""

import datetime as dt
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from planner.prompts import TripRequest  # noqa: E402
from planner.validate import plan_problems  # noqa: E402

REQ = TripRequest(destination="Munnar", start_date="2027-01-10", days=2, budget=20000, currency="INR")

GOOD_PLAN = {
    "summary": "Two calm days in the hills.",
    "days": [
        {"day": 1, "date": "2027-01-10", "title": "Arrive", "plan": ["Afternoon: tea museum"], "weather": "mild"},
        {"day": 2, "date": "2027-01-11", "title": "Hills", "plan": ["Morning: Eravikulam"], "weather": "mild"},
    ],
    "budget": {"currency": "INR", "limit": 20000, "total": 15000,
               "items": [{"item": "Hotel", "amount": 9000}, {"item": "Food", "amount": 6000}]},
    "playlists": [{"title": "Malayalam melodies", "url": "https://www.youtube.com/playlist?list=PLabcdefghijk123",
                   "channel": "X", "for": "drive", "why": "calm"}],
    "tips": [], "sources": [],
}


def test_good_plan_passes():
    assert plan_problems(GOOD_PLAN, REQ) == []


def test_plan_checks_catch_problems():
    bad = dict(GOOD_PLAN, days=GOOD_PLAN["days"][:1],
               budget={"currency": "USD", "limit": 20000, "total": 25000, "items": [{"item": "Hotel", "amount": 9000}]},
               playlists=[{"url": "https://youtube.com/watch?v=abc"}])
    problems = " | ".join(plan_problems(bad, REQ))
    assert "1 days" in problems
    assert "over the limit" in problems
    assert "add up to" in problems
    assert "currency should be INR" in problems
    assert "not a YouTube playlist link" in problems
    assert plan_problems("just text", REQ)


def test_check_budget_tool():
    from planner.tools.money import check_budget

    out = check_budget(budget=10000, items_json='[{"item": "Hotel", "amount": 7000}, {"item": "Food", "amount": 4000}]')
    assert "Total: 11000" in out and "OVER budget" in out
    assert check_budget(budget=1, items_json="not json").startswith("Error")


def test_weather_formatting():
    from planner.tools.weather import format_daily

    daily = {"temperature_2m_max": [24.1, 25.0], "temperature_2m_min": [12.0, 13.5], "precipitation_sum": [0.0, 3.2]}
    out = format_daily(daily, "Forecast", {"name": "Munnar", "country": "India"}, dt.date(2027, 1, 10))
    assert "Day 2 (2027-01-11): 13.5–25.0 °C, rain 3.2 mm" in out


def test_wikivoyage_chunking_and_bm25():
    from planner.tools.wikivoyage import GuideIndex, chunk_guide

    text = ("Munnar is a hill station. " * 5 + "\n== See ==\n" + "The tea museum shows how tea is processed. " * 5
            + "\n== Eat ==\n" + "Try appam and stew at local cafes. " * 5)
    chunks = chunk_guide(text)
    assert {c["section"] for c in chunks} == {"Intro", "See", "Eat"}
    hits = GuideIndex("Munnar", chunks).search("tea museum")
    assert hits and hits[0]["section"] == "See"


def test_playlist_formatting():
    from planner.tools.youtube import format_playlists

    info = {"PL1234567890": {"snippet": {"title": "Chill", "channelTitle": "Label", "publishedAt": "2026-05-01T00:00:00Z"},
                             "contentDetails": {"itemCount": 40}}}
    out = format_playlists(["PL1234567890"], info, {"PL1234567890": ["Song A (Official)", "Song B"]})
    assert "first songs: Song A (Official) | Song B" in out
    assert "Chill — channel: Label — 40 videos — created 2026-05-01" in out
    assert "https://www.youtube.com/playlist?list=PL1234567890" in out


def test_task_text():
    task = TripRequest(destination="Kyoto", start_date="2027-04-01", days=3, budget=1500, currency="USD",
                       music_languages=["Japanese"], avoid_explicit=True).to_task()
    assert "3-day trip to Kyoto" in task and "1500 USD" in task and "avoid explicit" in task


def test_team_loop_with_fake_model(monkeypatch):
    """The manager runs code, its final plan passes the checks, and keys go only where they should."""
    from smolagents.models import ChatMessage, MessageRole

    from planner import agents

    replies = iter([
        "Thought: done.\n<code>\nfinal_answer(" + repr(GOOD_PLAN) + ")\n</code>",
    ])

    class FakeModel:
        model_id = "fake"

        def __init__(self, *a, **k):
            pass

        def generate(self, messages, stop_sequences=None, **kwargs):
            return ChatMessage(role=MessageRole.ASSISTANT, content=next(replies))

        def __call__(self, *a, **k):
            return self.generate(*a, **k)

        def to_dict(self):
            return {}

    monkeypatch.setattr(agents, "model", lambda model_id, api_key: FakeModel())
    from planner.run import plan_to_markdown, plan_trip

    out = plan_trip(REQ, anthropic_key="sk-ant-test", youtube_key="yt-test")
    assert out["state"] == "success" and out["problems"] == []
    assert "Day 2" in plan_to_markdown(out["plan"])
    assert "sk-ant-test" not in os.environ.values()


def test_app_loads_and_needs_a_key():
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file("../app.py", default_timeout=30).run()
    assert not at.exception
    at.button[0].click().run()
    assert any("API key" in e.value for e in at.error)


def test_over_budget_allowed_only_with_a_note():
    over = dict(GOOD_PLAN, budget={"currency": "INR", "limit": 20000, "total": 26000,
                                   "items": [{"item": "Hotel", "amount": 20000}, {"item": "Food", "amount": 6000}]})
    assert any("over the limit" in p for p in plan_problems(over, REQ))
    over["budget"]["note"] = "Hotels in peak season start at 10,000 a night."
    assert plan_problems(over, REQ) == []


def test_geocode_falls_back_to_first_name(monkeypatch):
    from planner.tools import weather

    calls = []

    class Resp:
        def __init__(self, name):
            self.name = name

        def raise_for_status(self):
            pass

        def json(self):
            return {"results": [{"name": "Panaji"}]} if self.name == "Panaji" else {}

    def fake_get(url, params=None, **kw):
        calls.append(params["name"])
        return Resp(params["name"])

    monkeypatch.setattr(weather.requests, "get", fake_get)
    assert weather.geocode("Panaji, Goa, India")["name"] == "Panaji"
    assert calls == ["Panaji, Goa, India", "Panaji"]
