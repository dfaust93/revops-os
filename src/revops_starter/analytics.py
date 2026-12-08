"""Sales metrics and explainable follow-up rules, evaluated at an explicit date."""

from datetime import date

from revops_starter.model import load_policy


def deal_rows(db, as_of, owner=None):
    """Read all deals; absent owners have a display label without altering input."""
    return db.execute("""
        SELECT d.*, COALESCE(NULLIF(TRIM(d.owner), ''), 'Unassigned') AS owner_label,
               s.probability, s.status, s.position,
               CAST(d.amount * s.probability AS DECIMAL(14,2)) AS weighted_amount,
               a.last_activity_on,
               date_diff('day', d.stage_entered_on, CAST(? AS DATE)) AS stage_days,
               date_diff('day', a.last_activity_on, CAST(? AS DATE)) AS inactive_days
        FROM deals d JOIN stages s ON d.stage = s.name
        LEFT JOIN (
            SELECT deal_id, MAX(occurred_on) AS last_activity_on
            FROM activities WHERE occurred_on <= CAST(? AS DATE) GROUP BY deal_id
        ) a USING (deal_id)
        WHERE (? IS NULL OR COALESCE(NULLIF(TRIM(d.owner), ''), 'Unassigned') = ?)
        ORDER BY s.position, d.company
    """, [as_of, as_of, as_of, owner, owner]).df()


def summary(db, as_of, owner=None):
    rows = deal_rows(db, as_of, owner)
    opened = rows[rows.status == "open"]
    quarter_start = date(as_of.year, ((as_of.month - 1) // 3) * 3 + 1, 1)
    won = rows[(rows.status == "won") & rows.closed_on.notna()]
    won = won[(won.closed_on.dt.date >= quarter_start) & (won.closed_on.dt.date <= as_of)]
    return {
        "open_pipeline": float(opened.amount.sum()),
        "weighted_forecast": float(opened.weighted_amount.sum()),
        "won_this_quarter": float(won.amount.sum()),
        "open_deals": len(opened),
    }


def action_queue(db, as_of, owner=None, policy=None):
    """Return one row per issue. Closed deals never enter the action queue."""
    policy = load_policy() if policy is None else policy
    issues = []
    for row in deal_rows(db, as_of, owner).itertuples():
        if row.status != "open":
            continue

        def add(code, priority, reason, action):
            issues.append({
                "deal_id": row.deal_id, "company": row.company, "owner": row.owner_label,
                "amount": float(row.amount), "stage": row.stage, "code": code,
                "priority": priority, "reason": reason, "suggested_action": action,
            })

        if row.owner_label == "Unassigned":
            add("missing_owner", "High", "No owner assigned", "Assign an accountable owner.")
        if (not isinstance(row.next_step, str) or not row.next_step.strip()
                or is_missing_date(row.next_step_due)):
            add("missing_next_step", "High", "Next step or due date is missing",
                "Agree a specific next step and due date.")
        elif row.next_step_due.date() < as_of:
            add("overdue_next_step", "High", f"Next step overdue since {row.next_step_due.date()}",
                "Confirm the next step with the buyer and update its due date.")
        if is_missing_date(row.last_activity_on):
            add("no_activity", "Medium", "No recorded activity as of the snapshot",
                "Check engagement and record the latest buyer interaction.")
        elif row.inactive_days >= policy["stale_activity_days"]:
            add("stale_activity", "Medium", f"No activity for {row.inactive_days} days",
                "Contact the buyer to confirm whether the evaluation is active.")
        if row.stage_days >= policy["stalled_stage_days"]:
            add("stalled_stage", "Medium", f"In {row.stage} for {row.stage_days} days",
                "Review stage exit criteria and agree a path forward.")
    return sorted(issues, key=lambda x: (x["priority"] != "High", -x["amount"], x["deal_id"], x["code"]))


def is_missing_date(value):
    # pandas NaT is unequal to itself; keep pandas out of the public input contract.
    return value is None or value != value
