"""Supplier onboarding: Maria's review app (Streamlit).

Local:      streamlit run streamlit_app.py
Community:  deploy this file from GitHub on share.streamlit.io; put secrets in the app's
            Settings -> Secrets (never in the repo):
                ANTHROPIC_API_KEY = "..."
                APP_ACCESS_CODE   = "..."   # needed before anyone can spend tokens

Offline modes need no key and no access code. Claude mode needs both, so a public link
cannot be used to run up costs on your key.
"""
import hmac
import json
import os
import sqlite3
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from audit import AuditLog  # noqa: E402
from clerk import record  # noqa: E402
from evaluate import evaluate, load_labels, markdown, write_pilot_csv  # noqa: E402
from offline import REASON_TEXT, OfflineModel  # noqa: E402
from pipeline import FREE_TEXT_CASE_ID, audit_record, is_free_text, process_case, read_application  # noqa: E402
from report import DOC_LABELS, FIELD_LABELS, ORDER, PART_LABELS  # noqa: E402
from evidence import locate  # noqa: E402
from flow_view import flow_html  # noqa: E402

PILOT_CASES = ["S-001", "S-002", "S-003", "S-006", "S-007", "S-009", "S-015"]
CLAUDE_MODELS = ["claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5"]
RESULT_LABEL = {"ok": "OK", "missing_items": "Missing items", "flagged": "Flagged"}
RESULT_ICON = {"ok": "🟢", "missing_items": "🟠", "flagged": "🔴"}
CHOICE_LABEL = {"approve": "Approve", "request_documents": "Request documents", "reject": "Reject"}

st.set_page_config(page_title="Supplier onboarding", page_icon="📋", layout="wide")


# ---------------- setup ----------------

def secret(name):
    try:
        return st.secrets.get(name)
    except Exception:  # no secrets file at all
        return os.environ.get(name)


@st.cache_resource
def mock_paths():
    """Build the invented supplier database and sanctions list once per server."""
    from mock_data import build_db, write_sanctions
    folder = Path(tempfile.mkdtemp(prefix="supplier-mock-"))
    build_db(folder / "suppliers.db")
    write_sanctions(folder / "sanctions.csv")
    return folder / "suppliers.db", folder / "sanctions.csv"


def make_tools(use_mcp):
    db, csv_path = mock_paths()
    if use_mcp:
        from mcp_client import McpToolClient
        client = McpToolClient(env={"SUPPLIER_DB": str(db), "SANCTIONS_CSV": str(csv_path)})
        return client.lookup_supplier, client.check_sanctions
    from tools import check_sanctions_impl, load_sanctions, lookup_supplier_impl
    entries = load_sanctions(csv_path)

    def lookup(vat, name):
        conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        try:
            return lookup_supplier_impl(conn, vat, name)
        finally:
            conn.close()

    return lookup, lambda name: check_sanctions_impl(entries, name)


def session_log():
    if "log_path" not in st.session_state:
        folder = Path(tempfile.gettempdir()) / "supplier-onboarding-logs"
        st.session_state.log_path = str(folder / f"session_{datetime.now():%Y%m%dT%H%M%S_%f}.jsonl")
    return AuditLog(st.session_state.log_path)


def code_ok(entered):
    expected = secret("APP_ACCESS_CODE")
    return bool(expected) and bool(entered) and hmac.compare_digest(str(entered), str(expected))


# ---------------- sidebar ----------------

labels = load_labels()
with st.sidebar:
    st.header("Run settings")
    mode = st.radio("Who reads the applications?",
                    ["Rules baseline (no AI)", "Claude", "Oracle (expected answers)"],
                    help="Rules: regex, no AI, free. Claude: the real Intake and summary agents. "
                         "Oracle: the answers from labels.csv, to test the plumbing.")
    claude_model, claude_ready = None, False
    if mode == "Claude":
        claude_model = st.selectbox("Model", CLAUDE_MODELS)
        if not secret("ANTHROPIC_API_KEY"):
            st.error("No API key configured. Add ANTHROPIC_API_KEY in the app's secrets.")
        elif not secret("APP_ACCESS_CODE"):
            st.error("No access code configured. Add APP_ACCESS_CODE in the app's secrets.")
        else:
            claude_ready = code_ok(st.text_input("Access code", type="password"))
            if not claude_ready:
                st.caption("Enter the team's access code to use Claude.")
    use_mcp = st.toggle("Call tools through the MCP server", value=True,
                        help="As in the design. Off: call the same functions directly (faster).")
    which = st.radio("Cases", ["Pilot set (7)", "All labelled cases", "Choose"], horizontal=True)
    if which == "Choose":
        case_ids = st.multiselect("Cases", sorted(labels), default=["S-001", "S-009"])
    else:
        case_ids = PILOT_CASES if which.startswith("Pilot") else sorted(labels)
    can_run = bool(case_ids) and (mode != "Claude" or claude_ready)
    run_clicked = st.button("Run checks", type="primary", disabled=not can_run, use_container_width=True)
    st.caption("All companies, people, IBANs and VAT IDs are invented.")


def build_models():
    if mode == "Claude":
        os.environ["ANTHROPIC_API_KEY"] = secret("ANTHROPIC_API_KEY")
        from llm import AnthropicModel
        m = AnthropicModel(model=claude_model)
    else:
        m = OfflineModel("oracle" if mode.startswith("Oracle") else "rules")
    return m, m


def run_cases(ids, text_overrides=None):
    model, summary_model = build_models()
    lookup, sanctions = make_tools(use_mcp)
    log = session_log()
    log.write({"event": "run_started", "model": model.model, "cases": ids, "tools": "mcp" if use_mcp else "direct"})
    results, texts = [], {}
    bar = st.progress(0.0, text="Starting")
    for i, cid in enumerate(ids, 1):
        bar.progress((i - 1) / len(ids), text=f"Checking {cid} ({i}/{len(ids)})")
        if text_overrides and cid in text_overrides:
            text, conv = text_overrides[cid], None
            if not text.strip():
                conv = {"code": "TEXT_CONVERSION_FAILED", "source": "text_conversion", "detail": "empty text"}
        else:
            text, conv = read_application(ROOT / "cases" / f"{cid}.txt")
        r = process_case(cid, text, model, summary_model, lookup, sanctions, conv)
        results.append(r)
        texts[cid] = text
        log.write(audit_record(r))
    bar.empty()
    return results, texts


if run_clicked:
    with st.spinner("Running the checks"):
        start = time.perf_counter()
        results, texts = run_cases(case_ids)
    st.session_state.results = results
    st.session_state.texts = texts
    st.session_state.run_info = {"model": results[0]["intake_call"]["model"] if results[0]["intake_call"] else mode,
                                 "seconds": round(time.perf_counter() - start, 1)}
    st.session_state.clerk = {}


# ---------------- report pieces ----------------

def check_line(ok, good, bad):
    return f"✅ {good}" if ok else f"❌ {bad}"


def show_case(r, text, key_prefix=""):
    x, doc = r["extraction"], r["decision_doc"]
    checks = r["summary_input"]["checks"]
    st.subheader(f"{x.get('company_name') or 'Unknown applicant'}")
    st.caption(f"Case {r['case_id']} · confidence of the reading: {doc['confidence']} · "
               f"model {(r['intake_call'] or {}).get('model', '–')}")
    note = doc["summary"]
    {"ok": st.success, "missing_items": st.warning, "flagged": st.error}[doc["decision"]](
        f"**{RESULT_LABEL[doc['decision']]}.** {note}")

    tr = r["tool_results"] or {}
    sup = tr.get("lookup_supplier", {}).get("matches", [])
    hits = tr.get("check_sanctions", {}).get("hits", [])
    not_run = {f["source"] for f in r["findings"] if f["code"] == "CHECK_NOT_RUN"}
    ran = set(doc["tools_called"]) - not_run

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Checks**")
        lines = [
            ("Documents", check_line(not checks["documents_missing"], "all three present",
                                     "missing: " + ", ".join(DOC_LABELS[d] for d in checks["documents_missing"]))),
            ("VAT ID", check_line(checks["vat_valid"], "format and check digit correct",
                                  "missing" if checks.get("vat_status") == "missing"
                                  else "fails the format or check-digit test")),
            ("IBAN", check_line(checks["iban_valid"], "checksum correct",
                                "missing" if checks.get("iban_status") == "missing"
                                else "fails the checksum test")),
            ("Existing suppliers", "⚪ not checked" if "lookup_supplier" not in ran else check_line(
                not sup, "no duplicate, not blocked",
                "; ".join(f"{m['supplier_id']} ({m['status']}, {m['match_type'].replace('_', ' ')})" for m in sup))),
            ("Sanctions list", "⚪ not checked" if "check_sanctions" not in ran else check_line(
                not hits, "no match",
                "; ".join(f"{h['match_type']} match with {h['entry_id']} “{h['listed_name']}”" for h in hits))),
            ("Evidence", check_line(not checks["evidence_missing"], "every value found word for word",
                                    "not found for: " + ", ".join(checks["evidence_missing"]))),
        ]
        st.table({"Check": [a for a, _ in lines], "Result": [b for _, b in lines]})
    with c2:
        st.markdown("**Reasons**")
        if not r["findings"]:
            st.write("None.")
        for f in r["findings"]:
            st.markdown(f"- `{f['code']}` {REASON_TEXT[f['code']].format(fields=', '.join(checks['fields_missing']))}")
            st.caption(f"   {f['detail']}")

    st.markdown("**What was read from the application**")
    rows = []
    for field, label in FIELD_LABELS.items():
        quote = (x.get("evidence") or {}).get(field)
        where = PART_LABELS.get(locate(quote, text), "") if quote else ""
        rows.append({"Field": label, "Value": x.get(field) or "not found",
                     "Found in": "quote NOT in the application" if field in checks["evidence_missing"]
                     else (f"{where}: “{quote}”" if quote else "")})
    st.dataframe(rows, hide_index=True, use_container_width=True)
    st.caption("Documents recognised: " + (", ".join(DOC_LABELS[d] for d in x.get("documents_present", [])) or "none"))

    with st.expander("Original application text"):
        st.text(text)

    st.markdown("**Your decision**")
    done = st.session_state.get("clerk", {}).get(r["case_id"])
    if done:
        st.info(f"Recorded: **{CHOICE_LABEL[done['choice']]}**" + (f" – {done['reason']}" if done["reason"] else ""))
    with st.form(f"{key_prefix}decide_{r['case_id']}", clear_on_submit=True):
        choice = st.radio("Decision", list(CHOICE_LABEL), format_func=CHOICE_LABEL.get, horizontal=True,
                          index=1 if doc["decision"] != "ok" else 0)
        reason = st.text_input("Reason (required to approve a flagged case)")
        who = st.text_input("Your name", value="Maria")
        if st.form_submit_button("Record decision"):
            try:
                rec = record(session_log(), r["case_id"], choice, reason, clerk=who or "clerk")
                st.session_state.setdefault("clerk", {})[r["case_id"]] = rec
                st.rerun()
            except ValueError as e:
                st.error(str(e))
    st.caption("The system never approves a supplier by itself; every decision is Maria's and is logged.")


# ---------------- main page ----------------

st.title("📋 Supplier onboarding: check report")
results = st.session_state.get("results")

tab_list, tab_flow, tab_eval, tab_try, tab_log, tab_about = st.tabs(
    ["Review list", "Flow", "Evaluation", "Try an application", "Audit log", "How it works"])

with tab_list:
    if not results:
        st.info("Choose settings in the sidebar and press **Run checks**. "
                "The rules baseline needs no key and is free.")
    else:
        info = st.session_state.run_info
        counts = {k: sum(r["decision_doc"]["decision"] == k for r in results) for k in ORDER}
        m = st.columns(4)
        m[0].metric("Applications", len(results))
        m[1].metric("🔴 Flagged", counts["flagged"])
        m[2].metric("🟠 Missing items", counts["missing_items"])
        m[3].metric("🟢 OK", counts["ok"])
        st.caption(f"Model: {info['model']} · {info['seconds']} s")
        failed = [r for r in results if r.get("intake_error")]
        if failed:
            st.error(f"The model call failed for {len(failed)} of {len(results)} applications, so those are flagged "
                     f"CHECK_NOT_RUN (never passed as OK). First error: {failed[0]['intake_error']}")
        ordered = sorted(results, key=lambda r: (ORDER[r["decision_doc"]["decision"]], r["case_id"]))
        decided = st.session_state.get("clerk", {})
        table = [{
            "Case": r["case_id"],
            "Company": r["extraction"].get("company_name") or "unknown",
            "Result": f"{RESULT_ICON[r['decision_doc']['decision']]} {RESULT_LABEL[r['decision_doc']['decision']]}",
            "Reasons": ", ".join(r["decision_doc"]["reason_codes"]) or "–",
            "Maria": CHOICE_LABEL[decided[r["case_id"]]["choice"]] if r["case_id"] in decided else "open",
        } for r in ordered]
        st.dataframe(table, hide_index=True, use_container_width=True, height=36 * (len(table) + 1) + 4)
        pick = st.selectbox("Open a report", [r["case_id"] for r in ordered],
                            format_func=lambda c: f"{c} · {next(t['Company'] for t in table if t['Case'] == c)}")
        st.divider()
        chosen = next(r for r in results if r["case_id"] == pick)
        show_case(chosen, st.session_state.texts[pick])

with tab_flow:
    flow_cases = list(results or [])
    if st.session_state.get("try_result"):
        flow_cases.append(st.session_state.try_result[0])
    if not flow_cases:
        st.markdown("The architecture, end to end. **Run checks** (sidebar) to watch a real case travel through it.")
        st.html(flow_html(None, step_delay=0.25))
    else:
        ids = [r["case_id"] for r in flow_cases]
        default = ids.index("S-009") if "S-009" in ids else 0
        c1, c2, c3 = st.columns([3, 2, 1])
        fid = c1.selectbox("Case", ids, index=default, key="flow_case",
                           format_func=lambda c: f"{c} · " + ("free text, not evaluated" if is_free_text(c) else
                                                               (next(r for r in flow_cases if r['case_id'] == c)['extraction'].get('company_name') or 'unknown')))
        speed = c2.select_slider("Replay speed", ["slow", "normal", "fast", "instant"], value="normal")
        if c3.button("▶ Replay", use_container_width=True):
            st.session_state.flow_nonce = st.session_state.get("flow_nonce", 0) + 1
        chosen = next(r for r in flow_cases if r["case_id"] == fid)
        delay = {"slow": 0.9, "normal": 0.45, "fast": 0.2, "instant": 0}[speed]
        st.html(flow_html(chosen, st.session_state.get("clerk", {}).get(fid), step_delay=delay,
                          nonce=f"{fid}-{st.session_state.get('flow_nonce', 0)}-{speed}",
                          text=st.session_state.texts.get(fid) if fid in st.session_state.get("texts", {})
                          else (st.session_state.try_result[1] if st.session_state.get("try_result") else None)))

with tab_eval:
    if not results:
        st.info("Run the checks first.")
    else:
        ev = evaluate(results, labels)  # scores labelled cases only; free-text cases are excluded
        n = ev["cases"]
        m = st.columns(4)
        m[0].metric("Decision accuracy", f"{ev['decision_accuracy']:.0%}")
        m[1].metric("False-OK", f"{ev['false_ok']} of {ev['not_ok_cases']}",
                    help="Applications that should not pass but were marked OK. The most dangerous error.")
        m[2].metric("Field accuracy", f"{ev['field_accuracy']:.0%}")
        m[3].metric("Evidence failures", ev["evidence_failures"], help="Values whose quote was not in the text.")
        est = " (estimated)" if ev["tokens_estimated"] else ""
        st.caption(f"Tokens{est}: {ev['tokens_in']:,} in / {ev['tokens_out']:,} out "
                   f"({ev['tokens_in'] // max(n, 1):,} / {ev['tokens_out'] // max(n, 1):,} per case) · "
                   f"{ev['seconds']} s processing")
        st.markdown("**Per case**")
        st.dataframe([{
            "Case": s["case_id"], "Difficulty": s["difficulty"], "Expected": s["expected_decision"],
            "Got": s["decision"], "Correct": "✅" if s["decision_ok"] else "❌",
            "Wrong fields": ", ".join(k for k, v in s["fields_ok"].items() if not v) or "–",
            "Confidence": s["confidence"],
        } for s in ev["scores"]], hide_index=True, use_container_width=True, height=36 * (n + 1) + 4)
        st.markdown("**Calibration** (stated confidence vs. fully correct)")
        st.table([{"Confidence": k, "Cases": v["cases"], "All fields correct": v["all_correct"]}
                  for k, v in ev["calibration"].items()])
        p1, p2 = st.columns(2)
        price_in = p1.number_input("USD per million input tokens", min_value=0.0, value=0.0, step=0.5,
                                   help="From the provider's price page on the day you report.")
        price_out = p2.number_input("USD per million output tokens", min_value=0.0, value=0.0, step=0.5)
        if price_in or price_out:
            cost = ev["tokens_in"] / 1e6 * price_in + ev["tokens_out"] / 1e6 * price_out
            st.write(f"Cost: **${cost:.4f}** total, ${cost / max(n, 1):.5f} per application.")

        tmp = Path(tempfile.mkstemp(suffix=".csv")[1])
        write_pilot_csv(ev["scores"], tmp)
        d1, d2, d3 = st.columns(3)
        d1.download_button("pilot_results.csv", tmp.read_bytes(), "pilot_results.csv", "text/csv")
        d2.download_button("evaluation.md", markdown(ev, price_in or None, price_out or None,
                                                     title=f"Evaluation: {st.session_state.run_info['model']}"),
                           "evaluation.md", "text/markdown")
        d3.download_button("results.json", json.dumps(results, ensure_ascii=False, indent=1),
                           "results.json", "application/json")

with tab_try:
    st.markdown("Paste an application in the same layout as the test cases (a `FORM` part, then "
                "`DOCUMENT trade_register`, `DOCUMENT bank_confirmation`, `DOCUMENT tax_certificate`). "
                "Use invented data only: never paste a real person's or company's details.")
    template = (ROOT / "cases" / "S-003.txt").read_text(encoding="utf-8")
    pasted = st.text_area("Application text", value=template, height=320)
    st.caption(f"This runs as case {FREE_TEXT_CASE_ID}, an ID reserved for free text (S-900 to S-999). It has no "
               "expected answer, is marked free_text in the audit log and is never counted in the evaluation.")
    if mode.startswith("Oracle"):
        st.warning("The oracle only knows the 18 labelled cases. Choose the rules baseline or Claude.")
    elif st.button("Check this application", disabled=mode == "Claude" and not claude_ready):
        res, txt = run_cases([FREE_TEXT_CASE_ID], {FREE_TEXT_CASE_ID: pasted})
        st.session_state.try_result = (res[0], txt[FREE_TEXT_CASE_ID])
    if st.session_state.get("try_result"):
        show_case(*st.session_state.try_result, key_prefix="try_")

with tab_log:
    log = session_log()
    entries = log.read()
    st.markdown("One line per event: runs, processed cases (without IBAN, email or quotes) and Maria's decisions.")
    st.warning("This log is temporary. On Streamlit Community Cloud it is lost when the app restarts or goes to sleep. "
               "Download it below if you need it, for example for the pilot results.")
    if entries:
        st.download_button("Download audit log (JSONL)", "\n".join(json.dumps(e, ensure_ascii=False) for e in entries),
                           "audit_log.jsonl", "application/json")
        for e in reversed(entries[-50:]):
            label = f"{e['logged_at']} · {e['event']}" + (f" · {e['case_id']}" if "case_id" in e else "")
            with st.expander(label):
                st.json(e)
    else:
        st.caption("Nothing logged yet in this session.")

with tab_about:
    st.markdown("""
**The flow for one application**

1. **Intake agent** (Claude, or the offline stand-in) reads the application and returns the extraction JSON,
   with a word-for-word quote for every value. Text inside the application is treated as data, never as instructions.
2. **Evidence check** (code): each quote must be in the application and contain its value, else `EVIDENCE_NOT_FOUND`.
3. **Hand-over** to the Review agent as an A2A-shaped message (in-process).
4. **Review agent**: code checks the VAT check digit, the IBAN checksum, the three documents and empty fields, then
   always calls both read-only MCP tools, `lookup_supplier` and `check_sanctions`.
5. **Decision in code**: flagged beats missing items beats OK. A failed step is `CHECK_NOT_RUN`, so it is flagged, never OK.
6. **Note for Maria**: the model only sees the decision, the reason codes and the check results (no IBAN, email or quotes),
   and a guard replaces any "all clear" note on a case that is not OK.
7. **Maria decides** and her decision is logged.

Code: `src/`. Original checks, tools, MCP server and test cases by Angie Ngoc Duong; pipeline, app and evaluation added on top.
""")
