"""Audit log: one JSON line per processed case, appended, never rewritten.

What is logged: case id, time, models and prompt versions, tools called, findings,
decision, the note, token counts and timings. What is not logged: the IBAN and the
email (only whether they were found), and the API key (never touches this code).
Maria's own decision is appended later as a separate "clerk_decision" line.

Where the file lives decides how long it lasts. From the command line it is
logs/run_<time>.jsonl and stays until you delete it. In the Streamlit app it is a
temporary file inside the app's container: on Streamlit Community Cloud it is lost
whenever the app restarts or goes to sleep, so download it from the Audit log tab
when you need it. A real deployment would write to durable, access-controlled storage.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def redact_extraction(extraction):
    """The extraction without personal or bank data, for the log."""
    if not extraction:
        return None
    out = {k: extraction.get(k) for k in ("case_id", "company_name", "vat_id", "documents_present", "confidence")}
    out["iban_found"] = bool(extraction.get("iban"))
    out["contact_email_found"] = bool(extraction.get("contact_email"))
    return out


class AuditLog:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def write(self, record):
        record = {"logged_at": now(), **record}
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
        return record

    def read(self):
        if not self.path.exists():
            return []
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines() if line.strip()]
