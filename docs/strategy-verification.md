# Strategy advisor verification

The starter test suite covers seed reproducibility, deal/activity chronology, walkthrough scenarios, session isolation and reset; historical window boundaries, empty data, missing attributes, all-won/all-lost and small/overlapping cohorts; identical-cohort proposal deduplication; current affected deals; owner scopes; Markdown/JSON serialization; valid and rejected imports; preview/application switching; and optional AI validation/fallback.

Ollama tests mock successful structured output, unavailable models, timeouts, malformed output, unknown and duplicate evidence references. Payload checks exclude individual records, company/owner names, free-text notes and categorical labels. No model is installed or downloaded by this release. A live model integration has not been exercised.

The browser acceptance flow uses synthetic data only:

1. Open the demo, inspect pipeline health and the guided Juniper Cloud scenario.
2. Review the action queue, then step four of the guided tour.
3. Expand the Growth evidence and inspect cohort/remaining-population drilldowns.
4. Review the three six-week proposals; download and inspect Markdown and JSON.
5. Attempt an unconfigured AI draft and confirm local proposals remain visible.
6. Upload a valid fictional CSV, preview it, apply it and confirm its $42 pipeline.
7. Reject a negative-amount CSV; confirm the prior $42 workspace remains intact and there is no stale preview to apply.
8. Reset and confirm all 240 fictional deals return.

Screenshots in `docs/images` show only the seeded fictional demo or the explicitly fictional one-row import fixture. Docker verification uses a separate Compose project and loopback port, with the read-only filesystem, non-root user, temporary filesystem and healthcheck supplied by the starter.

Run the automated checks with `ruff check .`, `pytest -q` and `python scripts/check_release.py`; build/start with `docker compose up --build -d --wait`. The local acceptance run passed 66 tests. These checks do not claim causal validity or certify anonymization.
