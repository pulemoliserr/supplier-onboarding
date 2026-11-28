"""Record Maria's decision on a case in the audit log (the human step).

    python src/clerk.py S-005 request_documents "asked for the tax certificate"
    python src/clerk.py S-001 approve
    python src/clerk.py S-001 approve --log logs/run_20261130T1800.jsonl

Without --log, the newest logs/run_*.jsonl is used.
"""
import argparse
import getpass
from pathlib import Path

from audit import AuditLog

ROOT = Path(__file__).resolve().parent.parent
CHOICES = ("approve", "request_documents", "reject")


def newest_log():
    logs = sorted((ROOT / "logs").glob("run_*.jsonl"))
    if not logs:
        raise SystemExit("no run log found in logs/; run src/run_pilot.py first")
    return logs[-1]


def record(log, case_id, choice, reason="", clerk=None):
    if choice not in CHOICES:
        raise ValueError(f"choice must be one of {CHOICES}")
    processed = [r for r in log.read() if r.get("event") == "case_processed" and r["case_id"] == case_id]
    if not processed:
        raise ValueError(f"{case_id} is not in {log.path}")
    system_decision = processed[-1]["decision"]
    if choice == "approve" and system_decision == "flagged" and not reason:
        raise ValueError("approving a flagged case needs a reason")
    return log.write({"event": "clerk_decision", "case_id": case_id, "clerk": clerk or getpass.getuser(),
                      "choice": choice, "reason": reason, "system_decision": system_decision})


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("case_id")
    p.add_argument("choice", choices=CHOICES)
    p.add_argument("reason", nargs="?", default="")
    p.add_argument("--log")
    a = p.parse_args()
    rec = record(AuditLog(a.log or newest_log()), a.case_id, a.choice, a.reason)
    print(f"recorded: {rec['case_id']} {rec['choice']} (system said {rec['system_decision']})")
