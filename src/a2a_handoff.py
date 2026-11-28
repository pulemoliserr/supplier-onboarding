"""The hand-over from the Intake agent to the Review agent, shaped like A2A v1.0.

Simplification (design decision D8): both agents run in one process, so there is no HTTP
server. The hand-over still uses the A2A shapes (an Agent Card, a Message with a data
Part, a Task with a status and an Artifact), so moving to real A2A later means sending
these same objects over HTTP instead of passing them as Python dicts.
"""
import uuid
from datetime import datetime, timezone

REVIEW_AGENT_CARD = {
    "name": "supplier-review-agent",
    "description": "Checks an extracted supplier application with rules and two read-only "
                   "tools, sets the decision in code and writes a note for the clerk.",
    "version": "1.1",
    "url": "in-process://review-agent",  # a real deployment: https://.../a2a
    "capabilities": {"streaming": False, "pushNotifications": False},
    "defaultInputModes": ["application/json"],
    "defaultOutputModes": ["application/json"],
    "skills": [{
        "id": "review_supplier_application",
        "name": "Review supplier application",
        "description": "Input: extraction JSON (schemas/extraction.schema.json). "
                       "Output: decision JSON (schemas/decision.schema.json).",
        "tags": ["procurement", "supplier-onboarding"],
    }],
}


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def make_message(extraction):
    """Intake -> Review: the extraction as a data Part of an A2A Message."""
    return {
        "kind": "message",
        "messageId": str(uuid.uuid4()),
        "role": "user",
        "contextId": extraction["case_id"],
        "parts": [{"kind": "data", "data": extraction,
                   "metadata": {"schema": "extraction.schema.json"}}],
    }


def read_message(message):
    """Review side: take the extraction out of the message (and refuse anything else)."""
    for part in message.get("parts", []):
        if part.get("kind") == "data" and part.get("metadata", {}).get("schema") == "extraction.schema.json":
            return part["data"]
    raise ValueError("message has no extraction data part")


def make_task(message, state="submitted"):
    return {
        "kind": "task",
        "id": str(uuid.uuid4()),
        "contextId": message["contextId"],
        "status": {"state": state, "timestamp": _now()},
        "history": [message],
        "artifacts": [],
    }


def complete_task(task, decision_doc):
    """Review -> Intake/host: attach the decision as an Artifact and mark the task completed."""
    task["artifacts"].append({
        "artifactId": str(uuid.uuid4()),
        "name": "decision",
        "parts": [{"kind": "data", "data": decision_doc,
                   "metadata": {"schema": "decision.schema.json"}}],
    })
    task["status"] = {"state": "completed", "timestamp": _now()}
    return task


def fail_task(task, reason):
    task["status"] = {"state": "failed", "timestamp": _now(),
                      "message": {"kind": "message", "role": "agent",
                                  "parts": [{"kind": "text", "text": reason}]}}
    return task
