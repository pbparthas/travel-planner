"""Web search and page reading.

WebSearch is a Tool *class*, not @tool, because it needs the visitor's API key: each visitor's agents
get their own instance, so keys are never shared between sessions or stored globally.
"""

import re

import requests
from smolagents import Tool, tool

from planner.config import HEADERS, HTTP_TIMEOUT, WORKER_MODEL, truncate


class WebSearch(Tool):
    name = "web_search"
    description = (
        "Search the web and get what the top results say, with their URLs. Use focused queries such as "
        "'Munnar tea museum opening hours'. Open important URLs with visit_webpage to confirm details."
    )
    inputs = {"query": {"type": "string", "description": "The search query."}}
    output_type = "string"

    def __init__(self, api_key: str, model: str = WORKER_MODEL):
        super().__init__()
        self._api_key = api_key
        self._model = model

    def forward(self, query: str) -> str:
        last = ""
        for _ in range(2):  # the search model occasionally ends with only search blocks and no text
            text = self._search(query)
            if not text.startswith("Error: empty"):
                return text
            last = text
        return last

    def _search(self, query: str) -> str:
        import litellm

        try:
            resp = litellm.completion(
                model=self._model,
                api_key=self._api_key,
                web_search_options={"search_context_size": "low"},
                messages=[{
                    "role": "user",
                    "content": (
                        f"Search the web for: {query}\nReport what the most relevant results say, with exact "
                        "names, prices, hours and distances, and the URL of each result. Only report what the "
                        "search returned; do not add facts from memory."
                    ),
                }],
                max_tokens=2000,
            )
            return truncate(resp.choices[0].message.content or "Error: empty search result")
        except Exception as exc:
            return f"Error: web search failed ({type(exc).__name__}: {exc})"


@tool
def visit_webpage(url: str) -> str:
    """Read a web page and return its text as markdown.

    Args:
        url: Full URL of the page.
    """
    try:
        from markdownify import markdownify

        resp = requests.get(url, headers=HEADERS, timeout=HTTP_TIMEOUT)
        resp.raise_for_status()
        if "html" not in resp.headers.get("content-type", ""):
            return truncate(resp.text)
        text = re.sub(r"\n{3,}", "\n\n", markdownify(resp.text, heading_style="ATX"))
        return truncate(text, 20000)
    except Exception as exc:
        return f"Error fetching {url}: {type(exc).__name__}: {exc}"
