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
