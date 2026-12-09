import csv
import io

import pytest

from revops_starter.advisor import advise
from revops_starter.imports import ACTIVITY_COLUMNS, DEAL_COLUMNS, csv_template, import_csv
from revops_starter.model import DEMO_DATE, demo_database


def csv_data(records, columns=DEAL_COLUMNS):
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=columns)
    writer.writeheader()
    writer.writerows(records)
    return stream.getvalue()


def record(**kwargs):
    return {"deal_id": "one", "company": "Example", "stage": "Won", "amount": "1234.56",
            "created_on": "2030-01-01", "stage_entered_on": "2030-05-01",
            "closed_on": "2030-05-01", **kwargs}


def test_success_optional_fields_and_activities():
    activities = csv_data([dict(activity_id="a", deal_id="one", occurred_on="2030-02-01",
                                kind="Call", note="Private note")], ACTIVITY_COLUMNS)
    db = import_csv(csv_data([record(segment="Small", source="Referral")]), activities, as_of=DEMO_DATE)
    assert db.execute("SELECT amount FROM deals").fetchone()[0].as_tuple().exponent == -2
    assert advise(db, DEMO_DATE)["historical_closed"] == 1
    assert db.execute("SELECT count(*) FROM activities").fetchone()[0] == 1
    db.close()
    assert "segment,source" in csv_template()
    assert csv_template("activities").startswith("activity_id,")
    db = import_csv(csv_data([record()], sorted(set(record()))), as_of=DEMO_DATE)
    assert db.execute("SELECT segment FROM deals").fetchone()[0] is None
    db.close()


@pytest.mark.parametrize("change", [
    {"deal_id": ""}, {"stage": "Unknown"}, {"company": ""}, {"amount": "-1"},
    {"amount": "NaN"}, {"amount": "Infinity"}, {"amount": "1.234"},
    {"amount": "1000000000000"}, {"amount": "x"}, {"created_on": "not-date"},
    {"created_on": "2030-05-02"}, {"closed_on": "2030-07-01"}, {"closed_on": ""},
    {"stage": "Discover"}, {"expected_close_on": "2029-01-01"},
    {"next_step_due": "2029-01-01"}, {"stage_entered_on": "2030-06-16"},
])
def test_rejected_import_preserves_workspace(change):
    existing = demo_database()
    before = existing.execute("SELECT * FROM deals ORDER BY deal_id").fetchall()
    with pytest.raises(ValueError):
        import_csv(csv_data([record(**change)]), as_of=DEMO_DATE)
    assert existing.execute("SELECT * FROM deals ORDER BY deal_id").fetchall() == before
    existing.close()


@pytest.mark.parametrize("content", [csv_template(), "deal_id,stage\nx,Won\n",
    csv_data([record(), record()]), "deal_id,deal_id\nx,x\n"])
def test_invalid_files(content):
    with pytest.raises(ValueError):
        import_csv(content, as_of=DEMO_DATE)


@pytest.mark.parametrize("changes", [{"deal_id": "missing"}, {"occurred_on": "2030-06-16"},
    {"occurred_on": "2029-12-31"}, {"note": ""}, {"activity_id": ""}])
def test_invalid_activities(changes):
    activity = dict(activity_id="a", deal_id="one", occurred_on="2030-02-01", kind="Call", note="Note")
    activity.update(changes)
    with pytest.raises(ValueError):
        import_csv(csv_data([record()]), csv_data([activity], ACTIVITY_COLUMNS), as_of=DEMO_DATE)


def test_currency_and_duplicate_activities():
    with pytest.raises(ValueError, match="USD"):
        import_csv(csv_data([record(currency="EUR")], DEAL_COLUMNS + ["currency"]), as_of=DEMO_DATE)
    activity = dict(activity_id="a", deal_id="one", occurred_on="2030-02-01", kind="Call", note="Note")
    with pytest.raises(ValueError):
        import_csv(csv_data([record()]), csv_data([activity, activity], ACTIVITY_COLUMNS), as_of=DEMO_DATE)
