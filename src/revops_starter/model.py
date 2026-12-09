"""Input contract and illustrative policy. No CRM credentials or external calls."""

import json
import random
from datetime import date, timedelta
from importlib.resources import files

import duckdb
from faker import Faker

DEMO_DATE = date(2030, 6, 15)


def load_policy():
    return json.loads(files("revops_starter").joinpath("pipeline.json").read_text())


def create_database(policy=None):
    """Create an empty, session-local DuckDB using the documented table contract."""
    policy = load_policy() if policy is None else policy
    stages = policy["stages"]
    names = [stage["name"] for stage in stages]
    if not stages or len(set(names)) != len(names):
        raise ValueError("Pipeline stages must have unique names")
    if policy["currency"] != "USD":
        raise ValueError("The starter supports USD only; normalize amounts before loading")
    for key in ("stale_activity_days", "stalled_stage_days"):
        if not isinstance(policy[key], int) or policy[key] < 1:
            raise ValueError(f"{key} must be a positive integer")
    for stage in stages:
        if stage["status"] not in {"open", "won", "lost"}:
            raise ValueError("Stage status must be open, won or lost")
        if not 0 <= stage["probability"] <= 1:
            raise ValueError("Stage probability must be between zero and one")
        if stage["status"] in {"won", "lost"}:
            expected = 1.0 if stage["status"] == "won" else 0.0
            if stage["probability"] != expected:
                raise ValueError("Won and lost probabilities must be one and zero")
    db = duckdb.connect(":memory:")
    db.execute("""
        CREATE TABLE stages (
            name VARCHAR PRIMARY KEY, probability DOUBLE NOT NULL,
            status VARCHAR NOT NULL, position INTEGER NOT NULL
        );
        CREATE TABLE deals (
            deal_id VARCHAR PRIMARY KEY, company VARCHAR NOT NULL,
            owner VARCHAR, stage VARCHAR NOT NULL REFERENCES stages(name),
            amount DECIMAL(14,2) NOT NULL CHECK (amount >= 0),
            created_on DATE NOT NULL, stage_entered_on DATE NOT NULL,
            expected_close_on DATE, closed_on DATE,
            next_step VARCHAR, next_step_due DATE,
            segment VARCHAR, source VARCHAR
        );
        CREATE TABLE activities (
            activity_id VARCHAR PRIMARY KEY,
            deal_id VARCHAR NOT NULL REFERENCES deals(deal_id),
            occurred_on DATE NOT NULL, kind VARCHAR NOT NULL, note VARCHAR NOT NULL
        );
    """)
    db.executemany("INSERT INTO stages VALUES (?, ?, ?, ?)", [
        (s["name"], s["probability"], s["status"], i) for i, s in enumerate(stages)
    ])
    return db


def seed_demo(db, as_of=DEMO_DATE):
    """Seed an empty demo database atomically; refuse to overwrite existing records."""
    if db.execute("SELECT COUNT(*) FROM deals").fetchone()[0]:
        raise ValueError("Seed requires an empty database; create a new demo session to reset")
    companies = [
        "Cedar Kite", "Orbit Lantern", "Copper Meadow", "Paper Comet",
        "Velvet Harbor", "Maple Circuit", "Juniper Cloud", "Silver Acorn",
        "Mosaic Finch", "Amber Compass", "Willow Pixel", "Coral Notebook",
        "Indigo Orchard", "Quartz Sail", "Birch Telescope", "Saffron Bridge",
        "Pebble Rocket", "Linen Valley", "Cobalt Fern", "Apricot Signal",
        "Plum Lighthouse", "Ivory Sprout", "Teal Workshop", "Golden Canoe",
    ]
    owners = ["Alex Morgan", "Robin Ellis", "Casey Lane", "Jordan Reed"]
    stage_names = [r[0] for r in db.execute("SELECT name FROM stages ORDER BY position").fetchall()]
    if stage_names != ["Discover", "Evaluate", "Propose", "Commit", "Won", "Lost"]:
        raise ValueError("The built-in demo requires the supplied example stages")
    rows, activities = [], []
    fake = Faker("en_US")
    fake.seed_instance(73021)
    rng = random.Random(73021)
    for i, company in enumerate(companies):
        deal_id = f"D-{1001 + i}"
        stage = stage_names[i % 4] if i < 16 else ("Won" if i < 21 else "Lost")
        closed = as_of - timedelta(days=(i - 15) * 4) if i >= 16 else None
        age = 4 + (i * 7) % 35
        step = ["Book discovery call", "Share evaluation plan", "Review proposal", "Confirm signature date"][i % 4]
        due = as_of + timedelta(days=(i % 5) - 2)
        owner = owners[(i + i // 4) % 4]
        if i in {2, 10}:
            step, due = None, None
        if i in {5, 12}:
            owner = None
        if i == 6:
            age, step, due = 32, "Confirm evaluation feedback", as_of - timedelta(days=6)
        rows.append((deal_id, company, owner, stage, 8000 + (i % 9) * 4500,
                     as_of - timedelta(days=65 + i), closed or as_of - timedelta(days=age),
                     closed or as_of + timedelta(days=10 + i), closed, step, due,
                     "Growth" if i % 2 == 0 else "Enterprise",
                     "Referral" if i % 3 == 0 else "Outbound"))
        if i != 10:
            recency = 24 if i == 6 else (i * 3) % 22
            for offset, kind, note in [
                (recency + 7, "Email", "Shared a fictional product overview."),
                (recency, "Meeting", "Discussed goals and agreed to review next steps."),
            ]:
                activities.append((f"A-{i}-{offset}", deal_id,
                                   min(as_of - timedelta(days=offset), closed or as_of), kind, note))
    # Balanced 2x2 cells isolate the planted segment and source associations.
    # Walkthrough identities above remain stable; new identities/text use Faker.
    historical_owners = [fake.name() for _ in range(4)]
    for i in range(216):
        cell, within = divmod(i, 54)
        segment = "Growth" if cell < 2 else "Enterprise"
        source = "Referral" if cell % 2 == 0 else "Outbound"
        wins = [49, 32, 27, 5][cell]
        won = within < wins
        closed = as_of - timedelta(days=1 + (within * 6 + cell * 13) % 365)
        cycle = rng.randint(18, 35) if segment == "Growth" else rng.randint(55, 95)
        created = closed - timedelta(days=cycle)
        deal_id = f"H-{i + 1:04d}"
        rows.append((deal_id, fake.company(), historical_owners[i % 4],
                     "Won" if won else "Lost", 8000 + rng.randrange(20) * 2500,
                     created, closed, closed, closed, None, None, segment, source))
        activities.append((f"HA-{i}", deal_id, created + timedelta(days=3),
                           "Meeting", fake.sentence()))
    db.execute("BEGIN")
    try:
        db.executemany("INSERT INTO deals VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
        db.executemany("INSERT INTO activities VALUES (?, ?, ?, ?, ?)", activities)
        db.execute("COMMIT")
    except Exception:
        db.execute("ROLLBACK")
        raise


def demo_database():
    db = create_database()
    seed_demo(db)
    return db
