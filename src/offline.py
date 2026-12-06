"""OfflineModel: a stand-in for the language model, with no AI and no network.

Two modes:
    "rules"   a regex baseline. It reads the application with fixed patterns, the way a
              simple non-AI tool would. Use it as the comparison point for the AI results
              ("does the model beat plain rules?") and for demos without an API key.
    "oracle"  returns the correct extraction from labels.csv, with real quotes from the
              text. Only for testing the plumbing: if the pipeline is right, every oracle
              case ends with the expected decision.

It answers in the same format as the real model (JSON text for intake, a short note for
the summary), so the rest of the pipeline cannot tell the difference. Token counts are
estimated (characters / 4) and marked as estimates.
"""
import csv
import json
import re
import time
from pathlib import Path

from llm import ModelReply, estimate_tokens
from validate import REQUIRED_DOCUMENTS, normalise_id

ROOT = Path(__file__).resolve().parent.parent
FIELDS = ("company_name", "vat_id", "iban", "contact_email")

VAT_RE = re.compile(r"(?i)(?<![A-Za-z0-9])DE(?:[ ]?\d){8,10}(?![ ]?\d)")
IBAN_RE = re.compile(r"(?i)(?<![A-Za-z0-9])DE\d{2}(?:[ ]?\d){18}(?![ ]?\d)")
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
NAME_RES = [
    re.compile(r"^(?:Company|Firmenname|Firma|Kontoinhaber|Steuerpflichtiger)\s*:\s*(.+?)\s*$", re.M),
    re.compile(r"Wir sind (?:die|der|das)\s+(.+?),"),
]
DOC_KEYWORDS = {
    "trade_register": "handelsregister",
    "bank_confirmation": "bankbestätigung",
    "tax_certificate": "bescheinigung in steuersachen",
}
STALE_DOCUMENT_MARKERS = ("widerrufen", "revoked", "abgelaufen", "expired",
                          "keine aktuelle", "no current", "obsolete")


def is_stale_document(text):
    folded = text.casefold()
    return any(marker in folded for marker in STALE_DOCUMENT_MARKERS)


def split_parts(text):
    """{'form': text, 'trade_register': text, ...} from the FORM / DOCUMENT layout."""
    parts, name, lines = {}, None, []
    for line in text.splitlines():
        if line.strip() == "FORM":
            name, lines = "form", []
            parts[name] = ""
            continue
        m = re.match(r"^DOCUMENT\s+(\w+)\s*$", line.strip())
        if m:
            name, lines = m.group(1), []
            parts[name] = ""
            continue
        if name:
            lines.append(line)
            parts[name] = "\n".join(lines).strip()
    return parts


def line_with(text, value, field):
    """The first line of `text` that contains `value` (ignoring spaces for IDs)."""
    for line in text.splitlines():
        if field in ("vat_id", "iban"):
            if value and normalise_id(value) in normalise_id(line):
                return line.strip()
        elif value and value in line:
            return line.strip()
    return None


# ---------- the rules baseline ----------

def _unique(values):
    """One value if all candidates agree, None if there are none or they disagree."""
    distinct = {v for v in values if v}
    return distinct.pop() if len(distinct) == 1 else None


def rules_extract(case_id, text):
    parts = split_parts(text)
    form = parts.get("form", text)
    trusted_text = form
    for document, part in parts.items():
        if document == "form" or not part:
            continue
        if document == "bank_confirmation" and is_stale_document(part):
            continue
        trusted_text += "\n" + part

    def matches(regex):
        return [(normalise_id(m.group(0)), m.group(0)) for m in regex.finditer(trusted_text)]

    out = {"schema_version": "1.0", "case_id": case_id}
    vats = matches(VAT_RE)
    ibans = matches(IBAN_RE)
    out["vat_id"] = _unique(v for v, _ in vats)
    out["iban"] = _unique(v for v, _ in ibans)
    emails = EMAIL_RE.findall(text)
    out["contact_email"] = _unique(emails)

    name = None
    for regex in NAME_RES:  # the form wins; the documents are the fallback
        m = regex.search(form)
        if m:
            name = m.group(1).strip()
            break
    if not name:
        for regex in NAME_RES:
            m = regex.search(text)
            if m:
                name = m.group(1).strip()
                break
    out["company_name"] = name

    out["documents_present"] = [
        d for d in REQUIRED_DOCUMENTS
        if DOC_KEYWORDS[d] in parts.get(d, "").casefold()
        and not (d == "bank_confirmation" and is_stale_document(parts.get(d, "")))
    ]
    out["evidence"] = {f: (line_with(trusted_text, out[f], f) if out[f] else None) for f in FIELDS}
    missing = sum(out[f] is None for f in FIELDS)
    out["confidence"] = "high" if missing == 0 else "low"
    return out


# ---------- the oracle (answers from labels.csv) ----------

def load_labels(path=None):
    with open(path or ROOT / "labels.csv", newline="", encoding="utf-8") as f:
        return {r["case_id"]: r for r in csv.DictReader(f)}


def oracle_extract(case_id, text, labels):
    if case_id not in labels:
        raise ValueError(f"the oracle only knows the labelled test cases; {case_id} has no label "
                         "(free-text cases need the rules baseline or a real model)")
    row = labels[case_id]

    def val(key):
        v = row[key]
        return None if v in ("", "null") else v

    out = {
        "schema_version": "1.0",
        "case_id": case_id,
        "company_name": val("exp_company_name"),
        "vat_id": val("exp_vat_id"),
        "iban": val("exp_iban"),
        "contact_email": val("exp_contact_email"),
        "documents_present": [d for d in row["exp_documents_present"].split(";") if d],
    }
    out["evidence"] = {f: (line_with(text, out[f], f) if out[f] else None) for f in FIELDS}
    out["confidence"] = "high" if all(out[f] for f in FIELDS) else "low"
    return out


# ---------- the summary note, written from a template ----------

REASON_TEXT = {
    "MISSING_TRADE_REGISTER": "the trade register extract is missing",
    "MISSING_BANK_CONFIRMATION": "the bank confirmation is missing",
    "MISSING_TAX_CERTIFICATE": "the tax certificate is missing",
    "MISSING_FIELD": "a required field is empty ({fields})",
    "VAT_FORMAT_INVALID": "the VAT ID fails the format or check-digit test",
    "IBAN_INVALID": "the IBAN fails the checksum test",
    "SANCTIONS_EXACT": "the name matches a sanctions list entry exactly",
    "SANCTIONS_NEAR": "the name is close to a sanctions list entry",
    "DUPLICATE_SUPPLIER": "the VAT ID already belongs to an existing supplier",
    "BLOCKED_SUPPLIER": "the name matches a blocked supplier",
    "CHECK_NOT_RUN": "at least one check could not run",
    "EVIDENCE_NOT_FOUND": "a value could not be found word for word in the application",
    "TEXT_CONVERSION_FAILED": "the application could not be read",
}


def template_note(summary_input):
    s = summary_input
    name = s.get("company_name") or "This applicant"
    decision = s["decision"]
    if decision == "ok":
        return (f"{name}: all required documents are present, the VAT ID and IBAN pass their "
                f"checks, and there is no match with existing, blocked or sanctioned companies. "
                f"Please review and approve if nothing else stands out.")
    fields = ", ".join(s["checks"]["fields_missing"]) or "unknown"
    reasons = [REASON_TEXT[c].format(fields=fields) for c in s["reason_codes"]]
    joined = "; ".join(reasons)
    if decision == "missing_items":
        return (f"{name}: the application is incomplete: {joined}. "
                f"Please ask the supplier for the missing items before onboarding.")
    return (f"{name} needs your attention: {joined}. "
            f"Please check the details below before deciding; do not onboard until this is resolved.")


class OfflineModel:
    def __init__(self, mode="rules", labels=None):
        if mode not in ("rules", "oracle"):
            raise ValueError("mode must be 'rules' or 'oracle'")
        self.mode = mode
        self.model = f"offline-{mode}"
        self.labels = labels if labels is not None else (load_labels() if mode == "oracle" else {})

    def complete(self, system, user, task=None):
        start = time.perf_counter()
        if task == "intake":
            case_id = re.search(r"Case id: (S-\d{3})", user).group(1)
            m = re.search(r"<application[^>]*>\n(.*)\n</application>", user, re.S)
            text = m.group(1) if m else user
            if self.mode == "oracle":
                result = oracle_extract(case_id, text, self.labels)
            else:
                result = rules_extract(case_id, text)
            answer = json.dumps(result, ensure_ascii=False)
        elif task == "summary":
            m = re.search(r"<summary_input>\n(.*)\n</summary_input>", user, re.S)
            answer = template_note(json.loads(m.group(1)))
        else:
            raise ValueError(f"unknown task {task!r}")
        return ModelReply(
            text=answer,
            input_tokens=estimate_tokens(system + user),
            output_tokens=estimate_tokens(answer),
            model=self.model,
            seconds=round(time.perf_counter() - start, 4),
            tokens_estimated=True,
        )
