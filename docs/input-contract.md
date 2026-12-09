# Input contract

The starter uses three DuckDB tables. `create_database()` creates the schema and loads the stage configuration. `seed_demo()` supplies only fictional records; an adopter-owned loader can instead populate `deals` and `activities`. CSV preview/import is included; no live CRM connector is included.

## Stages

`stages(name VARCHAR PRIMARY KEY, probability DOUBLE, status VARCHAR, position INTEGER)`

The configuration supplies unique stage names, probabilities between zero and one, and status `open`, `won` or `lost`. Won probability must be one; lost probability must be zero. Position determines presentation order. The shipped seed generator requires the supplied six example stage names.

## Deals

| Column | Type | Meaning |
| --- | --- | --- |
| deal_id | VARCHAR, primary key | Stable source identifier |
| company | VARCHAR, required | Display name |
| owner | VARCHAR, nullable | Display name; blank values display as Unassigned |
| stage | VARCHAR, required | Foreign key to stages.name |
| amount | DECIMAL(14,2), nonnegative | Deal amount, normalized to USD |
| created_on | DATE, required | Creation date |
| stage_entered_on | DATE, required | Date the current stage began |
| expected_close_on | DATE, nullable | Expected closure date; not used to time-bound weighted forecast |
| closed_on | DATE, nullable | Actual closure date; required for a won deal to count in quarterly revenue |
| next_step | VARCHAR, nullable | Concrete follow-up |
| next_step_due | DATE, nullable | Follow-up due date |
| segment | VARCHAR, nullable | Fictional/demo or adopter-defined segment |
| source | VARCHAR, nullable | Acquisition source |

## Activities

`activities(activity_id VARCHAR PRIMARY KEY, deal_id VARCHAR REFERENCES deals(deal_id), occurred_on DATE, kind VARCHAR, note VARCHAR)`

Latest activity is the most recent occurrence on or before the reporting date. Future activities are ignored. Notes and kind are shown in the deal timeline.

## Reporting boundary

`deal_rows(db, as_of, owner=None)`, `summary(db, as_of, owner=None)` and `action_queue(db, as_of, owner=None, policy=None)` accept a DuckDB connection and a Python `date`. Owner filtering matches the displayed owner label. `summary` returns open_pipeline, weighted_forecast, won_this_quarter and open_deals. `action_queue` returns one dictionary per issue with deal_id, company, owner, amount, stage, code, priority, reason and suggested_action.

The current tables represent a single snapshot. The reporting date controls quarter and age calculations; it does not reconstruct historical stages or deal state. Adapters must load a snapshot consistent with that date, validate chronology, normalize currencies, and avoid loading unnecessary personal data. Pipeline history and multi-currency conversion are future capabilities.


## CSV validation and replacement

Download header-only templates in Import data. Deals require columns `deal_id`, `company`, `stage`, `amount`, `created_on`, `stage_entered_on`, `closed_on`; all other deal columns are optional. `closed_on` is blank for open stages and required for won/lost stages. Optional `currency` must be USD (absent means USD); amounts must be finite, nonnegative, less than 1 trillion and have at most two decimal places. No currency conversion is performed.

IDs must be nonblank and unique, stages must match configured names, and ISO dates must satisfy creation ≤ stage entry ≤ closure/reporting date. Expected close and next-step dates cannot precede creation; future expected/due dates are allowed. Closed dates cannot be future dates. Optional activities require all five documented columns, unique IDs and known deal references; their dates must fall between creation and closure/reporting date. Blank activity kind/note is rejected. Missing activities mean missing evidence, not buyer inactivity.

`import_csv(deals_csv, activities_csv=None, *, as_of, policy=None)` creates a fresh in-memory connection or raises a validation error. It never mutates an existing workspace. The UI previews at most 50 records and swaps the connection only after explicit acceptance. Failed validation clears any older preview and preserves current records. No imported records are written to disk by the application. Reset closes the imported connection and restores the fictional demo.

## Advisor interface

`advise(db, as_of, owner=None)` returns JSON-compatible findings, evidence IDs, sample sizes, deal drilldown IDs and up to three strategy proposals. It applies the same displayed-owner matching as existing views. `brief_markdown(report)` creates the downloadable brief. Historical closure comparisons use `(same calendar date last year, as_of]`, leap day clamped to February 28; future closures and invalid chronology are excluded. The snapshot cannot reconstruct past open pipeline. See the README for Wilson thresholds, limitations and seeded patterns. No model is required. Optional Ollama input is a numeric aggregate allowlist; individual records and user-supplied labels never enter its prompt.
