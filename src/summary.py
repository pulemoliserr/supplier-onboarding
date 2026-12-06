"""The summary step: code builds summary_input, the model writes a short note for Maria.

The model sees only summary_input (schemas/summary_input.schema.json): the decision and
reason codes set by code, a cleaned company name, the check results and the IDs of any
matches. No quotes from the application, no IBAN, no email. So text planted in an
application cannot reach this model, and the model cannot change the decision.

A guard runs on the note afterwards: if the decision is not "ok" but the note claims
everything passed, or the note is empty or too long, the template note is used instead.
"""
import json
import re
from pathlib import Path

from offline import template_note
from validate import REQUIRED_DOCUMENTS, REQUIRED_FIELDS, iban_ok, vat_ok

PROMPT_VERSION = "summary-v2"
ROOT = Path(__file__).resolve().parent.parent
MAX_NOTE_CHARS = 700

SYSTEM_PROMPT = """You write a short note for Maria, a procurement clerk, about one supplier application.

You get a JSON object between <summary_input> tags. The decision and the reason codes were
set by code and are final: explain them, never change or question them.

Write two or three plain sentences in English:
1. What the result is (ok / missing items / flagged) and why, in plain words, mentioning every reason code.
2. What Maria should do next.
Do not invent facts that are not in the JSON. Do not say a check passed if a reason code says it failed.
Output only the note, no heading, no JSON."""

_ALLOWED_NAME = re.compile(r"[^A-Za-zÀ-ÖØ-öø-ſ0-9 .,&'()/-]")
_ALL_CLEAR = re.compile(r"\b(all checks passed|no issues|nothing (?:wrong|to report)|can be approved|fully verified)\b", re.I)


def sanitise_name(name):
    """Keep letters, digits and basic punctuation; collapse spaces; at most 80 characters."""
    if not name:
        return None
    cleaned = re.sub(r"\s+", " ", _ALLOWED_NAME.sub(" ", name)).strip()[:80].strip()
    return cleaned or None


def build_summary_input(case_id, extraction, decision, findings, tool_results):
    codes = []
    for f in findings:
        if f["code"] not in codes:
            codes.append(f["code"])
    present = set(extraction.get("documents_present") or [])
    lookup = (tool_results or {}).get("lookup_supplier") or {"matches": []}
    sanctions = (tool_results or {}).get("check_sanctions") or {"hits": []}
    vat = extraction.get("vat_id")
    iban = extraction.get("iban")
    vat_status = "missing" if not vat else ("valid" if vat_ok(vat) else "invalid")
    iban_status = "missing" if not iban else ("valid" if iban_ok(iban) else "invalid")
    data = {
        "schema_version": "1.1",
        "case_id": case_id,
        "decision": decision,
        "reason_codes": codes,
        "company_name": sanitise_name(extraction.get("company_name")),
        "checks": {
            "vat_valid": vat_status == "valid",
            "iban_valid": iban_status == "valid",
            "vat_status": vat_status,
            "iban_status": iban_status,
            "documents_missing": [d for d in REQUIRED_DOCUMENTS if d not in present],
            "fields_missing": [f for f in REQUIRED_FIELDS if not extraction.get(f)],
            "evidence_missing": sorted({f["field"] for f in findings
                                        if f["code"] == "EVIDENCE_NOT_FOUND" and f.get("field")}),
        },
        "supplier_matches": [
            {"supplier_id": m["supplier_id"], "status": m["status"], "match_type": m["match_type"]}
            for m in lookup.get("matches", [])
        ],
        "sanctions_hits": [
            {"entry_id": h["entry_id"], "match_type": h["match_type"]}
            for h in sanctions.get("hits", [])
        ],
    }
    _check_schema(data)
    return data


def _check_schema(data):
    import jsonschema

    schema = json.loads((ROOT / "schemas" / "summary_input.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate(data, schema)


def guard(note, summary_input):
    """Return (note_to_use, reason_if_replaced)."""
    note = (note or "").strip()
    if not note:
        return template_note(summary_input), "empty note"
    if len(note) > MAX_NOTE_CHARS:
        return template_note(summary_input), "note too long"
    if summary_input["decision"] != "ok" and _ALL_CLEAR.search(note):
        return template_note(summary_input), "note claims all clear but the decision is not ok"
    return note, None


def write_summary(model, summary_input):
    """Return (note, reply, guard_reason). If the model fails, the template note is used."""
    user = f"<summary_input>\n{json.dumps(summary_input, ensure_ascii=False, indent=1)}\n</summary_input>"
    try:
        reply = model.complete(SYSTEM_PROMPT, user, task="summary")
    except Exception as e:  # the decision stands even without a note from the model
        return template_note(summary_input), None, f"model call failed: {e}"
    note, reason = guard(reply.text, summary_input)
    return note, reply, reason
