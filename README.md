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

4. **Explore evidence and strategy.** Compare historical segment/source cohorts, inspect deal evidence, and export a six-week strategy brief.

**Reset demo** restores the 240 fictional deals and default filters for your session. Each visitor has an independent in-memory DuckDB. Reloading into a new session or restarting the process also creates a fresh demo. Changes are not persisted.

![Pipeline overview](docs/images/overview.png)

![Stalled-deal investigation](docs/images/deal-explorer.png)

![Action queue](docs/images/action-queue.png)

![Strategy advisor](docs/images/strategy-advisor.png)

![Calculated strategy evidence](docs/images/strategy-evidence.png)

![CSV import preview](docs/images/import-preview.png)

## What is included

| View | Question it answers |
| --- | --- |
| Overview | Where does revenue stand, and where are the follow-through gaps? |
| Deal explorer | What happened on this deal, and what needs to happen next? |
| Action queue | Which issues should the team address first, and why? |
| Strategy advisor | Which historical associations and stalled-stage concentrations merit an experiment? |
| Import data | Is this CSV snapshot valid before I replace the session dataset? |

The example pipeline has Discover, Evaluate, Propose, Commit, Won and Lost stages. Its probabilities and attention thresholds are illustrative, editable settings in `src/revops_starter/pipeline.json`. They are not fitted models or industry benchmarks. The included demo generator expects those six example stage names; replace the generator when adopting a different taxonomy.

The snapshot is fixed at **15 June 2030**, so the walkthrough is reproducible. Amounts are USD only. Open pipeline excludes won and lost deals. Weighted forecast is open amount multiplied by stage probability; it is not a period forecast or a promised outcome. Won revenue counts closures in the snapshot's calendar quarter through the snapshot date. Owner filtering applies across all analytical views; stage and company filters apply only to Deal explorer.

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

The package is intentionally small: `model.py` creates and seeds the data model; `analytics.py` calculates metrics and explains attention rules; `advisor.py` proposes experiments; `imports.py` validates CSV snapshots; `local_ai.py` handles optional aggregate synthesis; `app.py` presents the workspace. See [the input contract](docs/input-contract.md) for the tables a future connector must supply.

Live HubSpot ingestion, CRM writeback, enrichment, workflow automation, authentication and knowledge graphs are outside this first release. Start by replacing the fictional data loader with an adapter you control, normalizing amounts to USD and supplying an explicit reporting date. Do not point the demo reset function at your own dataset.

All company names, owners, activities, amounts and situations in the shipped demo were authored or generated for this demo. Any resemblance to real entities is coincidental.

MIT licensed. Copyright © 2026 Jay Singh.

## Strategy advisor and fictional history

Open **Strategy advisor** or step four of the guided tour. Expand calculated evidence to inspect cohort and remaining-population records, won/closed denominators, Wilson intervals and median won sales cycles. Review up to three six-week experiments and download the Markdown brief or JSON evidence. Downloads respect the workspace owner filter. Execution and persistent experiment tracking remain outside this release.

The demo now contains **240 fictional deals**: the original 24 walkthrough records and 216 historical closures. Python `random.Random(73021)` and Faker `en_US` with instance seed `73021` generate the history at runtime. Faker supplies new company names, owner names and activity text. Historical closures span the preceding 365 days. Four 54-deal cells deliberately plant these win counts:

| Segment | Source | Won / closed |
| --- | --- | --- |
| Growth | Referral | 49 / 54 |
| Growth | Outbound | 32 / 54 |
| Enterprise | Referral | 27 / 54 |
| Enterprise | Outbound | 5 / 54 |

Growth won cycles are 18–35 days; Enterprise cycles are 55–95 days. The walkthrough records add eight recent closures and preserve the stalled Propose scenario. These patterns demonstrate functionality and **are not market evidence**. Fictional generation is not anonymization of real records. No generated DuckDB file is distributed.

Comparisons use closures in **(same calendar date last year, reporting date]**, clamping leap day to February 28. Win rate is won ÷ closed; cycle medians include won deals only. Each nonblank segment/source is compared against all remaining deals, including missing labels. Both groups need 20 closed deals, at least a 10 percentage-point win-rate difference, and non-overlapping 95% Wilson intervals. Smaller/weaker comparisons display insufficient evidence. One strongest positive experiment per dimension is proposed, with identical historical populations deduplicated. Evidence drilldowns list historical records; each proposal lists matching current open deals, while future targeting still requires qualification. This is exploratory, without multiple-comparison correction; associations may reflect confounding and do not promise causal uplift.

Stalled-stage findings summarize current stage-age concentrations. Amounts mean value exposed, not recoverable revenue. Missing activity records do not establish buyer inactivity. Six-week experiments include an owner placeholder, metric and review date; eventual wins need a longer maturation period.

## CSV snapshots

In **Import data**, download the CSV templates, select a reporting date and upload a deals CSV plus optional activities CSV. Validation and preview happen before you choose **Use this validated dataset**. Invalid files leave the current workspace unchanged. Stage names must match the supplied mapping and amounts must already be USD. See the [input contract](docs/input-contract.md).

Imports stay in the session's memory without application-level persistence. **Reset demo** restores all 240 fictional deals, the fixed reporting date and default filters. Owner filters apply to all analytical views and their exports. Stage/company filters remain specific to Deal explorer.

## Optional local Ollama

All calculations and baseline experiments work without AI. Install/configure Ollama and provision your chosen model yourself; the app never installs or downloads models. Set the server environment before starting Streamlit:

```bash
export OLLAMA_URL=http://localhost:11434
export OLLAMA_MODEL=your-installed-model
streamlit run app.py
```

For Docker Desktop, point the container at the host with `OLLAMA_URL=http://host.docker.internal:11434`. Compose forwards `OLLAMA_URL` and `OLLAMA_MODEL`; on Linux add a `host.docker.internal:host-gateway` host mapping if needed. Ollama must listen on an interface reachable by the container; keep access restricted to your local environment.

Choose **Draft strategy with local AI** explicitly. The app uses Ollama's [JSON-schema structured-output interface](https://docs.ollama.com/capabilities/structured-outputs) with a 30-second timeout. Only aggregate statistics and opaque evidence IDs are sent: no company/owner names, segment/source/stage labels, activity notes, deal IDs or individual records. The configured server receives those aggregates; use an endpoint you control. Response structure and evidence references are validated. Model prose is labeled an AI draft and may still be wrong; authoritative numbers remain in calculated evidence. Timeout, missing configuration/model or invalid output preserves local proposals. AI drafts clear on owner/dataset changes and can be downloaded separately.
