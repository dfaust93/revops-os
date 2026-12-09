"""Deterministic associations and reviewable experiments; no model required."""

import calendar
import json
import math
from datetime import timedelta
from statistics import median

from revops_starter.analytics import deal_rows
from revops_starter.model import load_policy

LIMITATION = (
    "Historical associations are not causal effects. Mix, selection and missing attributes may "
    "confound comparisons. Closed-deal analysis excludes unresolved sales cycles. "
    "Six weeks may be too short to observe wins; report immature outcomes separately."
)


def wilson(wins, total):
    if not total:
        return [0.0, 1.0]
    z = 1.959963984540054
    rate = wins / total
    divisor = 1 + z * z / total
    center = (rate + z * z / (2 * total)) / divisor
    radius = z * math.sqrt(rate * (1 - rate) / total + z * z / (4 * total**2)) / divisor
    return [max(0.0, center - radius), min(1.0, center + radius)]


def cohort(records):
    wins = [r for r in records if r.status == "won"]
    cycles = [(r.closed_on - r.created_on).days for r in wins]
    return {
        "closed": len(records), "won": len(wins), "lost": len(records) - len(wins),
        "win_rate": len(wins) / len(records) if records else None,
        "wilson_95": wilson(len(wins), len(records)),
        "median_won_cycle_days": median(cycles) if cycles else None,
    }


def advise(db, as_of, owner=None):
    """Return JSON-compatible findings/proposals scoped to the displayed owner.

    Historical window is (same calendar date last year, as_of], with Feb 29
    clamped to Feb 28. Future creations, closures and invalid chronology are excluded.
    """
    start = as_of.replace(year=as_of.year - 1, day=min(
        as_of.day, calendar.monthrange(as_of.year - 1, as_of.month)[1]))
    rows = list(deal_rows(db, as_of, owner).itertuples())
    closed = [r for r in rows if r.status in {"won", "lost"}
              and r.closed_on is not None and r.closed_on == r.closed_on
              and start < r.closed_on.date() <= as_of
              and r.created_on <= r.stage_entered_on <= r.closed_on]
    opened = [r for r in rows if r.status == "open"
              and r.created_on <= r.stage_entered_on
              and r.created_on.date() <= as_of and r.stage_entered_on.date() <= as_of]
    findings, proposals = [], []
    used_populations = set()
    for dimension in ("segment", "source"):
        values = sorted({str(getattr(r, dimension)).strip() for r in closed
                         if isinstance(getattr(r, dimension), str)
                         and str(getattr(r, dimension)).strip()})
        candidates = []
        for index, value in enumerate(values):
            members = [r for r in closed if getattr(r, dimension) is not None
                       and str(getattr(r, dimension)).strip() == value]
            member_ids = {r.deal_id for r in members}
            rest = [r for r in closed if r.deal_id not in member_ids]
            a, b = cohort(members), cohort(rest)
            difference = a["win_rate"] - b["win_rate"] if rest else None
            separated = (a["wilson_95"][0] > b["wilson_95"][1]
                         or b["wilson_95"][0] > a["wilson_95"][1])
            sufficient = (min(a["closed"], b["closed"]) >= 20
                          and difference is not None and separated
                          and abs(a["won"] * b["closed"] - b["won"] * a["closed"]) * 10
                          >= a["closed"] * b["closed"])
            finding = {
                "evidence_id": f"{dimension}-{index + 1}", "kind": dimension, "value": value,
                "cohort": a, "remaining_population": b, "difference_pp": (
                    round(difference * 100, 2) if difference is not None else None),
                "assessment": "historical association" if sufficient else "insufficient evidence",
                "affected_deals": sorted(member_ids),
                "comparison_deals": sorted(r.deal_id for r in rest),
                "limitations": LIMITATION,
            }
            findings.append(finding)
            if sufficient and difference > 0:
                candidates.append(finding)
        # One strongest positive comparison per dimension; identical cohorts share a proposal.
        for finding in sorted(candidates, key=lambda f: -f["difference_pp"]):
            population = tuple(finding["affected_deals"])
            if population in used_populations:
                continue
            used_populations.add(population)
            affected = sorted(r.deal_id for r in opened
                              if isinstance(getattr(r, dimension), str)
                              and getattr(r, dimension).strip() == finding["value"])
            proposals.append(proposal(finding, as_of, affected))
            break
    if not closed:
        findings.append({"evidence_id": "history-empty", "kind": "coverage",
                         "assessment": "insufficient evidence", "closed": 0,
                         "limitations": "No valid closed deals in the trailing-year window."})
    elif not any(f.get("kind") in {"segment", "source"} for f in findings):
        findings.append({"evidence_id": "attributes-missing", "kind": "coverage",
                         "assessment": "insufficient evidence", "closed": len(closed),
                         "limitations": "Segment and source attributes are missing."})
    threshold = load_policy()["stalled_stage_days"]
    stalled = [r for r in opened if r.stage_days >= threshold]
    for index, stage in enumerate(sorted({r.stage for r in stalled}), 1):
        members = [r for r in stalled if r.stage == stage]
        findings.append({
            "evidence_id": f"stalled-{index}", "kind": "stalled", "value": stage,
            "assessment": "current pipeline concentration", "stalled_deals": len(members),
            "open_deals_in_stage": sum(r.stage == stage for r in opened),
            "all_stalled_deals": len(stalled), "all_open_deals": len(opened),
            "value_exposed_usd": float(sum(r.amount for r in members)),
            "threshold_days": threshold,
            "affected_deals": sorted(r.deal_id for r in members),
            "limitations": "Value exposed is not recoverable revenue. Stage age does not prove "
                            "buyer inactivity; absent activity records indicate missing evidence.",
        })
    concentrations = [f for f in findings if f["kind"] == "stalled"]
    if concentrations:
        proposals.append(proposal(max(concentrations, key=lambda f: (
            f["stalled_deals"], f["value_exposed_usd"])), as_of))
    return {"as_of": as_of.isoformat(), "owner": owner, "window_start_exclusive": start.isoformat(),
            "window_end_inclusive": as_of.isoformat(), "historical_closed": len(closed),
            "findings": findings, "proposals": proposals[:3]}


def proposal(finding, as_of, affected_deals=None):
    recovery = finding["kind"] == "stalled"
    kind = finding["kind"]
    action = ("Review stage exit criteria, verify the latest buyer interaction, and agree a dated "
              "next step with each eligible deal." if recovery else
              f"Test a limited allocation toward {finding['value']} against a comparable "
              "remaining-population control; keep qualification and sales effort consistent.")
    metric = ("Share of enrolled deals with a buyer-confirmed next step within 14 days; "
              "compare stage progression with a matched control at week six." if recovery else
              "Qualified opportunities per account assigned, compared with a randomly assigned "
              "control at week six; track eventual won / closed and won cycle time separately.")
    return {
        "proposal_id": f"experiment-{finding['evidence_id']}",
        "title": f"{'Stage recovery' if recovery else 'Targeting' if kind == 'segment' else 'Source focus'}: {finding['value']}",
        "evidence_ids": [finding["evidence_id"]],
        "sample_sizes": ({"stalled": finding["stalled_deals"],
                          "open_in_stage": finding["open_deals_in_stage"]} if recovery else
                         {"cohort_closed": finding["cohort"]["closed"],
                          "remaining_closed": finding["remaining_population"]["closed"]}),
        "affected_deals": (finding["affected_deals"] if affected_deals is None else affected_deals),
        "recommended_action": action,
        "limitations": finding["limitations"],
        "experiment": {"duration_weeks": 6, "owner": "Assign an experiment owner",
                       "start_on": as_of.isoformat(),
                       "review_on": (as_of + timedelta(weeks=6)).isoformat(),
                       "success_metric": metric,
                       "success_rule": "Pre-register the target and sample size before starting; "
                                       "report denominators and uncertainty. No automatic rollout."},
    }


def brief_markdown(report):
    lines = ["# Sales strategy brief", f"Reporting date: {report['as_of']}",
             f"Owner filter: {report['owner'] or 'Everyone'}",
             f"Historical closure window: ({report['window_start_exclusive']}, "
             f"{report['window_end_inclusive']}]; {report['historical_closed']} closed deals.",
             "Associations are hypotheses for experiments, not causal promises.",
             report.get("data_notice", "") ]
    for item in report["proposals"]:
        lines.extend([f"\n## {item['title']}", item["recommended_action"],
                      f"Evidence: {', '.join(item['evidence_ids'])}",
                      f"Sample sizes: {json.dumps(item['sample_sizes'])}",
                      f"Affected deals: {', '.join(item['affected_deals'])}",
                      item["limitations"], "Six-week experiment:",
                      json.dumps(item["experiment"], indent=2)])
    lines.extend(["\n## Calculated evidence", "```json", json.dumps(report["findings"], indent=2), "```"])
    return "\n\n".join(lines)
