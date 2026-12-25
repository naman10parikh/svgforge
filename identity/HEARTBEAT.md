# Svgforge: heartbeat

What is checked, how often, and what happens on an anomaly. The nightly loop (`.github/workflows/loop.yml`, which
runs `evals/loop.py`) does the checks; it proposes, and a person decides.

| Check | Frequency | On an anomaly |
| --- | --- | --- |
| Unit tests (`ci.yml` only) and evals: lint gates, golden tasks, determinism, the MCP round trip | Every push to main and pull request (`ci.yml`); evals also nightly (`loop.yml`) | CI goes red and blocks the merge; the loop opens or updates the proposals issue. |
| The committed examples match their specs | Every push and nightly | The `examples-current` eval fails; rebuild with `svgforge build src/svgforge/examples --out examples`. |
| Glyphs measured with the fallback width | Nightly | A proposal to add the glyph's width to `src/svgforge/text.py`. |
| The run log | Every command | `svgforge runs` lists each run with its outcome and duration. |

## Health

- **Healthy:** CI is green on `main`, and the last loop run proposed nothing or its issue is triaged.
- **Warning:** a proposals issue has stayed open for more than a week.
- **Critical:** an eval fails on `main`. Fix it before any other change.

## Recovery

1. Read the failing eval in the CI log or in the loop's `proposals` artifact.
2. Search memory: `python3 scripts/memory_search.py "<symptom>"`.
3. Reproduce with `python3 evals/run.py`, fix the cause, add a test, and write the lesson in
   `memory/LEARNINGS.md`.
