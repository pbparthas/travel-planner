# Failure log

One row per failure found in an eval run. Categories: tool/infrastructure, retrieval, planning, budget, playlist, format, grounding.

| Run | Case | Category | What went wrong (from the trace) | Fix | Result next run |
|---|---|---|---|---|---|
| eval-1 (3 cases) | all | tool/infrastructure | Secret was saved as `ANTHROPIC_KEY`, workflow read `ANTHROPIC_API_KEY`, so every run got an empty key | Workflow accepts either name | Fixed |
| eval-2 (3 cases) | all | eval design | "playlists_real" passed when no YouTube key was set ("not verified" counted as a pass), so 3/3 looked green while the playlist agent had fallen back to web search | Unverified now fails the check | Next run |
| eval-2 | all | eval design | LLM judge returned an empty reply (400-token cap too small) → no scores | Larger cap, robust parsing, finish_reason logged | Next run |
| eval-2 | goa-friends | tool | Weather geocoder didn't find "Panaji, Goa, India" | Retry with the first place name | Next run |
| eval-2 | goa, jaipur | tool | Web search sometimes returned no text ("empty search result") | One automatic retry, larger output cap | Next run |
