"""Streamlit entrypoint. Each visitor gets an isolated, resettable demo database."""

import json
from datetime import date
from html import escape

import pandas as pd
import streamlit as st

from revops_starter.advisor import advise, brief_markdown
from revops_starter.analytics import action_queue, deal_rows, summary
from revops_starter.imports import csv_template, import_csv
from revops_starter.local_ai import draft_strategy
from revops_starter.model import DEMO_DATE, demo_database, load_policy

st.set_page_config(page_title="RevOps OS · Pipeline workspace", page_icon="◈", layout="wide")
st.markdown("""
<style>
.stApp {background: #f6f8fb;}
.block-container {padding-top: 2rem; max-width: 1440px;}
[data-testid="stSidebar"] {background: #eef2f7;}
h1,h2,h3 {letter-spacing: -.035em; color: #172942;}
[data-testid="stMetric"] {background:white; border:1px solid #e2e8f0;
  border-radius:14px; padding:18px;}
.hero {background:#142840; color:#fff; border-radius:18px; padding:26px 30px; margin-bottom:22px;}
.hero h1 {color:white; margin:6px 0; font-size:2.5rem;}
.hero p {color:#c5d4e7; margin:0; max-width:760px;}
.eyebrow {color:#8de0c3; font-size:.76rem; font-weight:700; letter-spacing:.16em;}
.guide {border-left:4px solid #1b9873; background:#eaf6f1; border-radius:8px;
  padding:16px 20px; margin:12px 0 20px; color:#183d35;}
.pill {display:inline-block; background:#e3f4ed; color:#176b51; padding:4px 10px;
  border-radius:20px; font-size:.8rem; margin-bottom:8px;}
</style>
""", unsafe_allow_html=True)

if "db" not in st.session_state:
    st.session_state.db = demo_database()
    st.session_state.view = "Overview"
    st.session_state.owner = "Everyone"
    st.session_state.scenario = "Explore freely"
    st.session_state.deal = "D-1007"
    st.session_state.as_of = DEMO_DATE
    st.session_state.dataset = "Fictional demo"

db = st.session_state.db
policy = load_policy()


def scenario_changed():
    scenario = st.session_state.scenario
    st.session_state.owner = "Everyone"
    st.session_state.stage_filter = []
    st.session_state.search = ""
    if scenario == "2 · Investigate a stalled deal":
        st.session_state.view = "Deal explorer"
        st.session_state.deal = "D-1007"
    elif scenario == "3 · Find cleanup priorities":
        st.session_state.view = "Action queue"
    elif scenario == "4 · Explore evidence and strategy":
        st.session_state.view = "Strategy advisor"
    else:
        st.session_state.view = "Overview"


def reset_demo():
    replacement = demo_database()
    st.session_state.db = replacement
    db.close()
    for key in ("stage_filter", "search", "priority_filter"):
        st.session_state.pop(key, None)
    st.session_state.owner = "Everyone"
    st.session_state.view = "Overview"
    st.session_state.scenario = "Explore freely"
    st.session_state.deal = "D-1007"
    st.session_state.as_of = DEMO_DATE
    st.session_state.dataset = "Fictional demo"
    clear_drafts()
    st.session_state.reset_done = True


def clear_drafts():
    for key in ("ai_draft", "ai_scope", "import_preview"):
        value = st.session_state.pop(key, None)
        if key == "import_preview" and value:
            value["db"].close()


def apply_import():
    preview = st.session_state.pop("import_preview")
    old = st.session_state.db
    st.session_state.db = preview["db"]
    st.session_state.as_of = preview["as_of"]
    st.session_state.dataset = "Imported CSV snapshot"
    st.session_state.owner = "Everyone"
    st.session_state.scenario = "Explore freely"
    st.session_state.view = "Strategy advisor"
    for key in ("stage_filter", "search", "priority_filter"):
        st.session_state.pop(key, None)
    clear_drafts()
    old.close()


with st.sidebar:
    st.markdown("### ◈ RevOps OS")
    st.caption("A clearer path from pipeline to action.")
    st.divider()
    st.markdown("**PRODUCT DEMO**")
    st.selectbox("Take the guided tour", [
        "Explore freely", "1 · Inspect pipeline health",
        "2 · Investigate a stalled deal", "3 · Find cleanup priorities",
        "4 · Explore evidence and strategy",
    ], key="scenario", on_change=scenario_changed,
        disabled=st.session_state.dataset != "Fictional demo")
    owners = [r[0] for r in db.execute("""
        SELECT DISTINCT COALESCE(NULLIF(TRIM(owner), ''), 'Unassigned')
        FROM deals ORDER BY 1
    """).fetchall()]
    st.selectbox("Workspace owner", ["Everyone"] + owners, key="owner")
    st.divider()
    st.caption(st.session_state.dataset.upper())
    count = db.execute("SELECT COUNT(*) FROM deals").fetchone()[0]
    st.write(f"{count} deals · USD")
    st.caption(f"Snapshot: {st.session_state.as_of:%d %B %Y}. Session-local, in-memory data.")
    st.button("Reset demo", on_click=reset_demo, width="stretch")
    st.caption("Replaces this session dataset with the fictional demo and resets filters.")

st.markdown("""
<div class="hero"><div class="eyebrow">REVENUE OPERATIONS / STARTER WORKSPACE</div>
<h1>Turn pipeline into progress.</h1>
<p>Know where revenue stands, see what needs attention, and give every deal a clear next move.</p>
</div>
""", unsafe_allow_html=True)
st.radio("Workspace view", ["Overview", "Deal explorer", "Action queue", "Strategy advisor", "Import data"],
         horizontal=True, key="view", label_visibility="collapsed")
if st.session_state.pop("reset_done", False):
    st.success("Demo restored. All 240 fictional deals and default filters are ready.")

scenario = st.session_state.scenario
guides = {
    "4 · Explore evidence and strategy": "<b>04 / Evidence to experiment.</b> Inspect the trailing-year segment and source comparisons. Open a proposal, review its limitations, then download the six-week brief. Fictional patterns demonstrate functionality; they are not market evidence.",
    "1 · Inspect pipeline health": "<b>01 / Understand the pipeline.</b> Compare open value with its probability-weighted estimate. Won revenue is shown separately. Try an owner filter to inspect one seller's book.",
    "2 · Investigate a stalled deal": "<b>02 / Follow the signal.</b> Juniper Cloud has sat in Propose for 32 days. Inspect its activity, overdue next step, and suggested follow-up below.",
    "3 · Find cleanup priorities": "<b>03 / Make the next move.</b> Start with High priority issues. Missing owners and incomplete next steps are actionable data gaps; a deal may have several issues.",
}
if scenario in guides:
    st.markdown(f'<div class="guide">{guides[scenario]}</div>', unsafe_allow_html=True)

owner = None if st.session_state.owner == "Everyone" else st.session_state.owner
as_of = st.session_state.as_of
rows = deal_rows(db, as_of, owner)
issues = action_queue(db, as_of, owner)
money = lambda value: f"${value:,.0f}"  # noqa: E731

if st.session_state.view == "Overview":
    st.subheader("Your pipeline, at a glance")
    st.caption("One snapshot. Explicit assumptions. A practical place to start the revenue review.")
    totals = summary(db, as_of, owner)
    metrics = st.columns(4)
    for col, label, value in zip(metrics,
        ["Open pipeline", "Weighted forecast", "Won this quarter", "Deals needing attention"],
        [money(totals["open_pipeline"]), money(totals["weighted_forecast"]),
         money(totals["won_this_quarter"]), str(len({i["deal_id"] for i in issues}))]):
        col.metric(label, value)
    left, right = st.columns([1.5, 1], gap="large")
    with left:
        st.markdown("### Where value sits")
        opened = rows[rows.status == "open"]
        stages = [s["name"] for s in policy["stages"] if s["status"] == "open"]
        breakdown = opened.groupby("stage").amount.sum().reindex(stages, fill_value=0)
        st.bar_chart(breakdown.rename("Open value (USD)"), color="#218c73", horizontal=True)
    with right:
        st.markdown("### Follow-through signals")
        st.caption("Issue counts can overlap across deals.")
        labels = {"overdue_next_step": "Overdue next steps", "stale_activity": "Older recorded activity",
                  "stalled_stage": "Stalled deals", "missing_next_step": "Incomplete next steps",
                  "missing_owner": "Unassigned deals", "no_activity": "No recorded activity"}
        for code, label in labels.items():
            count = sum(i["code"] == code for i in issues)
            st.write(f"**{count:02d}**  {label}")
    with st.expander("How these numbers work"):
        st.write("Open pipeline sums open deal amounts. Weighted forecast sums each open amount × its stage probability; it is a snapshot estimate, not a predicted outcome or a time-bounded forecast. Won revenue includes deals closed in the snapshot's calendar quarter through the snapshot date.")
        st.dataframe(pd.DataFrame(policy["stages"]), hide_index=True, width="stretch")
        st.caption(f"Activity becomes stale at {policy['stale_activity_days']} days; a stage stalls at {policy['stalled_stage_days']} days. These are illustrative settings, not fitted models.")

elif st.session_state.view == "Deal explorer":
    st.subheader("Every deal has a story")
    st.caption("Filter the book, then inspect the evidence behind a follow-up.")
    a, b = st.columns(2)
    stages = a.multiselect("Stages", [s["name"] for s in policy["stages"]], key="stage_filter")
    search = b.text_input("Search company", key="search", placeholder="Try Juniper Cloud")
    filtered = rows
    if stages:
        filtered = filtered[filtered.stage.isin(stages)]
    if search:
        filtered = filtered[filtered.company.str.contains(search, case=False, regex=False)]
    st.dataframe(filtered[["deal_id", "company", "owner_label", "stage", "amount", "stage_days"]].rename(
        columns={"owner_label": "owner", "amount": "amount_usd"}), hide_index=True, width="stretch")
    if filtered.empty:
        st.info("No deals match these filters. Clear the search or select another stage or owner.")
    else:
        options = filtered.deal_id.tolist()
        if st.session_state.deal not in options:
            st.session_state.deal = options[0]
        company_map = dict(zip(filtered.deal_id, filtered.company))
        selected = st.selectbox("Inspect a deal", options,
                                format_func=lambda x: f"{company_map[x]} · {x}", key="deal")
        deal = filtered[filtered.deal_id == selected].iloc[0]
        st.markdown(f"### {escape(deal.company)}")
        st.markdown(f'<span class="pill">{escape(deal.stage)} · {escape(deal.owner_label)}</span>', unsafe_allow_html=True)
        cols = st.columns(3)
        cols[0].metric("Deal value", money(deal.amount))
        cols[1].metric("Days in stage", str(deal.stage_days))
        cols[2].metric("Weighted value", money(deal.weighted_amount))
        due = "No due date" if pd.isna(deal.next_step_due) else str(deal.next_step_due.date())
        step = deal.next_step if isinstance(deal.next_step, str) and deal.next_step.strip() else "Not recorded"
        st.write(f"**Next step:** {step} · **Due:** {due}")
        for issue in [i for i in issues if i["deal_id"] == selected]:
            st.warning(f"{issue['reason']}. {issue['suggested_action']}")
        st.markdown("#### Activity timeline")
        timeline = db.execute("""SELECT occurred_on, kind, note FROM activities
            WHERE deal_id = ? AND occurred_on <= ? ORDER BY occurred_on DESC""",
            [selected, as_of]).df()
        if timeline.empty:
            st.info("No recorded activity for this deal.")
        else:
            st.dataframe(timeline, hide_index=True, width="stretch")

elif st.session_state.view == "Action queue":
    st.subheader("A clear next move")
    st.caption("Suggested actions only. This demo does not send messages or change a CRM.")
    priority = st.selectbox("Priority", ["All priorities", "High", "Medium"], key="priority_filter")
    shown = [i for i in issues if priority == "All priorities" or i["priority"] == priority]
    st.write(f"**{len(shown)} issues** across **{len({i['deal_id'] for i in shown})} deals**")
    if not shown:
        st.success("No matching issues in this view.")
    else:
        table = pd.DataFrame(shown)[["priority", "company", "owner", "stage", "amount", "reason", "suggested_action"]]
        st.dataframe(table.rename(columns={"amount": "amount_usd"}), hide_index=True, width="stretch")
        st.download_button(f"Download queue · {len(shown)} issues", table.to_csv(index=False),
                           "revops-demo-actions.csv", "text/csv",
                           key=f"download-{owner}-{priority}", on_click="ignore")

elif st.session_state.view == "Strategy advisor":
    st.subheader("Evidence into strategy")
    st.caption("Explainable local proposals. Experiments are plans for review; execution and persistent tracking are outside this release.")
    if st.session_state.dataset == "Fictional demo":
        st.info("Seeded fictional patterns demonstrate functionality and are not market evidence. This is synthetic generation, not anonymization.")
    report = advise(db, as_of, owner)
    report["dataset"] = st.session_state.dataset
    report["data_notice"] = ("Fictional patterns demonstrate functionality and are not market evidence."
                             if st.session_state.dataset == "Fictional demo" else
                             "Imported snapshot; no anonymization performed.")
    st.write(f"Historical closure window: ({report['window_start_exclusive']}, {report['window_end_inclusive']}] · {report['historical_closed']} closed deals · Owner: {owner or 'Everyone'}")
    st.caption("Win rate = won ÷ closed. Each segment/source is compared with its remaining population, including missing labels. Targeting requires ≥20 closed deals in both groups, ≥10 percentage points difference and non-overlapping 95% Wilson intervals.")
    st.markdown("### Calculated evidence")
    for finding in report["findings"]:
        label = finding.get("value", "Data coverage")
        with st.expander(f"{finding['evidence_id']} · {label} · {finding['assessment']}"):
            if finding["kind"] in {"segment", "source"}:
                for label, key in (("Cohort", "cohort"), ("Remaining population", "remaining_population")):
                    c = finding[key]
                    rate = f"{c['win_rate']:.1%}" if c["win_rate"] is not None else "Unavailable"
                    st.write(f"**{label}**: {c['won']} won / {c['closed']} closed · {rate} win rate · 95% Wilson [{c['wilson_95'][0]:.1%}, {c['wilson_95'][1]:.1%}] · Median won cycle: {c['median_won_cycle_days']} days")
                st.write(f"Difference: {finding['difference_pp']} percentage points")
            elif finding["kind"] == "stalled":
                st.write(f"{finding['stalled_deals']} / {finding['open_deals_in_stage']} open deals in stage stalled ≥{finding['threshold_days']} days; {finding['all_stalled_deals']} stalled / {finding['all_open_deals']} open overall. Value exposed: {money(finding['value_exposed_usd'])}.")
            st.write(finding["limitations"])
            ids = finding.get("affected_deals", [])
            if ids:
                st.dataframe(rows[rows.deal_id.isin(ids)][["deal_id", "company", "owner_label", "stage", "amount", "segment", "source"]], hide_index=True, width="stretch")
            comparison = finding.get("comparison_deals", [])
            if comparison:
                st.caption("Remaining population records")
                st.dataframe(rows[rows.deal_id.isin(comparison)][["deal_id", "company", "stage", "segment", "source"]], hide_index=True, width="stretch")
    st.markdown("### Proposed six-week experiments")
    if not report["proposals"]:
        st.info("Insufficient evidence for a targeting experiment and no stalled pipeline to review.")
    for p in report["proposals"]:
        with st.container(border=True):
            st.markdown(f"#### {p['title']}")
            st.write(p["recommended_action"])
            sizes = p["sample_sizes"]
            sample_text = (f"{sizes['cohort_closed']} closed cohort deals · {sizes['remaining_closed']} remaining closed deals"
                           if "cohort_closed" in sizes else
                           f"{sizes['stalled']} stalled deals / {sizes['open_in_stage']} open deals in stage")
            st.caption(f"Evidence: {', '.join(p['evidence_ids'])} · {sample_text}")
            st.write(p["limitations"])
            with st.expander(f"Affected current deals · {p['title']} · {len(p['affected_deals'])}"):
                if p["affected_deals"]:
                    st.dataframe(rows[rows.deal_id.isin(p["affected_deals"])][["deal_id", "company", "owner_label", "stage", "amount"]], hide_index=True, width="stretch")
                else:
                    st.write("No matching current open deals; this targeting experiment would apply to future qualified accounts.")
            st.write(f"**Owner:** {p['experiment']['owner']} · **Duration:** six weeks · **Review:** {p['experiment']['review_on']}")
            st.write(f"**Success metric:** {p['experiment']['success_metric']}")
            st.caption(p["experiment"]["success_rule"])
    left, right = st.columns(2)
    left.download_button("Download strategy brief · Markdown", brief_markdown(report), "strategy-brief.md", "text/markdown", on_click="ignore")
    right.download_button("Download strategy evidence · JSON", json.dumps(report, indent=2), "strategy-evidence.json", "application/json", on_click="ignore")
    st.markdown("### Optional local AI draft")
    st.caption("Only calculated aggregates and opaque evidence IDs go to the server-configured Ollama endpoint. Company/owner names, labels, activity notes and individual records are excluded. Authoritative numbers remain above.")
    scope = json.dumps(report, sort_keys=True)
    if st.session_state.get("ai_scope") != scope:
        st.session_state.pop("ai_draft", None)
    if st.button("Draft strategy with local AI"):
        try:
            with st.spinner("Drafting with local Ollama…"):
                st.session_state.ai_draft = draft_strategy(report)
                st.session_state.ai_scope = scope
        except ValueError as error:
            st.warning(str(error))
    if st.session_state.get("ai_draft"):
        draft = st.session_state.ai_draft
        st.warning(draft["label"] + ". Model prose may be inaccurate; use calculated evidence above.")
        for p in draft["proposals"]:
            st.text(f"{p['title']} ({p['evidence_id']})")
            st.text(p["action"])
            st.text("Success metric: " + p["success_metric"])
            st.text("Limitations: " + p["limitations"])
        st.download_button("Download AI draft · JSON", json.dumps(draft, indent=2), "strategy-ai-draft.json", "application/json", on_click="ignore")

else:
    st.subheader("Import a sales snapshot")
    st.write("Preview and validate before replacing this session's dataset. Imports remain in memory without application-level persistence. Reset restores the fictional demo.")
    st.caption("Use the supplied stage names and USD amounts. No anonymization is performed. Import only the data you intend to review in this workspace.")
    a, b = st.columns(2)
    a.download_button("Deals CSV template", csv_template(), "deals-template.csv", "text/csv", on_click="ignore")
    b.download_button("Activities CSV template", csv_template("activities"), "activities-template.csv", "text/csv", on_click="ignore")
    with st.form("import_form"):
        upload = st.file_uploader("Deals CSV", type="csv")
        activity_upload = st.file_uploader("Activities CSV (optional)", type="csv")
        reporting_date = st.date_input("Reporting date", value=as_of, min_value=date(1900, 1, 1), max_value=date(2200, 12, 31))
        submitted = st.form_submit_button("Validate and preview")
    if submitted:
        old_preview = st.session_state.pop("import_preview", None)
        if old_preview:
            old_preview["db"].close()
        try:
            if upload is None:
                raise ValueError("Choose a deals CSV to preview")
            candidate = import_csv(upload.getvalue(), activity_upload.getvalue() if activity_upload else None, as_of=reporting_date)
            st.session_state.import_preview = {"db": candidate, "as_of": reporting_date}
        except (ValueError, UnicodeError) as error:
            st.error(f"Import rejected: {error}. Your current workspace is unchanged.")
    if "import_preview" in st.session_state:
        preview = st.session_state.import_preview
        candidate = preview["db"]
        st.success(f"Validated {candidate.execute('SELECT COUNT(*) FROM deals').fetchone()[0]} deals and {candidate.execute('SELECT COUNT(*) FROM activities').fetchone()[0]} activities. Reporting date: {preview['as_of']}.")
        st.dataframe(candidate.execute("SELECT * FROM deals LIMIT 50").df(), hide_index=True, width="stretch")
        st.button("Use this validated dataset", on_click=apply_import)

st.divider()
st.caption("RevOps OS starter · Session-local workspace · No external CRM connection · Built by Jay Singh")
