# Failure log

One row per failure found in an eval run. Categories: tool/infrastructure, retrieval, planning, budget, playlist, format, grounding.

| Run | Case | Category | What went wrong (from the trace) | Fix | Result next run |
|---|---|---|---|---|---|
| eval-1 (3 cases) | all | tool/infrastructure | Secret was saved as `ANTHROPIC_KEY`, workflow read `ANTHROPIC_API_KEY`, so every run got an empty key | Workflow accepts either name | Fixed |
| eval-2 (3 cases) | all | eval design | "playlists_real" passed when no YouTube key was set ("not verified" counted as a pass), so 3/3 looked green while the playlist agent had fallen back to web search | Unverified now fails the check | Next run |
| eval-2 | all | eval design | LLM judge returned an empty reply (400-token cap too small) → no scores | Larger cap, robust parsing, finish_reason logged | Next run |
| eval-2 | goa-friends | tool | Weather geocoder didn't find "Panaji, Goa, India" | Retry with the first place name | Next run |
| eval-2 | goa, jaipur | tool | Web search sometimes returned no text ("empty search result") | One automatic retry, larger output cap | Next run |
| eval-3 (15 cases) | all 15 | summary | **15/15 pass every deterministic check.** Judge averages (1-5): feasibility 3.7, mood 4.6, playlist fit 2.9, grounding 3.3 | — | — |
| eval-3 | rishikesh, dubai, kyoto, hampi, tiny-budget | playlist | Playlists missed a requested language or genre (no Hindi rock, no English pop, no fusion, no English for Paris); explicit-content status unchecked | Playlist agent must cover every language and genre; tool now returns the first song titles so it can check language/genre/explicit tags | Next run |
| eval-3 | jaipur, ooty, tiny-budget | grounding | Last-year weather presented as a forecast ("no rain") | Prompt: call it typical, never promise no rain | Next run |
| eval-3 | munnar, coorg, varanasi, ladakh | planning | Pacing broke the plan's own rule (4 stops on a relaxed day; long drive after full sightseeing) | Prompt pacing rules for relaxed/family trips | Next run |
| eval-3 | goa, rishikesh, lisbon | budget | Paid items in the days missing from the budget (pickup fees, deposits, GST); flights excluded without saying so | Prompt: every paid item budgeted; exclusions noted | Next run |
| eval-3 | pondicherry, rishikesh | grounding | Self-contradictions ("both are free" vs fee unconfirmed; walk on a bridge flagged as closed) | Prompt: no contradictions | Next run |
