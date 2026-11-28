"""Smoke tests for the Streamlit app with Streamlit's own test harness (no browser, no key)."""
from pathlib import Path

import pytest

st_testing = pytest.importorskip("streamlit.testing.v1")
APP = str(Path(__file__).resolve().parent.parent / "streamlit_app.py")


def app():
    at = st_testing.AppTest.from_file(APP, default_timeout=120)
    at.run()
    assert not at.exception
    return at


def test_starts_without_secrets():
    at = app()
    assert "Run checks" in [b.label for b in at.button]


def test_rules_run_on_pilot_set_direct_tools():
    at = app()
    at.toggle[0].set_value(False).run()          # direct tools: faster
    next(b for b in at.button if b.label == "Run checks").click().run()
    assert not at.exception
    assert len(at.session_state.results) == 7
    assert [m.value for m in at.metric][:1] == ["7"]


def test_claude_needs_key_and_code():
    at = app()
    at.sidebar.radio[0].set_value("Claude").run()
    run_button = next(b for b in at.button if b.label == "Run checks")
    assert run_button.disabled
    assert any("API key" in e.value for e in at.error)


def test_record_decision_on_flagged_case():
    at = app()
    at.toggle[0].set_value(False).run()
    at.sidebar.radio[1].set_value("Choose").run()
    at.sidebar.multiselect[0].set_value(["S-010"]).run()
    next(b for b in at.button if b.label == "Run checks").click().run()
    form_radio = next(r for r in at.radio if r.label == "Decision")
    form_radio.set_value("reject")
    next(t for t in at.text_input if t.label.startswith("Reason")).input("sanctions hit confirmed")
    next(b for b in at.button if b.label == "Record decision").click().run()
    assert not at.exception
    assert at.session_state.clerk["S-010"]["choice"] == "reject"
