"""Validate CSV snapshots into a fresh in-memory database before workspace replacement."""

import csv
import io
from datetime import date
from decimal import Decimal, InvalidOperation

from revops_starter.model import create_database

DEAL_COLUMNS = ["deal_id", "company", "owner", "stage", "amount", "created_on", "stage_entered_on",
                "expected_close_on", "closed_on", "next_step", "next_step_due", "segment", "source"]
REQUIRED = {"deal_id", "company", "stage", "amount", "created_on", "stage_entered_on", "closed_on"}
ACTIVITY_COLUMNS = ["activity_id", "deal_id", "occurred_on", "kind", "note"]


def csv_template(kind="deals"):
    return ",".join(DEAL_COLUMNS if kind == "deals" else ACTIVITY_COLUMNS) + "\n"


def read_csv(content, required):
    if isinstance(content, bytes):
        content = content.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(content))
    if not required <= set(reader.fieldnames or []):
        raise ValueError(f"Missing required columns: {', '.join(sorted(required))}")
    if len(reader.fieldnames) != len(set(reader.fieldnames)):
        raise ValueError("Duplicate CSV column names")
    result = []
    for row in reader:
        if None in row or any(value is None for value in row.values()):
            raise ValueError("Every CSV row must match its header")
        result.append({key: value.strip() or None for key, value in row.items()})
    return result


def parsed_date(value, label, required=False):
    if value is None and not required:
        return None
    try:
        parsed = date.fromisoformat(value)
        if parsed.isoformat() != value:
            raise ValueError
        return parsed
    except (ValueError, TypeError):
        raise ValueError(f"{label} must be an ISO date (YYYY-MM-DD)") from None


def import_csv(deals_csv, activities_csv=None, *, as_of, policy=None):
    """Return a validated candidate DB. Caller swaps it only after explicit preview acceptance.

    No existing connection is accepted or mutated. No files are written.
    """
    db = create_database(policy)
    try:
        stages = dict(db.execute("SELECT name, status FROM stages").fetchall())
        rows = read_csv(deals_csv, REQUIRED)
        if not rows:
            raise ValueError("Deals CSV must contain at least one record")
        ids, dates, deals = set(), {}, []
        for row in rows:
            identifier = row.get("deal_id")
            if not identifier or identifier in ids:
                raise ValueError("Deal IDs must be nonblank and unique")
            ids.add(identifier)
            if not row.get("company") or row.get("stage") not in stages:
                raise ValueError(f"{identifier}: company required and stage must match pipeline mapping")
            if (row.get("currency") or "USD") != "USD":
                raise ValueError("Only USD amounts are accepted; normalize before import")
            try:
                amount = Decimal(row.get("amount") or "")
                if (not amount.is_finite() or amount < 0 or amount >= Decimal("1000000000000")
                        or amount != amount.quantize(Decimal(".01"))):
                    raise InvalidOperation
            except (InvalidOperation, ValueError):
                raise ValueError(f"{identifier}: amount must be a nonnegative USD decimal, max two decimals") from None
            created = parsed_date(row.get("created_on"), "created_on", True)
            entered = parsed_date(row.get("stage_entered_on"), "stage_entered_on", True)
            closed = parsed_date(row.get("closed_on"), "closed_on")
            expected = parsed_date(row.get("expected_close_on"), "expected_close_on")
            due = parsed_date(row.get("next_step_due"), "next_step_due")
            if not created <= entered <= as_of:
                raise ValueError(f"{identifier}: require created_on <= stage_entered_on <= reporting date")
            status = stages[row["stage"]]
            if (status == "open" and closed is not None) or (status != "open" and closed is None):
                raise ValueError(f"{identifier}: closed_on must match open/closed stage status")
            if closed is not None and not entered <= closed <= as_of:
                raise ValueError(f"{identifier}: closure must follow stage entry and not be in the future")
            if (expected and expected < created) or (due and due < created):
                raise ValueError(f"{identifier}: expected close and next step cannot precede creation")
            dates[identifier] = (created, closed)
            deals.append((identifier, row["company"], row.get("owner"), row["stage"], amount,
                          created, entered, expected, closed, row.get("next_step"), due,
                          row.get("segment"), row.get("source")))
        activities, activity_ids = [], set()
        if activities_csv is not None:
            for row in read_csv(activities_csv, set(ACTIVITY_COLUMNS)):
                identifier, deal_id = row["activity_id"], row["deal_id"]
                if not identifier or identifier in activity_ids or deal_id not in ids:
                    raise ValueError("Activity IDs must be unique and reference an imported deal")
                activity_ids.add(identifier)
                occurred = parsed_date(row["occurred_on"], "occurred_on", True)
                created, closed = dates[deal_id]
                if not created <= occurred <= (closed or as_of):
                    raise ValueError("Activity date must fall between deal creation and closure/reporting date")
                if not row["kind"] or not row["note"]:
                    raise ValueError("Activity kind and note are required")
                activities.append((identifier, deal_id, occurred, row["kind"], row["note"]))
        db.executemany("INSERT INTO deals VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", deals)
        if activities:
            db.executemany("INSERT INTO activities VALUES (?, ?, ?, ?, ?)", activities)
        return db
    except Exception:
        db.close()
        raise
