"""Set the decision from the findings. Plain code, so it cannot fail silently.

Priority: flagged beats missing_items beats ok. No findings means ok.
"""

# Findings that only mean "something is absent". Every other code is a flag.
MISSING_CODES = {
    "MISSING_FIELD",
    "MISSING_TRADE_REGISTER",
    "MISSING_BANK_CONFIRMATION",
    "MISSING_TAX_CERTIFICATE",
}


def decide(findings):
    codes = {f["code"] for f in findings}
    if not codes:
        return "ok"
    if codes <= MISSING_CODES:
        return "missing_items"
    return "flagged"


def findings_from_tools(lookup_result, sanctions_result):
    """Turn the two tool results into findings."""
    findings = []

    for m in lookup_result.get("matches", []):
        if m["match_type"] == "same_vat":
            findings.append({
                "code": "DUPLICATE_SUPPLIER",
                "source": "lookup_supplier",
                "detail": f"VAT ID already held by supplier {m['supplier_id']} ({m['status']})",
            })
        elif m["match_type"] == "blocked_name":
            findings.append({
                "code": "BLOCKED_SUPPLIER",
                "source": "lookup_supplier",
                "detail": f"Name matches blocked supplier {m['supplier_id']}",
            })

    for h in sanctions_result.get("hits", []):
        code = "SANCTIONS_EXACT" if h["match_type"] == "exact" else "SANCTIONS_NEAR"
        findings.append({
            "code": code,
            "source": "check_sanctions",
            "detail": f"{h['match_type']} match with {h['entry_id']} '{h['listed_name']}' "
                      f"(distance {h['distance']})",
        })

    return findings
