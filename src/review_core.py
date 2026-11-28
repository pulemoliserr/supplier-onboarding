"""The code part of the review step: rules, both tools, decision.

The tools are passed in as functions, so the same code works with
  - the direct implementations (tests, quick runs), or
  - the MCP client (McpToolClient.lookup_supplier / .check_sanctions).

Code calls both tools every time, so the model never decides whether a check runs.
If a tool fails, the finding is CHECK_NOT_RUN and the case is flagged, never passed.
"""
from decide import decide, findings_from_tools
from validate import validate


def run_review(extraction, lookup, sanctions):
    """Return {"decision", "findings", "tools_called", "tool_results"} for one extraction.

    lookup(vat_id, company_name) -> {"matches": [...]}
    sanctions(name)              -> {"hits": [...]}
    Both may raise any exception; that becomes CHECK_NOT_RUN.
    """
    findings = validate(extraction)
    vat = extraction.get("vat_id") or ""
    name = extraction.get("company_name") or ""

    lookup_result, sanctions_result = {"matches": []}, {"hits": []}
    tools_called = []

    for tool_name, call in (
        ("lookup_supplier", lambda: lookup(vat, name)),
        ("check_sanctions", lambda: sanctions(name)),
    ):
        tools_called.append(tool_name)
        try:
            result = call()
        except Exception as e:
            findings.append({
                "code": "CHECK_NOT_RUN",
                "source": tool_name,
                "detail": f"{tool_name} did not run: {e}",
            })
            continue
        if tool_name == "lookup_supplier":
            lookup_result = result
        else:
            sanctions_result = result

    findings += findings_from_tools(lookup_result, sanctions_result)
    return {
        "decision": decide(findings),
        "findings": findings,
        "tools_called": tools_called,
        # raw tool answers, so the summary input and the report can show what was matched
        "tool_results": {"lookup_supplier": lookup_result, "check_sanctions": sanctions_result},
    }
