"""YouTube playlist search (YouTube Data API v3, API key, no user sign-in).

Search costs 100 quota units and the details call 1 unit; the free daily quota is 10,000 units.
"""

import requests
from smolagents import Tool

from planner.config import HEADERS, HTTP_TIMEOUT

SEARCH_URL = "https://www.googleapis.com/youtube/v3/search"
PLAYLISTS_URL = "https://www.googleapis.com/youtube/v3/playlists"
ITEMS_URL = "https://www.googleapis.com/youtube/v3/playlistItems"


class YouTubePlaylistSearch(Tool):
    name = "youtube_playlist_search"
    description = (
        "Search YouTube for existing public playlists. Returns up to 8 playlists with title, channel, number of "
        "videos, date created, URL and the first few song titles (use them to check language, genre and explicit tags). Write queries the way people title playlists, e.g. "
        "'relaxing malayalam road trip songs' or 'tamil new songs 2026'."
    )
    inputs = {
        "query": {"type": "string", "description": "Playlist search query."},
        "safe_search": {"type": "boolean", "description": "True to filter restricted content (best effort).", "nullable": True},
    }
    output_type = "string"

    def __init__(self, api_key: str):
        super().__init__()
        self._key = api_key

    def forward(self, query: str, safe_search: bool | None = True) -> str:
        if not self._key:
            return "Error: YouTube search is not configured (no API key)."
        try:
            params = {"part": "snippet", "type": "playlist", "q": query, "maxResults": 8, "key": self._key,
                      "safeSearch": "strict" if safe_search else "none", "relevanceLanguage": "en"}
            resp = requests.get(SEARCH_URL, params=params, headers=HEADERS, timeout=HTTP_TIMEOUT)
            resp.raise_for_status()
            items = resp.json().get("items", [])
            ids = [i["id"]["playlistId"] for i in items if i.get("id", {}).get("playlistId")]
            if not ids:
                return f"No playlists found for '{query}'. Try a broader or differently worded query."
            details = requests.get(PLAYLISTS_URL, params={"part": "snippet,contentDetails", "id": ",".join(ids),
                                                          "key": self._key}, headers=HEADERS, timeout=HTTP_TIMEOUT)
            details.raise_for_status()
            info = {p["id"]: p for p in details.json().get("items", [])}
            samples = {pid: self._sample_titles(pid) for pid in ids[:6]}
            return format_playlists(ids, info, samples)
        except requests.HTTPError as exc:
            code = exc.response.status_code if exc.response is not None else "?"
            if code == 403:
                return "Error: YouTube quota exceeded or key not allowed (403). Fall back to web_search for playlists."
            return f"Error: YouTube search failed (HTTP {code})."
        except Exception as exc:
            return f"Error: YouTube search failed ({type(exc).__name__}: {exc})"


    def _sample_titles(self, playlist_id: str, n: int = 8) -> list[str]:
        """First few song titles (1 quota unit), so the agent can check language, genre and explicit tags."""
        try:
            resp = requests.get(ITEMS_URL, params={"part": "snippet", "playlistId": playlist_id, "maxResults": n,
                                                   "key": self._key}, headers=HEADERS, timeout=HTTP_TIMEOUT)
            resp.raise_for_status()
            return [i["snippet"]["title"] for i in resp.json().get("items", []) if i.get("snippet", {}).get("title")]
        except Exception:
            return []


def format_playlists(ids: list[str], info: dict, samples: dict | None = None) -> str:
    lines = []
    for n, pid in enumerate(ids, 1):
        p = info.get(pid)
        if not p:
            continue
        sn, cd = p.get("snippet", {}), p.get("contentDetails", {})
        lines.append(
            f"{n}. {sn.get('title')} — channel: {sn.get('channelTitle')} — {cd.get('itemCount', '?')} videos — "
            f"created {str(sn.get('publishedAt', ''))[:10]} — https://www.youtube.com/playlist?list={pid}"
        )
        titles = (samples or {}).get(pid) or []
        if titles:
            lines.append("   first songs: " + " | ".join(t[:70] for t in titles))
    return "\n".join(lines) if lines else "No playlist details returned."
