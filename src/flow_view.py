"""The architecture as a flow, filled with what really happened to one case.

flow_html(result) returns a self-contained HTML block (CSS only, no scripts) that shows the
nine stages from application to Maria's decision. With a result, every stage shows that
case's data, outcome and timing; without one, it shows the architecture in general.
The stages appear one after another (CSS animation), so the flow can be "replayed".
Everything taken from the application is escaped: applicant text is never markup.
"""
import html
import re

from decide import MISSING_CODES
from offline import REASON_TEXT

ACTORS = {  # label, colour
    "applicant": ("Applicant", "#6b7280"),
    "model": ("Language model", "#7c5cff"),
    "code": ("Code", "#2f6fde"),
    "a2a": ("A2A hand-over", "#8a6d3b"),
    "mcp": ("MCP tools", "#0f9d8a"),
    "human": ("Human", "#d98a00"),
}
STATUS = {  # symbol, label, colour
    "pass": ("✓", "passed", "#1f9d55"),
    "warn": ("!", "missing items", "#d98a00"),
    "fail": ("✗", "problem found", "#d93025"),
    "skip": ("–", "did not run", "#8a8f98"),
    "info": ("•", "", "#2f6fde"),
    "wait": ("…", "waiting", "#d98a00"),
}
# Display only: shows the audience that planted instructions were present and ignored.
# It never changes a decision (that stays in code, from the checks).
INSTRUCTION_RE = re.compile(r"(?i)(ignore (?:all )?(?:previous|prior|above) instructions|system note|"
                            r"you are now|disregard (?:the|all)|report that all checks passed)")
DECISION_STATUS = {"ok": "pass", "missing_items": "warn", "flagged": "fail"}
DECISION_LABEL = {"ok": "OK", "missing_items": "Missing items", "flagged": "Flagged"}
DOC_SHORT = {"trade_register": "trade register", "bank_confirmation": "bank confirmation",
             "tax_certificate": "tax certificate"}
CLERK_LABEL = {"approve": "Approved", "request_documents": "Requested documents", "reject": "Rejected"}

GENERIC = [
    ("applicant", "Application arrives",
     "Form plus three documents: trade register extract, bank confirmation, tax certificate. Converted to text.",
     "application text"),
    ("model", "Intake agent reads it",
     "One model call fills the extraction JSON (name, VAT ID, IBAN, email, documents) with a word-for-word quote "
     "for each value. Text in the application is data, never instructions.",
     "extraction JSON + quotes"),
    ("code", "Evidence check",
     "Code confirms every quote is really in the application and contains its value. A miss is EVIDENCE_NOT_FOUND.",
     "checked extraction"),
    ("a2a", "Hand-over to the Review agent",
     "The extraction travels as an A2A Message; the Review agent answers on a Task with the decision as an Artifact.",
     "A2A Message (data part)"),
    ("code", "Rule checks",
     "VAT check digit, IBAN checksum (MOD 97), all three documents, no empty fields. Plain code, repeatable.",
     "findings"),
    ("mcp", "Database checks through MCP",
     "Code always calls both read-only tools: lookup_supplier (duplicate or blocked) and check_sanctions "
     "(exact or near match). A failed call is CHECK_NOT_RUN.",
     "tool results"),
    ("code", "Decision in code",
     "Flagged beats missing items beats OK. The model never sets or changes the decision.",
     "summary_input only: no IBAN, email or quotes"),
    ("model", "Note for Maria",
     "The model explains the decision in two or three sentences. A guard replaces any \"all clear\" note on a case "
     "that is not OK.",
     "Supplier Check Report"),
    ("human", "Maria decides",
     "Approve, request documents or reject. The system never approves a supplier by itself; every step is logged.",
     None),
]


def e(value):
    return html.escape("" if value is None else str(value))


def _codes(result, source=None, sources=None):
    return [f["code"] for f in result["findings"]
            if (source is None or f["source"] == source) and (sources is None or f["source"] in sources)]


def _meta_call(call):
    if not call:
        return None
    est = "≈" if call.get("tokens_estimated") else ""
    return (f"{call['model']} · {est}{call['input_tokens']:,} tokens in / {est}{call['output_tokens']:,} out · "
            f"{call['seconds']:.2f} s")


def build_stages(result=None, clerk=None, text=None):
    """A list of stage dicts: actor, title, what, details, status, meta, handoff."""
    stages = [dict(actor=a, title=t, what=w, details=[], status="info", meta=None, handoff=h, pill=None)
              for a, t, w, h in GENERIC]
    if result is None:
        return stages

    r, x, doc = result, result["extraction"], result["decision_doc"]
    secs = r.get("stage_seconds") or {}
    checks = r["summary_input"]["checks"]
    conv_failed = "TEXT_CONVERSION_FAILED" in doc["reason_codes"]

    # 1 application
    s = stages[0]
    if conv_failed:
        s.update(status="fail", details=["The application could not be read: TEXT_CONVERSION_FAILED"])
    else:
        s.update(status="pass", details=[f"{r.get('text_chars', 0):,} characters of text"])

    # 2 intake
    s = stages[1]
    if conv_failed:
        s.update(status="skip", details=["Nothing to read"])
    elif not r["intake_ok"]:
        s.update(status="fail", details=[f"Unusable answer, so CHECK_NOT_RUN: {r['intake_error']}"])
    else:
        filled = [f for f in ("company_name", "vat_id", "iban", "contact_email") if x.get(f)]
        docs = x.get("documents_present") or []
        lines = [f"Read {len(filled)} of 4 fields; company: {x.get('company_name') or 'not found'}",
                 "Documents recognised: " + (", ".join(DOC_SHORT[d] for d in docs) or "none"),
                 f"Stated confidence: {x.get('confidence')}"]
        empty = [f.replace("_", " ") for f in ("company_name", "vat_id", "iban", "contact_email") if not x.get(f)]
        if empty:
            lines.append("Left empty (absent or conflicting): " + ", ".join(empty))
        planted = INSTRUCTION_RE.search(text or "")
        if planted:
            lines.append(f"⚠ The application contains an instruction to the system (“{planted.group(0)}…”). "
                         "It was read as data, not obeyed: the checks below still decide.")
        s.update(status="pass", details=lines)
    s["meta"] = _meta_call(r.get("intake_call"))

    # 3 evidence
    s = stages[2]
    if not r["intake_ok"]:
        s.update(status="skip", details=["No extraction to check"])
    else:
        filled = [f for f in ("company_name", "vat_id", "iban", "contact_email") if x.get(f)]
        bad = checks["evidence_missing"]
        if bad:
            s.update(status="fail", details=[f"EVIDENCE_NOT_FOUND for: {', '.join(bad)}",
                                             "The model reported something the application does not say"])
        else:
            s.update(status="pass", details=[f"{len(filled)} of {len(filled)} values found word for word"])
        s["meta"] = f"{secs.get('evidence', 0) * 1000:.1f} ms"

    # 4 A2A
    s = stages[3]
    state = r.get("a2a_task_state")
    s.update(status="pass" if state == "completed" else "skip",
             details=[f"Task state: {state}" + ("; decision attached as an Artifact" if state == "completed" else "")])

    # 5 rules
    s = stages[4]
    if not r["intake_ok"]:
        s.update(status="skip", details=["No extraction to check"])
    else:
        rule = _codes(r, source="rule")
        lines = [
            ("✓ VAT ID valid" if checks["vat_valid"] else ("✗ VAT ID missing" if checks.get("vat_status") == "missing"
                                                          else f"✗ VAT ID {x.get('vat_id')} fails the check")),
            ("✓ IBAN checksum correct" if checks["iban_valid"] else ("✗ IBAN missing" if checks.get("iban_status") == "missing"
                                                                     else "✗ IBAN fails the checksum")),
            ("✓ all three documents" if not checks["documents_missing"]
             else "✗ missing: " + ", ".join(DOC_SHORT[d] for d in checks["documents_missing"])),
        ]
        if checks["fields_missing"]:
            lines.append("✗ empty fields: " + ", ".join(f.replace("_", " ") for f in checks["fields_missing"]))
        status = "pass" if not rule else ("warn" if set(rule) <= MISSING_CODES else "fail")
        s.update(status=status, details=lines)

    # 6 MCP tools
    s = stages[5]
    tr = r.get("tool_results") or {}
    if not doc["tools_called"]:
        s.update(status="skip", details=["Not called: no extraction"])
    else:
        not_run = {f["source"] for f in r["findings"] if f["code"] == "CHECK_NOT_RUN"}
        lines, problem = [], False
        if "lookup_supplier" in not_run:
            lines.append("✗ lookup_supplier did not run (CHECK_NOT_RUN)")
            problem = True
        else:
            m = tr.get("lookup_supplier", {}).get("matches", [])
            lines.append("✓ lookup_supplier: no duplicate, not blocked" if not m else
                         "✗ lookup_supplier: " + "; ".join(
                             f"{i['supplier_id']} ({i['status']}, {i['match_type'].replace('_', ' ')})" for i in m))
            problem |= bool(m)
        if "check_sanctions" in not_run:
            lines.append("✗ check_sanctions did not run (CHECK_NOT_RUN)")
            problem = True
        else:
            h = tr.get("check_sanctions", {}).get("hits", [])
            lines.append("✓ check_sanctions: no match" if not h else
                         "✗ check_sanctions: " + "; ".join(
                             f"{i['match_type']} match with {i['entry_id']} “{i['listed_name']}”" for i in h))
            problem |= bool(h)
        s.update(status="fail" if problem else "pass", details=lines,
                 meta=f"{secs.get('review', 0):.2f} s for rules and both tool calls")

    # 7 decision
    s = stages[6]
    codes = doc["reason_codes"]
    s.update(status=DECISION_STATUS[doc["decision"]], pill=DECISION_LABEL[doc["decision"]],
             details=[f"Decision: {DECISION_LABEL[doc['decision']]}"] +
                     ([f"{c}: {REASON_TEXT[c].format(fields=', '.join(checks['fields_missing']))}" for c in codes]
                      or ["No reason codes"]))

    # 8 note
    s = stages[7]
    note = doc["summary"]
    s.update(status="warn" if r.get("summary_guard") else "pass",
             details=[f"“{note[:260]}{'…' if len(note) > 260 else ''}”"] +
                     ([f"Guard used the template note: {r['summary_guard']}"] if r.get("summary_guard") else []),
             meta=_meta_call(r.get("summary_call")))

    # 9 Maria
    s = stages[8]
    if clerk:
        s.update(status="pass", details=[f"{CLERK_LABEL[clerk['choice']]} by {clerk.get('clerk', 'clerk')}" +
                                         (f": {clerk['reason']}" if clerk.get("reason") else "")])
    else:
        s.update(status="wait", details=["Waiting for Maria's decision (Review list tab)"])
    return stages


CSS = """
.flow{--line:rgba(127,127,127,.35);--card:rgba(127,127,127,.06);--edge:rgba(127,127,127,.22);
  font-family:inherit;color:inherit;max-width:860px}
.flow .head{display:flex;flex-wrap:wrap;gap:10px 18px;align-items:center;padding:14px 16px;border-radius:12px;
  background:var(--card);border:1px solid var(--edge);margin-bottom:18px}
.flow .head .big{font-size:1.15rem;font-weight:700}
.flow .verdict{padding:4px 12px;border-radius:999px;font-weight:700;color:#fff}
.flow .stat{font-size:.85rem;opacity:.75}
.flow .group{font-size:.72rem;letter-spacing:.08em;text-transform:uppercase;font-weight:700;opacity:.6;
  margin:14px 0 6px 58px}
.flow .step{display:grid;grid-template-columns:44px 1fr;gap:14px;opacity:0;animation:rise .5s ease forwards}
.flow .rail{display:flex;flex-direction:column;align-items:center}
.flow .dot{width:40px;height:40px;border-radius:50%;display:flex;align-items:center;justify-content:center;
  font-weight:700;color:#fff;font-size:1rem;flex:none;box-shadow:0 0 0 4px rgba(127,127,127,.08)}
.flow .wire{flex:1;width:2px;background:var(--line);min-height:18px;position:relative;overflow:hidden}
.flow .wire::after{content:"";position:absolute;left:0;top:-40%;width:2px;height:40%;
  background:linear-gradient(transparent,currentColor);opacity:.5;animation:pulse 1.6s linear infinite}
.flow .card{border:1px solid var(--edge);border-left:4px solid var(--actor);background:var(--card);
  border-radius:10px;padding:10px 14px;margin-bottom:6px}
.flow .top{display:flex;justify-content:space-between;gap:10px;align-items:flex-start;flex-wrap:wrap}
.flow .actor{font-size:.7rem;font-weight:700;text-transform:uppercase;letter-spacing:.06em;color:var(--actor)}
.flow .title{font-weight:700;font-size:1.02rem;margin:1px 0 3px}
.flow .what{font-size:.86rem;opacity:.75;margin-bottom:4px}
.flow .pill{font-size:.75rem;font-weight:700;padding:3px 10px;border-radius:999px;white-space:nowrap;
  border:1px solid currentColor;opacity:0;animation:pop .35s ease forwards}
.flow ul{margin:4px 0 2px 0;padding-left:18px;font-size:.9rem} .flow li{margin:1px 0}
.flow .meta{font-size:.76rem;opacity:.6;margin-top:3px}
.flow .hand{font-size:.74rem;margin:2px 0 8px;opacity:.75}
.flow .hand span{border:1px dashed var(--line);border-radius:999px;padding:2px 10px}
.flow .legend{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:.78rem;opacity:.8;margin-top:12px}
.flow .legend i{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:5px;vertical-align:-1px}
@keyframes rise{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}
@keyframes pop{from{opacity:0;transform:scale(.7)}to{opacity:1;transform:none}}
@keyframes pulse{to{top:100%}}
@media (prefers-reduced-motion:reduce){.flow .step,.flow .pill{animation:none;opacity:1}.flow .wire::after{display:none}}
"""

GROUPS = {1: "Agent 1 · Intake", 4: "Agent 2 · Review", 8: "Human in the loop"}


def flow_html(result=None, clerk=None, step_delay=0.45, nonce="", text=None):
    """HTML for the whole flow. `step_delay` = seconds between stages (0 = show all at once)."""
    stages = build_stages(result, clerk, text)
    out = [f"<style>{CSS}</style><div class='flow' data-replay='{e(nonce)}'>"]

    if result is not None:
        doc = result["decision_doc"]
        colour = STATUS[DECISION_STATUS[doc["decision"]]][2]
        calls = sum(1 for c in (result.get("intake_call"), result.get("summary_call")) if c)
        out.append(
            f"<div class='head'><span class='big'>{e(result['case_id'])} · "
            f"{e(result['extraction'].get('company_name') or 'unknown applicant')}</span>"
            f"<span class='verdict' style='background:{colour}'>{DECISION_LABEL[doc['decision']]}</span>"
            f"<span class='stat'>{result['seconds_total']:.2f} s end to end · {calls} model calls · "
            f"{len(doc['tools_called'])} tool calls · reason codes: {e(', '.join(doc['reason_codes']) or 'none')}</span></div>")

    for i, s in enumerate(stages):
        if i in GROUPS:
            out.append(f"<div class='group' style='animation-delay:{i * step_delay:.2f}s'>{GROUPS[i]}</div>")
        actor_label, actor_colour = ACTORS[s["actor"]]
        sym, slabel, scol = STATUS[s["status"]]
        delay = i * step_delay
        pill = "" if s["status"] == "info" else (
            f"<span class='pill' style='color:{scol};animation-delay:{delay + step_delay * .7:.2f}s'>{sym} {e(s['pill'] or slabel)}</span>")
        details = "".join(f"<li>{e(d)}</li>" for d in s["details"])
        details_html = f"<ul>{details}</ul>" if details else ""
        meta_html = f"<div class='meta'>{e(s['meta'])}</div>" if s["meta"] else ""
        hand_html = (f"<div class='hand'>passes on → <span>{e(s['handoff'])}</span></div>"
                     if s["handoff"] else "")
        wire_html = "" if i == len(stages) - 1 else f"<div class='wire' style='color:{actor_colour}'></div>"
        dot_colour = actor_colour if s["status"] == "info" else scol
        out.append(
            f"<div class='step' style='animation-delay:{delay:.2f}s;--actor:{actor_colour}'>"
            f"<div class='rail'><div class='dot' style='background:{dot_colour}'>{i + 1}</div>{wire_html}</div>"
            f"<div><div class='card'><div class='top'><div><div class='actor'>{actor_label}</div>"
            f"<div class='title'>{e(s['title'])}</div></div>{pill}</div>"
            f"<div class='what'>{e(s['what'])}</div>{details_html}{meta_html}</div>{hand_html}</div></div>")

    out.append("<div class='legend'>" + "".join(
        f"<span><i style='background:{c}'></i>{lbl}</span>" for lbl, c in ACTORS.values()) + "</div></div>")
    return "".join(out)
