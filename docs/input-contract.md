# Input contract

The starter uses three DuckDB tables. `create_database()` creates the schema and loads the stage configuration. `seed_demo()` supplies only fictional records; an adopter-owned loader can instead populate `deals` and `activities`. No connector is included in v0.1.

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

## Activities

`activities(activity_id VARCHAR PRIMARY KEY, deal_id VARCHAR REFERENCES deals(deal_id), occurred_on DATE, kind VARCHAR, note VARCHAR)`

Latest activity is the most recent occurrence on or before the reporting date. Future activities are ignored. Notes and kind are shown in the deal timeline.

## Reporting boundary

`deal_rows(db, as_of, owner=None)`, `summary(db, as_of, owner=None)` and `action_queue(db, as_of, owner=None, policy=None)` accept a DuckDB connection and a Python `date`. Owner filtering matches the displayed owner label. `summary` returns open_pipeline, weighted_forecast, won_this_quarter and open_deals. `action_queue` returns one dictionary per issue with deal_id, company, owner, amount, stage, code, priority, reason and suggested_action.

The current tables represent a single snapshot. The reporting date controls quarter and age calculations; it does not reconstruct historical stages or deal state. Adapters must load a snapshot consistent with that date, validate chronology, normalize currencies, and avoid loading unnecessary personal data. Pipeline history and multi-currency conversion are future capabilities.
