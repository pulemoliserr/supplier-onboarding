"""The Supplier Check Report Maria reads: one HTML page per case, plus a review list.

Plain HTML with inline styles, no scripts, so the files open in any browser and can be
printed or attached. The list puts flagged cases first, then missing items, then ok.
"""
import html
from pathlib import Path

from evidence import locate
from offline import REASON_TEXT

BADGE = {
    "ok": ("OK, ready for approval", "#1f7a3a", "#e6f4ea"),
    "missing_items": ("Missing items", "#8a5a00", "#fff4e0"),
    "flagged": ("Flagged, check before deciding", "#a1251b", "#fdecea"),
}
ORDER = {"flagged": 0, "missing_items": 1, "ok": 2}
FIELD_LABELS = {"company_name": "Company name", "vat_id": "VAT ID", "iban": "IBAN", "contact_email": "Contact email"}
DOC_LABELS = {"trade_register": "Trade register extract", "bank_confirmation": "Bank confirmation",
              "tax_certificate": "Tax certificate"}
PART_LABELS = {"form": "application form", **{k: v.lower() for k, v in DOC_LABELS.items()}}

CSS = """
body{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;max-width:860px;margin:24px auto;padding:0 16px;color:#1d1d1f;background:#fff;line-height:1.45}
h1{font-size:1.5rem;margin:0 0 4px} h2{font-size:1.05rem;margin:28px 0 8px;border-bottom:1px solid #ddd;padding-bottom:4px}
.badge{display:inline-block;padding:6px 12px;border-radius:6px;font-weight:600}
table{border-collapse:collapse;width:100%} td,th{text-align:left;padding:6px 8px;border-bottom:1px solid #eee;vertical-align:top}
th{font-weight:600;color:#555;font-size:.9rem} .muted{color:#666;font-size:.9rem}
.pass{color:#1f7a3a;font-weight:600} .fail{color:#a1251b;font-weight:600}
.note{background:#f5f5f7;padding:12px 14px;border-radius:8px}
.actions span{display:inline-block;border:1px solid #bbb;border-radius:6px;padding:6px 12px;margin-right:8px;color:#333}
code{font-size:.85rem;background:#f5f5f7;padding:1px 4px;border-radius:4px}
a{color:#0b57d0}
"""


def e(value):
    return html.escape("" if value is None else str(value))


def _page(title, body):
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>{e(title)}</title><style>{CSS}</style></head><body>{body}</body></html>")


def _badge(decision):
    label, fg, bg = BADGE[decision]
    return f'<span class="badge" style="color:{fg};background:{bg}">{label}</span>'


def case_page(result, text):
    x = result["extraction"]
    doc = result["decision_doc"]
    checks = result["summary_input"]["checks"]

    rows = []
    for field, label in FIELD_LABELS.items():
        quote = (x.get("evidence") or {}).get(field)
        where = PART_LABELS.get(locate(quote, text), "") if quote else ""
        bad_evidence = field in checks["evidence_missing"]
        value = e(x.get(field)) if x.get(field) else '<span class="fail">not found</span>'
        found = ('<span class="fail">quote not found in the application</span>' if bad_evidence
                 else (f"{e(where)}: <code>{e(quote)}</code>" if quote else ""))
        rows.append(f"<tr><td>{label}</td><td>{value}</td><td class='muted'>{found}</td></tr>")

    def check(ok, text_ok, text_bad):
        return f'<span class="pass">✓ {text_ok}</span>' if ok else f'<span class="fail">✗ {text_bad}</span>'

    sup = result["tool_results"].get("lookup_supplier", {}).get("matches", []) if result["tool_results"] else []
    hits = result["tool_results"].get("check_sanctions", {}).get("hits", []) if result["tool_results"] else []
    ran = set(doc["tools_called"]) - {f["source"] for f in result["findings"] if f["code"] == "CHECK_NOT_RUN"}

    checklist = [
        ("Documents", check(not checks["documents_missing"], "all three present",
                            "missing: " + ", ".join(DOC_LABELS[d] for d in checks["documents_missing"]))),
        ("VAT ID", check(checks["vat_valid"], "format and check digit correct",
                         "missing" if checks.get("vat_status") == "missing"
                         else "fails the format or check-digit test")),
        ("IBAN", check(checks["iban_valid"], "checksum correct",
                       "missing" if checks.get("iban_status") == "missing"
                       else "fails the checksum test")),
        ("Existing suppliers", "<span class='muted'>not checked</span>" if "lookup_supplier" not in ran else
         check(not sup, "no duplicate, not blocked",
               "; ".join(f"{m['supplier_id']} ({m['status']}, {m['match_type'].replace('_', ' ')})" for m in sup))),
        ("Sanctions list", "<span class='muted'>not checked</span>" if "check_sanctions" not in ran else
         check(not hits, "no match",
               "; ".join(f"{h['match_type']} match with {h['entry_id']} “{h['listed_name']}”" for h in hits))),
        ("Evidence", check(not checks["evidence_missing"], "every value found word for word",
                           "not found for: " + ", ".join(checks["evidence_missing"]))),
    ]
    reasons = "".join(
        f"<li><code>{e(f['code'])}</code> {e(REASON_TEXT[f['code']].format(fields=', '.join(checks['fields_missing'])))}"
        f"<br><span class='muted'>{e(f['detail'])}</span></li>"
        for f in result["findings"]
    ) or "<li>None</li>"

    body = f"""
<p class="muted"><a href="index.html">← Review list</a></p>
<h1>Supplier Check Report: {e(x.get('company_name') or 'unknown applicant')}</h1>
<p class="muted">Case {e(result['case_id'])} · processed {e(result['processed_at'].replace('+00:00', ''))} UTC ·
confidence of the reading: {e(doc['confidence'])}</p>
<p>{_badge(doc['decision'])}</p>
<h2>Note</h2>
<div class="note">{e(doc['summary'])}</div>
<h2>Checks</h2>
<table>{''.join(f'<tr><td style="width:170px">{a}</td><td>{b}</td></tr>' for a, b in checklist)}</table>
<h2>Reasons</h2><ul>{reasons}</ul>
<h2>What was read from the application</h2>
<table><tr><th>Field</th><th>Value</th><th>Found in</th></tr>{''.join(rows)}</table>
<p class="muted">Documents recognised: {e(', '.join(DOC_LABELS[d] for d in x.get('documents_present', [])) or 'none')}</p>
<h2>Your decision</h2>
<p class="actions"><span>Approve</span><span>Request documents</span><span>Reject</span></p>
<p class="muted">Record it with <code>python src/clerk.py {e(result['case_id'])} approve|request_documents|reject "reason"</code>.
The system never approves a supplier by itself.</p>
"""
    return _page(f"Supplier check {result['case_id']}", body)


def index_page(results, title="Supplier review list"):
    ordered = sorted(results, key=lambda r: (ORDER[r["decision_doc"]["decision"]], r["case_id"]))
    counts = {k: sum(r["decision_doc"]["decision"] == k for r in results) for k in ORDER}
    rows = "".join(
        f"<tr><td><a href='{e(r['case_id'])}.html'>{e(r['case_id'])}</a></td>"
        f"<td>{e(r['extraction'].get('company_name') or 'unknown')}</td>"
        f"<td>{_badge(r['decision_doc']['decision'])}</td>"
        f"<td class='muted'>{e(', '.join(r['decision_doc']['reason_codes']) or '–')}</td></tr>"
        for r in ordered
    )
    body = f"""
<h1>{e(title)}</h1>
<p class="muted">{len(results)} applications · {counts['flagged']} flagged · {counts['missing_items']} missing items ·
{counts['ok']} ok. Flagged cases first. All data is invented.</p>
<table><tr><th>Case</th><th>Company</th><th>Result</th><th>Reasons</th></tr>{rows}</table>
"""
    return _page(title, body)


def write_reports(results, texts, out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for r in results:
        (out / f"{r['case_id']}.html").write_text(case_page(r, texts.get(r["case_id"], "")), encoding="utf-8")
    (out / "index.html").write_text(index_page(results), encoding="utf-8")
    return out / "index.html"
