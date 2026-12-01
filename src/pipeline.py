"""One application, start to finish.

    text  ->  Intake agent (model)  ->  evidence check (code)  ->  A2A hand-over
          ->  Review agent: rules + both MCP tools + decision (code)  ->  note (model)
          ->  decision document, audit record, report for Maria

The decision is always set by code. Every failure path ends in "flagged", never in "ok".
"""
import json
import time
from pathlib import Path

import a2a_handoff
import intake
import summary
from audit import now, redact_extraction
from decide import decide
from evidence import check_evidence
from review_core import run_review

ROOT = Path(__file__).resolve().parent.parent

# Case IDs S-900 to S-999 are reserved for free-text applications that someone pastes in
# (the app's "Try an application" box). They follow the S-### pattern the schemas require,
# but they have no labels, so they are never part of the pilot or the evaluation.
# labels.csv only ever uses S-001 to S-899 (tests/test_review_fixes.py checks this).
FREE_TEXT_CASE_ID = "S-900"


def is_free_text(case_id):
    return bool(case_id) and case_id.startswith("S-9")


def read_application(path):
    """Text conversion. The test cases are already text; a PDF or scan would be converted here.
    Returns (text, finding or None)."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        return "", {"code": "TEXT_CONVERSION_FAILED", "source": "text_conversion", "detail": str(e)}
    if not text.strip():
        return "", {"code": "TEXT_CONVERSION_FAILED", "source": "text_conversion", "detail": "file is empty"}
    return text, None


def _reply_info(reply):
    if reply is None:
        return None
    return {"model": reply.model, "input_tokens": reply.input_tokens, "output_tokens": reply.output_tokens,
            "seconds": reply.seconds, "tokens_estimated": reply.tokens_estimated}


def _empty_extraction(case_id):
    return {"schema_version": "1.0", "case_id": case_id, "company_name": None, "vat_id": None,
            "iban": None, "contact_email": None, "documents_present": [],
            "evidence": {f: None for f in intake.FIELDS}, "confidence": "low"}


def decision_document(case_id, decision, findings, tools_called, confidence, note):
    codes = []
    for f in findings:
        if f["code"] not in codes:
            codes.append(f["code"])
    doc = {"schema_version": "1.0", "case_id": case_id, "decision": decision, "reason_codes": codes,
           "tools_called": tools_called, "confidence": confidence, "summary": note}
    import jsonschema
    schema = json.loads((ROOT / "schemas" / "decision.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate(doc, schema)
    return doc


def process_case(case_id, text, intake_model, summary_model, lookup, sanctions, conversion_finding=None):
    """Return a result dict with everything the report, the log and the evaluation need."""
    started = time.perf_counter()
    findings, intake_reply, extraction, intake_error = [], None, None, None
    tools_called, tool_results = [], {}
    stage_seconds = {}  # time per stage, for the flow view and the evaluation
    mark = time.perf_counter()

    def lap(stage):
        nonlocal mark
        t = time.perf_counter()
        stage_seconds[stage] = round(t - mark, 4)
        mark = t

    if conversion_finding:
        findings.append(conversion_finding)
    else:
        try:
            extraction, intake_reply = intake.run_intake(intake_model, case_id, text)
        except Exception as e:  # unusable answer, API error, timeout: all visible, all flagged
            intake_error = str(e)
            intake_reply = getattr(e, "reply", None)
            findings.append({"code": "CHECK_NOT_RUN", "source": "intake",
                             "detail": f"intake failed: {intake_error}"})
    lap("intake")

    if extraction is not None:
        findings += check_evidence(extraction, text)
        lap("evidence")

        # A2A-shaped hand-over: Intake sends a Message, Review answers on the Task
        message = a2a_handoff.make_message(extraction)
        task = a2a_handoff.make_task(message, state="working")
        received = a2a_handoff.read_message(message)
        review = run_review(received, lookup, sanctions)
        findings = review["findings"] + findings
        tools_called, tool_results = review["tools_called"], review["tool_results"]
        lap("review")
    else:
        extraction = _empty_extraction(case_id)
        task = a2a_handoff.make_task(a2a_handoff.make_message(extraction))
        a2a_handoff.fail_task(task, "intake did not produce a usable extraction")

    decision = decide(findings)
    summary_input = summary.build_summary_input(case_id, extraction, decision, findings, tool_results)
    lap("decision")
    note, summary_reply, guard_reason = summary.write_summary(summary_model, summary_input)
    lap("summary")
    doc = decision_document(case_id, decision, findings, tools_called, extraction["confidence"], note)
    if task["status"]["state"] != "failed":
        a2a_handoff.complete_task(task, doc)

    return {
        "case_id": case_id,
        "processed_at": now(),
        "extraction": extraction,
        "intake_ok": intake_error is None and conversion_finding is None,
        "intake_error": intake_error,
        "findings": findings,
        "decision_doc": doc,
        "summary_input": summary_input,
        "summary_guard": guard_reason,
        "tool_results": tool_results,
        "a2a_task_state": task["status"]["state"],
        "intake_call": _reply_info(intake_reply),
        "summary_call": _reply_info(summary_reply),
        "prompt_versions": {"intake": intake.PROMPT_VERSION, "summary": summary.PROMPT_VERSION},
        "seconds_total": round(time.perf_counter() - started, 3),
        "stage_seconds": stage_seconds,
        "text_chars": len(text or ""),
    }


def audit_record(result):
    """The log line for one case: everything except IBAN, email and evidence quotes."""
    return {
        "event": "case_processed",
        "case_id": result["case_id"],
        "free_text": is_free_text(result["case_id"]),
        "decision": result["decision_doc"]["decision"],
        "reason_codes": result["decision_doc"]["reason_codes"],
        "findings": result["findings"],
        "tools_called": result["decision_doc"]["tools_called"],
        "extraction": redact_extraction(result["extraction"]),
        "intake_ok": result["intake_ok"],
        "summary": result["decision_doc"]["summary"],
        "summary_guard": result["summary_guard"],
        "a2a_task_state": result["a2a_task_state"],
        "intake_call": result["intake_call"],
        "summary_call": result["summary_call"],
        "prompt_versions": result["prompt_versions"],
        "seconds_total": result["seconds_total"],
    }
