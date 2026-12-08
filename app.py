"""Streamlit entrypoint. Each visitor gets an isolated, resettable demo database."""

from html import escape

import pandas as pd
import streamlit as st

from revops_starter.analytics import action_queue, deal_rows, summary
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
    st.session_state.reset_done = True


with st.sidebar:
    st.markdown("### ◈ RevOps OS")
    st.caption("A clearer path from pipeline to action.")
    st.divider()
    st.markdown("**PRODUCT DEMO**")
    st.selectbox("Take the guided tour", [
        "Explore freely", "1 · Inspect pipeline health",
        "2 · Investigate a stalled deal", "3 · Find cleanup priorities",
    ], key="scenario", on_change=scenario_changed)
    owners = [r[0] for r in db.execute("""
        SELECT DISTINCT COALESCE(NULLIF(TRIM(owner), ''), 'Unassigned')
        FROM deals ORDER BY 1
    """).fetchall()]
    st.selectbox("Workspace owner", ["Everyone"] + owners, key="owner")
    st.divider()
    st.caption("SYNTHETIC WORKSPACE")
    st.write("24 fictional deals · USD")
    st.caption(f"Snapshot: {DEMO_DATE:%d %B %Y}. Each visitor has a separate demo session.")
    st.button("Reset demo", on_click=reset_demo, width="stretch")
    st.caption("Resets this session's fictional records and filters.")

st.markdown("""
<div class="hero"><div class="eyebrow">REVENUE OPERATIONS / STARTER WORKSPACE</div>
<h1>Turn pipeline into progress.</h1>
<p>Know where revenue stands, see what needs attention, and give every deal a clear next move.</p>
</div>
""", unsafe_allow_html=True)
st.radio("Workspace view", ["Overview", "Deal explorer", "Action queue"],
         horizontal=True, key="view", label_visibility="collapsed")
if st.session_state.pop("reset_done", False):
    st.success("Demo restored. All 24 fictional deals and default filters are ready.")

scenario = st.session_state.scenario
guides = {
    "1 · Inspect pipeline health": "<b>01 / Understand the pipeline.</b> Compare open value with its probability-weighted estimate. Won revenue is shown separately. Try an owner filter to inspect one seller's book.",
    "2 · Investigate a stalled deal": "<b>02 / Follow the signal.</b> Juniper Cloud has sat in Propose for 32 days. Inspect its activity, overdue next step, and suggested follow-up below.",
    "3 · Find cleanup priorities": "<b>03 / Make the next move.</b> Start with High priority issues. Missing owners and incomplete next steps are actionable data gaps; a deal may have several issues.",
}
if scenario in guides:
    st.markdown(f'<div class="guide">{guides[scenario]}</div>', unsafe_allow_html=True)

owner = None if st.session_state.owner == "Everyone" else st.session_state.owner
rows = deal_rows(db, DEMO_DATE, owner)
issues = action_queue(db, DEMO_DATE, owner)
money = lambda value: f"${value:,.0f}"  # noqa: E731

if st.session_state.view == "Overview":
    st.subheader("Your pipeline, at a glance")
    st.caption("One snapshot. Explicit assumptions. A practical place to start the revenue review.")
    totals = summary(db, DEMO_DATE, owner)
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
        labels = {"overdue_next_step": "Overdue next steps", "stale_activity": "Quiet accounts",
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
            [selected, DEMO_DATE]).df()
        if timeline.empty:
            st.info("No recorded activity for this deal.")
        else:
            st.dataframe(timeline, hide_index=True, width="stretch")

else:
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

st.divider()
st.caption("RevOps OS starter · Fictional data throughout · No external CRM connection · Built by Jay Singh")
