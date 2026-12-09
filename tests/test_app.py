from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "app.py"


def app():
    instance = AppTest.from_file(str(APP), default_timeout=20).run()
    assert not instance.exception
    return instance


def test_overview_and_owner_filter():
    at = app()
    assert len(at.metric) == 4
    before = at.metric[0].value
    at.selectbox(key="owner").select("Alex Morgan").run()
    assert not at.exception
    assert at.metric[0].value != before


def test_guided_stalled_deal_and_empty_search():
    at = app()
    at.selectbox(key="scenario").select("2 · Investigate a stalled deal").run()
    assert not at.exception
    assert at.radio(key="view").value == "Deal explorer"
    assert at.selectbox(key="deal").value == "D-1007"
    assert any("32 days" in warning.value for warning in at.warning)
    at.text_input(key="search").input("no matching company").run()
    assert not at.exception
    assert any("No deals match" in item.value for item in at.info)


def test_action_priority_and_reset():
    at = app()
    at.selectbox(key="scenario").select("3 · Find cleanup priorities").run()
    at.selectbox(key="priority_filter").select("High").run()
    assert not at.exception
    assert set(at.dataframe[0].value.priority) == {"High"}
    at.session_state["db"].execute("UPDATE deals SET amount = 1")
    at.button[0].click().run()
    assert not at.exception
    assert at.radio(key="view").value == "Overview"
    assert at.selectbox(key="owner").value == "Everyone"
    assert float(at.session_state["db"].execute("SELECT MIN(amount) FROM deals").fetchone()[0]) == 8000


def test_sessions_are_isolated_and_stage_filter_works():
    first, second = app(), app()
    first.session_state["db"].execute("UPDATE deals SET amount = 1")
    assert second.session_state["db"].execute("SELECT MAX(amount) FROM deals").fetchone()[0] > 1
    second.radio(key="view").set_value("Deal explorer").run()
    second.multiselect(key="stage_filter").set_value(["Won"]).run()
    assert not second.exception
    assert set(second.dataframe[0].value.stage) == {"Won"}


def test_strategy_evidence_owner_downloads_and_ai_failure(monkeypatch):
    monkeypatch.delenv("OLLAMA_URL", raising=False)
    monkeypatch.delenv("OLLAMA_MODEL", raising=False)
    at = app()
    at.selectbox(key="scenario").select("4 · Explore evidence and strategy").run()
    assert not at.exception
    assert at.radio(key="view").value == "Strategy advisor"
    assert any("Targeting: Growth" in item.value for item in at.markdown)
    assert len(at.get("download_button")) == 2
    next(b for b in at.button if b.label == "Draft strategy with local AI").click().run()
    assert any("Set server" in item.value for item in at.warning)
    assert any("Targeting: Growth" in item.value for item in at.markdown)
    at.selectbox(key="owner").select("Alex Morgan").run()
    assert not at.exception
    assert not any("Targeting: Growth" in item.value for item in at.markdown)
    allowed = {r[0] for r in at.session_state["db"].execute(
        "SELECT deal_id FROM deals WHERE owner = ?", ["Alex Morgan"]).fetchall()}
    assert all(set(item.value.deal_id) <= allowed for item in at.dataframe)


def test_validated_dataset_switch_reset_and_preview_isolation():
    from revops_starter.imports import import_csv

    at = app()
    csv = ("deal_id,company,stage,amount,created_on,stage_entered_on,closed_on\n"
           "import-one,Example,Discover,42,2030-01-01,2030-05-01,\n")
    candidate = import_csv(csv, as_of=at.session_state["as_of"])
    at.session_state["import_preview"] = {"db": candidate, "as_of": at.session_state["as_of"]}
    # Preview doesn't affect metrics or existing records.
    assert at.session_state["db"].execute("SELECT COUNT(*) FROM deals").fetchone()[0] == 240
    at.radio(key="view").set_value("Import data").run()
    assert not at.exception
    next(b for b in at.button if b.label == "Use this validated dataset").click().run()
    assert not at.exception
    assert at.session_state["dataset"] == "Imported CSV snapshot"
    assert at.session_state["db"].execute("SELECT deal_id FROM deals").fetchone()[0] == "import-one"
    at.radio(key="view").set_value("Overview").run()
    assert at.metric[0].value == "$42"
    at.button[0].click().run()
    assert not at.exception
    assert at.session_state["dataset"] == "Fictional demo"
    assert at.session_state["db"].execute("SELECT COUNT(*) FROM deals").fetchone()[0] == 240
