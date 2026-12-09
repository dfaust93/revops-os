import json
from datetime import date

import pytest

from revops_starter.advisor import advise, brief_markdown, wilson
from revops_starter.model import DEMO_DATE, create_database, demo_database


def add(db, i, *, stage="Won", segment="Growth", source="Referral", closed="2030-05-01",
        owner="Alex", created="2030-01-01", entered=None):
    db.execute("INSERT INTO deals VALUES (?, ?, ?, ?, 10000, ?, ?, ?, ?, NULL, NULL, ?, ?)",
               [str(i), "Private Company", owner, stage, created, entered or closed,
                closed, closed if stage != "Discover" else None, segment, source])


def test_demo_patterns_and_chronology():
    db = demo_database()
    report = advise(db, DEMO_DATE)
    assert report["historical_closed"] == 224
    assert len(report["proposals"]) == 3
    assert [p["title"] for p in report["proposals"]][:2] == [
        "Targeting: Growth", "Source focus: Referral"]
    assert db.execute("SELECT count(*) FROM deals WHERE created_on > stage_entered_on OR "
                      "stage_entered_on > COALESCE(closed_on, ?) OR closed_on > ?",
                      [DEMO_DATE, DEMO_DATE]).fetchone()[0] == 0
    assert db.execute("SELECT count(*) FROM activities a JOIN deals d USING(deal_id) "
                      "WHERE occurred_on < created_on OR occurred_on > COALESCE(closed_on, ?)",
                      [DEMO_DATE]).fetchone()[0] == 0
    assert json.loads(json.dumps(report)) == report
    assert "Six-week experiment" in brief_markdown(report)
    assert "not recoverable revenue" in brief_markdown(report)
    for p in report["proposals"]:
        assert p["experiment"]["duration_weeks"] == 6
        assert all(identifier.startswith("D-") for identifier in p["affected_deals"])
    db.close()


def test_empty_missing_attributes_and_owner_scope():
    db = create_database()
    assert advise(db, DEMO_DATE)["proposals"] == []
    add(db, 1, segment=None, source=None)
    report = advise(db, DEMO_DATE)
    assert report["findings"][0]["evidence_id"] == "attributes-missing"
    assert advise(db, DEMO_DATE, "Nobody")["historical_closed"] == 0
    add(db, 2, segment="Enterprise", owner=None)
    assert advise(db, DEMO_DATE, "Unassigned")["historical_closed"] == 1
    db.close()


@pytest.mark.parametrize("count,wins_a,wins_b,eligible", [
    (19, 19, 0, False), (20, 20, 0, True), (40, 22, 18, False),
    (20, 0, 0, False), (20, 20, 20, False), (50, 30, 25, False),
    (400, 200, 160, True),  # Exact 10pp must survive floating-point subtraction.
])
def test_cohort_evidence_thresholds_and_deduplication(count, wins_a, wins_b, eligible):
    db = create_database()
    for group, wins in [("A", wins_a), ("B", wins_b)]:
        for i in range(count):
            add(db, f"{group}{i}", stage="Won" if i < wins else "Lost", segment=group, source=group)
    report = advise(db, DEMO_DATE)
    # Identical segment and source populations must not duplicate an experiment.
    assert len(report["proposals"]) == (1 if eligible else 0)
    if not eligible:
        assert all(f["assessment"] == "insufficient evidence" for f in report["findings"])
    db.close()


def test_window_future_dates_cycles_and_missing_population():
    db = create_database()
    add(db, "start", closed="2029-06-15", created="2029-01-01")
    add(db, "inside", closed="2029-06-16", created="2029-01-01", source=None)
    add(db, "future", closed="2030-06-16")
    add(db, "invalid", closed="2030-05-01", created="2030-05-02")
    add(db, "end", closed="2030-06-15", segment=None, source=None)
    report = advise(db, DEMO_DATE)
    assert report["historical_closed"] == 2
    f = next(f for f in report["findings"] if f["kind"] == "segment")
    assert f["cohort"]["closed"] == f["remaining_population"]["closed"] == 1
    assert f["cohort"]["median_won_cycle_days"] == (date(2029, 6, 16) - date(2029, 1, 1)).days
    assert advise(db, date(2032, 2, 29))["window_start_exclusive"] == "2031-02-28"
    db.close()


def test_stalled_without_activity_is_not_inactivity_or_recoverable_revenue():
    db = create_database()
    add(db, "open", stage="Discover", closed="2030-05-01")
    add(db, "future", stage="Discover", closed="2030-07-01", created="2030-07-01")
    report = advise(db, DEMO_DATE)
    p = report["proposals"][0]
    assert p["affected_deals"] == ["open"]
    assert "missing evidence" in p["limitations"]
    assert report["findings"][-1]["value_exposed_usd"] == 10000
    assert len(wilson(0, 0)) == 2
    db.close()


def test_owner_scopes_all_evidence_and_exports():
    db = demo_database()
    for owner in ("Alex Morgan", "Unassigned", "Nobody"):
        allowed = {r[0] for r in db.execute(
            "SELECT deal_id FROM deals WHERE COALESCE(NULLIF(TRIM(owner), ''), 'Unassigned') = ?",
            [owner]).fetchall()}
        report = advise(db, DEMO_DATE, owner)
        for finding in report["findings"]:
            assert set(finding.get("affected_deals", [])) <= allowed
            assert set(finding.get("comparison_deals", [])) <= allowed
        for proposal in report["proposals"]:
            assert set(proposal["affected_deals"]) <= allowed
        assert f"Owner filter: {owner}" in brief_markdown(report)
    db.close()
