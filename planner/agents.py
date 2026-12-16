"""Builds the agent team for one request.

A new team is built per request with the visitor's own API key passed straight into each model and tool,
so keys never go into environment variables or shared state.
"""

import html
import re

import smolagents.agents as _sa_agents
from smolagents import CodeAgent, LiteLLMModel, ToolCallingAgent
from smolagents.utils import parse_code_blobs as _parse_code_blobs

from planner import config
from planner.prompts import (MANAGER_INSTRUCTIONS, PLAYLIST_DESCRIPTION, PLAYLIST_INSTRUCTIONS,
                             RESEARCH_DESCRIPTION, RESEARCH_INSTRUCTIONS, TripRequest)
from planner.tools.money import check_budget, convert_currency
from planner.tools.weather import get_weather
from planner.tools.web import WebSearch, visit_webpage
from planner.tools.wikivoyage import TravelGuideSearch
from planner.tools.youtube import YouTubePlaylistSearch
from planner.validate import make_plan_check

# Claude sometimes wraps code in tool-call markup instead of <code> tags (seen on the GAIA project);
# accept it instead of wasting a step.
_INVOKE_CODE = re.compile(r'<parameter name="code">(.*?)(?:</parameter>|$)', re.DOTALL)


def _lenient_parse(text, tags):
    try:
        return _parse_code_blobs(text, tags)
    except ValueError:
        found = _INVOKE_CODE.findall(text)
        if found:
            return "\n\n".join(html.unescape(c).strip() for c in found)
        raise


_sa_agents.parse_code_blobs = _lenient_parse

_CACHE_POINTS = [{"location": "message", "role": "system"}, {"location": "message", "index": -1}]
_GUIDE = TravelGuideSearch()  # shared read-only cache of public Wikivoyage guides; holds no keys


def model(model_id: str, api_key: str) -> LiteLLMModel:
    # No temperature: current Claude models accept only the default.
    return LiteLLMModel(model_id=model_id, api_key=api_key, cache_control_injection_points=_CACHE_POINTS)


def build_team(anthropic_key: str, youtube_key: str, request: TripRequest, on_step=None) -> CodeAgent:
    search = WebSearch(api_key=anthropic_key)
    research = ToolCallingAgent(
        tools=[_GUIDE, search, visit_webpage],
        model=model(config.WORKER_MODEL, anthropic_key),
        max_steps=config.RESEARCH_MAX_STEPS,
        name="research_agent", description=RESEARCH_DESCRIPTION, instructions=RESEARCH_INSTRUCTIONS,
        provide_run_summary=False,
    )
    playlists = ToolCallingAgent(
        tools=[YouTubePlaylistSearch(api_key=youtube_key), search],
        model=model(config.WORKER_MODEL, anthropic_key),
        max_steps=config.PLAYLIST_MAX_STEPS,
        name="playlist_agent", description=PLAYLIST_DESCRIPTION, instructions=PLAYLIST_INSTRUCTIONS,
        provide_run_summary=False,
    )
    return CodeAgent(
        tools=[get_weather, convert_currency, check_budget],
        managed_agents=[research, playlists],
        model=model(config.MANAGER_MODEL, anthropic_key),
        instructions=MANAGER_INSTRUCTIONS,
        max_steps=config.MANAGER_MAX_STEPS,
        additional_authorized_imports=["datetime", "json", "math"],
        final_answer_checks=[make_plan_check(request)],
        return_full_result=True,
        verbosity_level=1,
        step_callbacks=[on_step] if on_step else None,
    )
