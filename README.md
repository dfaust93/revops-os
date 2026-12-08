# RevOps OS

**Turn pipeline into progress.** A small, runnable revenue operations workspace built by Jay Singh.

Explore pipeline health, investigate stalled deals, and turn missing information into a clear action queue. The included product demo runs entirely on fictional data, with no credentials or CRM connection.

## Run the product demo

Requires Docker with Compose v2:

```bash
docker compose up --build -d --wait
```

Open **http://localhost:28601**. No account, API token or setup wizard required. The local port is bound to loopback.

Stop it with `docker compose down`. This starter is a local demo; public hosting requires your own access controls and deployment configuration.

## A three-minute walkthrough

Use **Take the guided tour** in the sidebar:

1. **Inspect pipeline health.** Compare open pipeline with weighted forecast and won revenue. Select an owner to see their book. Open “How these numbers work” to inspect the assumptions.
2. **Investigate a stalled deal.** The tour opens fictional **Juniper Cloud**: 32 days in Propose, 24 days without activity, and an overdue next step. Inspect the timeline and suggested follow-up.
3. **Find cleanup priorities.** Filter the Action queue to High priority. See missing owners, incomplete next steps and overdue follow-ups. Download the filtered queue as CSV.

**Reset demo** restores the 24 fictional deals and default filters for your session. Each visitor has an independent in-memory DuckDB. Reloading into a new session or restarting the process also creates a fresh demo. Changes are not persisted.

![Pipeline overview](docs/images/overview.png)

![Stalled-deal investigation](docs/images/deal-explorer.png)

![Action queue](docs/images/action-queue.png)

## What is included

| View | Question it answers |
| --- | --- |
| Overview | Where does revenue stand, and where are the follow-through gaps? |
| Deal explorer | What happened on this deal, and what needs to happen next? |
| Action queue | Which issues should the team address first, and why? |

The example pipeline has Discover, Evaluate, Propose, Commit, Won and Lost stages. Its probabilities and attention thresholds are illustrative, editable settings in `src/revops_starter/pipeline.json`. They are not fitted models or industry benchmarks. The included demo generator expects those six example stage names; replace the generator when adopting a different taxonomy.

The snapshot is fixed at **15 June 2030**, so the walkthrough is reproducible. Amounts are USD only. Open pipeline excludes won and lost deals. Weighted forecast is open amount multiplied by stage probability; it is not a period forecast or a promised outcome. Won revenue counts closures in the snapshot's calendar quarter through the snapshot date. Owner filtering applies across all three views; stage and company filters apply only to Deal explorer.

An open deal can produce multiple action rows. High priority means missing owner, missing next step/due date, or an overdue next step. Medium priority means missing activity, activity at least 14 days old, or at least 21 days in a stage. Due today is not overdue. Closed deals never enter the queue. Actions are suggestions; the app does not modify records, enroll contacts or send messages.

## Develop locally

Requires Python 3.11 or newer:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
streamlit run app.py
```

The native Streamlit URL defaults to http://localhost:8501.

```bash
ruff check .
pytest -q
python scripts/check_release.py
```

GitHub Actions runs lint, analytics/UI tests, structural checks, Docker build and container health verification. Structural checks and credential scanners supplement human privacy review; they do not certify content ownership.

## Extend the starter

The package is intentionally small: `model.py` creates and seeds the data model; `analytics.py` calculates metrics and explains attention rules; `app.py` presents the workspace. See [the input contract](docs/input-contract.md) for the tables a future connector must supply.

Live HubSpot ingestion, CRM writeback, enrichment, workflow automation, authentication and knowledge graphs are outside this first release. Start by replacing the fictional data loader with an adapter you control, normalizing amounts to USD and supplying an explicit reporting date. Do not point the demo reset function at your own dataset.

All company names, owners, activities, amounts and situations in this repository were authored for this demo. Any resemblance to real entities is coincidental.

MIT licensed. Copyright © 2026 Jay Singh.
