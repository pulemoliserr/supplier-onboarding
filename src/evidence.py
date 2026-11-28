"""Evidence check (code, no model): every value the intake agent reports must be backed
by its quote, and the quote must really be in the application.

Two checks per non-null field:
  1. the quote appears in the source text (spaces and line breaks are normalised), and
  2. the value can be read from the quote (e.g. the VAT ID's digits are in the quote).
A miss gives EVIDENCE_NOT_FOUND, which flags the case: the model misread or invented
something, and Maria must look before anyone relies on it.
"""
import re

from validate import normalise_id

FIELDS = ("company_name", "vat_id", "iban", "contact_email")


def _squash(text):
    return re.sub(r"\s+", " ", text or "").strip()


def _value_in_quote(field, value, quote):
    if field in ("vat_id", "iban"):
        return normalise_id(value) in normalise_id(quote)
    return _squash(value).casefold() in _squash(quote).casefold()


def check_evidence(extraction, source_text):
    """Return a list of findings (empty list = every value is backed by the text)."""
    findings = []
    source = _squash(source_text)
    evidence = extraction.get("evidence") or {}
    for field in FIELDS:
        value = extraction.get(field)
        if value in (None, ""):
            continue
        quote = evidence.get(field)
        if not quote:
            problem = "no quote given"
        elif _squash(quote) not in source:
            problem = "the quote is not in the application"
        elif not _value_in_quote(field, value, quote):
            problem = "the value is not in its quote"
        else:
            continue
        findings.append({
            "code": "EVIDENCE_NOT_FOUND",
            "source": "evidence_check",
            "field": field,
            "detail": f"{field}: {problem}",
        })
    return findings


def locate(quote, application_text):
    """Which part of the application a quote comes from: 'form', a document name, or None."""
    if not quote:
        return None
    part = None
    target = _squash(quote)
    for block in re.split(r"(?m)^(?=FORM\s*$|DOCUMENT \w+)", application_text):
        header = block.strip().splitlines()[0] if block.strip() else ""
        name = "form" if header.strip() == "FORM" else header.replace("DOCUMENT", "").strip() or None
        if target and target in _squash(block):
            part = name
            break
    return part
