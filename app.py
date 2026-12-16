"""Streamlit app: a multi-agent trip planner.

Visitors bring their own Anthropic API key. It is held only in this browser session's memory, passed
straight to the agents for this one request, and never logged, stored or put in environment variables.
"""

import datetime as dt
import os

import streamlit as st

from planner.prompts import TripRequest
from planner.run import plan_to_markdown, plan_trip

st.set_page_config(page_title="Trip Planner Agent", page_icon="🧭", layout="wide")


def secret(name: str) -> str:
    try:
        return st.secrets.get(name, "") or os.getenv(name, "")
    except Exception:
        return os.getenv(name, "")


st.title("🧭 Trip Planner Agent")
st.caption(
    "A manager agent (Claude Sonnet) plans your trip with a research agent (travel guides + web) and a playlist "
    "agent (YouTube). Built with smolagents. [Source and evals on GitHub](https://github.com/pbparthas/travel-planner)"
)

with st.sidebar:
    st.subheader("Your API key")
    user_key = st.text_input("Anthropic API key", type="password", placeholder="sk-ant-...",
                             help="Used only for this session to call Claude. Never stored or logged.")
    st.caption("Each plan costs roughly a few tens of cents on your key (estimate). "
               "Get a key at platform.claude.com.")
    owner_code = secret("OWNER_PASSCODE")
    code = st.text_input("Demo code (optional)", type="password") if owner_code else ""
    youtube_key = secret("YOUTUBE_API_KEY")
    if not youtube_key:
        st.warning("YouTube search isn't configured, so playlists may be missing.")

anthropic_key = user_key.strip()
if not anthropic_key and owner_code and code and code == owner_code:
    anthropic_key = secret("ANTHROPIC_API_KEY")

with st.form("trip"):
    c1, c2, c3 = st.columns(3)
    destination = c1.text_input("Destination", "Munnar, Kerala")
    start = c2.date_input("Start date", dt.date.today() + dt.timedelta(days=30))
    days = c3.number_input("Days", 1, 14, 4)
    c4, c5, c6 = st.columns(3)
    travellers = c4.number_input("Travellers", 1, 12, 2)
    budget = c5.number_input("Total budget (0 = flexible)", 0, 10_000_000, 40000, step=1000)
    currency = c6.selectbox("Currency", ["INR", "USD", "EUR", "GBP", "SGD", "AED", "JPY", "AUD"])
    mood = st.selectbox("Mood", ["relaxed", "adventure", "romantic", "family", "culture & food", "nature"])
    interests = st.text_input("Interests (optional)", "tea gardens, short hikes, local food")
    st.markdown("**Music for the trip**")
    m1, m2 = st.columns(2)
    languages = m1.multiselect("Languages", ["Malayalam", "Tamil", "Hindi", "English", "Telugu", "Kannada",
                                             "Instrumental", "Local/regional"], ["Malayalam", "English"])
    genres = m2.text_input("Genres or artists (optional)", "melody, acoustic")
    avoid = m1.text_input("Avoid (optional)", "")
    clean = m2.checkbox("Avoid explicit content", True)
    notes = st.text_area("Anything else? (optional)", "", height=70)
    go = st.form_submit_button("Plan my trip", type="primary")

if go:
    if not anthropic_key:
        st.error("Add your Anthropic API key in the sidebar to run the agents.")
        st.stop()
    request = TripRequest(destination=destination, start_date=start.isoformat(), days=int(days),
                          travellers=int(travellers), budget=float(budget), currency=currency, mood=mood,
                          interests=interests, music_languages=languages, music_genres=genres,
                          music_avoid=avoid, avoid_explicit=clean, notes=notes)
    status = st.status("The agents are working…", expanded=True)

    def on_step(step, agent=None):
        n = getattr(step, "step_number", None)
        if n is None:
            return
        calls = [c.name for c in (getattr(step, "tool_calls", None) or [])]
        code = (getattr(step, "code_action", None) or "")
        delegated = [a for a in ("research_agent", "playlist_agent") if a in code]
        tools = [t for t in ("get_weather", "convert_currency", "check_budget", "final_answer") if t in code]
        what = ", ".join(delegated + tools) or ", ".join(calls) or "thinking"
        secs = getattr(getattr(step, "timing", None), "duration", None) or 0
        status.write(f"Step {n}: {what} ({secs:.0f}s)")
        if getattr(step, "error", None):
            status.write(f"↳ recovered from: {str(step.error)[:160]}")

    try:
        result = plan_trip(request, anthropic_key, youtube_key, on_step=on_step)
    except Exception as exc:
        status.update(label="Something went wrong", state="error")
        msg = str(exc)
        if "authentication" in msg.lower() or "api key" in msg.lower() or "401" in msg:
            st.error("Claude rejected the API key. Check it and try again.")
        else:
            st.error(f"The run failed: {type(exc).__name__}. Please try again.")
        st.stop()

    status.update(label=f"Done in {result['seconds']:.0f}s and {result['steps']} manager steps", state="complete",
                  expanded=False)
    if result["plan"]:
        st.markdown(plan_to_markdown(result["plan"]))
        if result["problems"]:
            st.warning("Checks flagged: " + "; ".join(result["problems"]))
        st.download_button("Download plan (Markdown)", plan_to_markdown(result["plan"]),
                           file_name=f"trip-{destination.split(',')[0].strip().lower()}.md")
    else:
        st.warning("The agents didn't return a complete plan this time.")
        st.write(result.get("raw_output"))
    st.caption(f"Manager tokens: {result['input_tokens']} in / {result['output_tokens']} out.")

st.divider()
st.caption("Travel guide content from Wikivoyage (CC BY-SA 4.0). Weather: Open-Meteo. Currency: Frankfurter "
           "(ECB reference rates). Playlists: YouTube Data API. Plans are AI-generated; check prices and opening "
           "hours before booking.")
