"""Settings. API keys are never read from here for visitors: the app passes each visitor's key in directly."""

import os

MANAGER_MODEL = os.getenv("MANAGER_MODEL", "anthropic/claude-sonnet-5-5")
WORKER_MODEL = os.getenv("WORKER_MODEL", "anthropic/claude-haiku-5-5")
JUDGE_MODEL = os.getenv("JUDGE_MODEL", "anthropic/claude-haiku-5-5")

MANAGER_MAX_STEPS = int(os.getenv("MANAGER_MAX_STEPS", "12"))
RESEARCH_MAX_STEPS = int(os.getenv("RESEARCH_MAX_STEPS", "8"))
PLAYLIST_MAX_STEPS = int(os.getenv("PLAYLIST_MAX_STEPS", "6"))
HTTP_TIMEOUT = int(os.getenv("HTTP_TIMEOUT", "20"))
MAX_TOOL_CHARS = 12000

USER_AGENT = "travel-planner-agent/1.0 (https://github.com/pbparthas/travel-planner)"
HEADERS = {"User-Agent": USER_AGENT}


def truncate(text: str, limit: int = MAX_TOOL_CHARS) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n[... truncated {len(text) - limit} characters]"
