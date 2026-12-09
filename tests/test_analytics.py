from copy import deepcopy
from datetime import date

import pytest

from revops_starter.analytics import action_queue, deal_rows, summary
from revops_starter.model import DEMO_DATE, create_database, demo_database, load_policy, seed_demo


@pytest.fixture
def db():
    connection = create_database()
    yield connection
    connection.close()


def insert_deal(db, deal_id, stage, amount, closed=None, owner="Example owner",
                step="Review plan", due="2030-06-16", entered="2030-06-10"):
    db.execute("INSERT INTO deals (deal_id, company, owner, stage, amount, created_on, stage_entered_on, expected_close_on, closed_on, next_step, next_step_due) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
               [deal_id, "Example Company", owner, stage, amount, "2030-04-01",
                entered, "2030-06-30", closed, step, due])


def test_forecast_excludes_closed_deals_and_wins_respect_quarter(db):
    insert_deal(db, "one", "Discover", 10000)
    insert_deal(db, "two", "Commit", 20000)
    insert_deal(db, "won", "Won", 7000, closed="2030-06-01")
    insert_deal(db, "prior", "Won", 9000, closed="2030-03-31")
    insert_deal(db, "future", "Won", 11000, closed="2030-06-16")
    insert_deal(db, "lost", "Lost", 50000, closed="2030-06-01")
    assert summary(db, DEMO_DATE) == {
        "open_pipeline": 30000, "weighted_forecast": 18500,
        "won_this_quarter": 7000, "open_deals": 2,
    }


def test_owner_filter_and_empty_metrics(db):
    insert_deal(db, "one", "Discover", 10000)
    insert_deal(db, "two", "Evaluate", 20000, owner=None)
    assert summary(db, DEMO_DATE, "Unassigned")["open_pipeline"] == 20000
    assert summary(db, DEMO_DATE, "Nobody")["open_pipeline"] == 0
    assert action_queue(db, DEMO_DATE, "Nobody") == []


def test_action_boundaries_and_closed_deal_exclusion(db):
    insert_deal(db, "one", "Evaluate", 10000, due="2030-06-15", entered="2030-05-25")
    insert_deal(db, "two", "Won", 20000, owner=None, step=None, due=None)
    db.execute("INSERT INTO activities VALUES ('a', 'one', '2030-06-01', 'Call', 'Example')")
    issues = action_queue(db, DEMO_DATE)
    assert {i["code"] for i in issues} == {"stale_activity", "stalled_stage"}
    assert {i["deal_id"] for i in issues} == {"one"}
    policy = load_policy()
    policy["stale_activity_days"] = 15
    policy["stalled_stage_days"] = 22
    assert action_queue(db, DEMO_DATE, policy=policy) == []


def test_missing_values_and_future_activity(db):
    insert_deal(db, "one", "Propose", 15000, owner=" ", step=" ", due=None)
    db.execute("INSERT INTO activities VALUES ('a', 'one', '2030-06-16', 'Call', 'Future')")
    issues = action_queue(db, DEMO_DATE)
    assert {i["code"] for i in issues} == {"missing_owner", "missing_next_step", "no_activity"}


def test_demo_reproducibility_reset_and_guided_scenario():
    db = demo_database()
    try:
        original = deal_rows(db, DEMO_DATE)
        original_activities = db.execute("SELECT * FROM activities ORDER BY activity_id").fetchall()
        assert len(original) == 240
        assert summary(db, DEMO_DATE)["open_deals"] == 16
        juniper = [i for i in action_queue(db, DEMO_DATE) if i["deal_id"] == "D-1007"]
        assert {i["code"] for i in juniper} == {
            "stale_activity", "stalled_stage", "overdue_next_step",
        }
        db.execute("UPDATE deals SET amount = 1 WHERE deal_id = 'D-1007'")
        with pytest.raises(ValueError, match="empty database"):
            seed_demo(db)
        replacement = demo_database()
        try:
            assert deal_rows(replacement, DEMO_DATE).equals(original)
            assert replacement.execute("SELECT * FROM activities ORDER BY activity_id").fetchall() == original_activities
            assert len(original_activities) == 262
        finally:
            replacement.close()
    finally:
        db.close()


def test_empty_database(db):
    assert summary(db, date(2030, 1, 1)) == {
        "open_pipeline": 0, "weighted_forecast": 0, "won_this_quarter": 0, "open_deals": 0,
    }
    assert action_queue(db, DEMO_DATE) == []


@pytest.mark.parametrize("mutation", ["duplicate", "probability", "currency", "threshold", "closed"])
def test_invalid_policy_is_rejected(mutation):
    policy = deepcopy(load_policy())
    if mutation == "duplicate":
        policy["stages"].append(policy["stages"][0])
    elif mutation == "probability":
        policy["stages"][0]["probability"] = 2
    elif mutation == "currency":
        policy["currency"] = "OTHER"
    elif mutation == "threshold":
        policy["stale_activity_days"] = 0
    else:
        policy["stages"][-1]["probability"] = 1
    with pytest.raises(ValueError):
        create_database(policy)
