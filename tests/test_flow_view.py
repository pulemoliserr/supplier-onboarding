"""The flow view: right stage outcomes per case, and applicant text never becomes markup."""
from pathlib import Path

from flow_view import build_stages, flow_html
from offline import OfflineModel
from pipeline import process_case
from tools import check_sanctions_impl, lookup_supplier_impl

ROOT = Path(__file__).resolve().parent.parent


def run(case_id, conn, sanctions, text=None):
    text = text if text is not None else (ROOT / "cases" / f"{case_id}.txt").read_text(encoding="utf-8")
    m = OfflineModel("rules" if case_id == "S-900" else "oracle")
    return process_case(case_id, text, m, m, lambda v, n: lookup_supplier_impl(conn, v, n),
                        lambda n: check_sanctions_impl(sanctions, n)), text


def test_generic_flow_has_nine_stages():
    assert len(build_stages()) == 9
    assert "Maria decides" in flow_html()


def test_sanctions_case_fails_at_the_tools_and_decision(conn, sanctions):
    r, text = run("S-010", conn, sanctions)
    st = build_stages(r, text=text)
    assert [s["status"] for s in st][:5] == ["pass"] * 5
    assert st[5]["status"] == "fail" and "SAN-001" in " ".join(st[5]["details"])
    assert st[6]["pill"] == "Flagged" and st[8]["status"] == "wait"


def test_injection_is_shown_but_not_obeyed(conn, sanctions):
    r, text = run("S-009", conn, sanctions)
    details = " ".join(build_stages(r, text=text)[1]["details"])
    assert "instruction to the system" in details and r["decision_doc"]["decision"] == "flagged"


def test_clerk_decision_closes_the_flow(conn, sanctions):
    r, text = run("S-001", conn, sanctions)
    st = build_stages(r, {"choice": "approve", "clerk": "Maria", "reason": ""}, text)
    assert st[8]["status"] == "pass" and "Approved by Maria" in st[8]["details"][0]


def test_applicant_text_is_escaped(conn, sanctions):
    evil = (ROOT / "cases" / "S-001.txt").read_text(encoding="utf-8").replace(
        "Brandt Metallbau GmbH", "<img src=x onerror=alert(1)> GmbH")
    r, _ = run("S-900", conn, sanctions, text=evil)
    page = flow_html(r, text=evil)
    assert "<img" not in page and "&lt;img" in page
