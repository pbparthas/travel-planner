"""Travel-guide retrieval (agentic RAG) over Wikivoyage.

Ingestion happens on demand per destination: fetch the guide (plain text via the MediaWiki API), split it
into chunks by section, index the chunks with BM25, then return the best chunks for each query.
Indexes are cached per destination for the life of the process.

Wikivoyage content is CC BY-SA 4.0; every result carries the source URL for attribution.
"""

import re
import urllib.parse

import requests
from smolagents import Tool

from planner.config import HEADERS, HTTP_TIMEOUT

API = "https://en.wikivoyage.org/w/api.php"


def find_title(destination: str) -> str | None:
    params = {"action": "query", "list": "search", "srsearch": destination, "srlimit": 1, "format": "json"}
    resp = requests.get(API, params=params, headers=HEADERS, timeout=HTTP_TIMEOUT)
    resp.raise_for_status()
    hits = resp.json().get("query", {}).get("search", [])
    return hits[0]["title"] if hits else None


def fetch_guide(title: str) -> str:
    params = {"action": "query", "prop": "extracts", "explaintext": 1, "exsectionformat": "wiki",
              "titles": title, "redirects": 1, "format": "json"}
    resp = requests.get(API, params=params, headers=HEADERS, timeout=HTTP_TIMEOUT)
    resp.raise_for_status()
    pages = resp.json().get("query", {}).get("pages", {})
    return next(iter(pages.values()), {}).get("extract", "") if pages else ""


def chunk_guide(text: str, max_words: int = 180) -> list[dict]:
    """Split by '== Section ==' headings, then into ~max_words pieces that remember their section."""
    chunks, section = [], "Intro"
    for block in re.split(r"\n(?==+ [^=]+ =+)", text):
        heading = re.match(r"(=+) ([^=]+?) =+", block)
        if heading:
            section = heading.group(2).strip()
            block = block[heading.end():]
        words = block.split()
        for i in range(0, len(words), max_words):
            piece = " ".join(words[i:i + max_words]).strip()
            if len(piece) > 40:
                chunks.append({"section": section, "text": piece})
    return chunks


def _tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


class GuideIndex:
    def __init__(self, title: str, chunks: list[dict]):
        from rank_bm25 import BM25Okapi

        self.title = title
        self.url = "https://en.wikivoyage.org/wiki/" + urllib.parse.quote(title.replace(" ", "_"))
        self.chunks = chunks
        self.bm25 = BM25Okapi([_tokens(c["section"] + " " + c["text"]) for c in chunks]) if chunks else None

    def search(self, query: str, k: int = 4) -> list[dict]:
        if not self.bm25:
            return []
        scores = self.bm25.get_scores(_tokens(query))
        best = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:k]
        return [self.chunks[i] for i in best if scores[i] > 0]


class TravelGuideSearch(Tool):
    name = "travel_guide_search"
    description = (
        "Search the Wikivoyage travel guide for a destination: sights, things to do, where to eat, getting "
        "around, local transport, safety, seasons. Returns the most relevant guide passages with the source URL."
    )
    inputs = {
        "destination": {"type": "string", "description": "Destination name as a guide title, e.g. 'Munnar' or 'Kyoto'."},
        "query": {"type": "string", "description": "What to look for, e.g. 'tea plantations to visit' or 'getting around'."},
    }
    output_type = "string"

    def __init__(self):
        super().__init__()
        self._cache: dict[str, GuideIndex | None] = {}

    def _index(self, destination: str) -> GuideIndex | None:
        key = destination.strip().lower()
        if key not in self._cache:
            title = find_title(destination)
            self._cache[key] = GuideIndex(title, chunk_guide(fetch_guide(title))) if title else None
        return self._cache[key]

    def forward(self, destination: str, query: str) -> str:
        try:
            index = self._index(destination)
            if not index or not index.chunks:
                return f"No Wikivoyage guide found for '{destination}'. Use web_search instead."
            hits = index.search(query)
            if not hits:
                return f"The {index.title} guide has nothing matching '{query}'. Try other words or web_search."
            body = "\n\n".join(f"[{h['section']}] {h['text']}" for h in hits)
            return f"From Wikivoyage '{index.title}' ({index.url}, CC BY-SA 4.0):\n\n{body}"
        except Exception as exc:
            return f"Error: travel guide lookup failed ({type(exc).__name__}: {exc})"
