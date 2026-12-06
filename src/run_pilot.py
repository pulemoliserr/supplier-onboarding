"""Run the whole pipeline on the test cases and write everything a report needs.

    python src/run_pilot.py --offline rules          # no API key: regex baseline, all labelled cases
    python src/run_pilot.py --offline oracle         # plumbing test: must match labels.csv
    python src/run_pilot.py --pilot                  # Claude on the 7 pilot cases (needs .env)
    python src/run_pilot.py                          # Claude on all labelled cases
    python src/run_pilot.py --cases S-001 S-009 --model claude-sonnet-5-5
    python src/run_pilot.py --direct-tools           # skip the MCP process (faster)

Output in runs/<timestamp>_<model>/:
    results.json        everything per case
    pilot_results.csv   one row per case, the columns of our pilot sheet
    evaluation.md       the metrics table
    reports/index.html  Maria's review list, one report page per case
and the audit log in logs/run_<timestamp>.jsonl.
"""
import argparse
import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from audit import AuditLog  # noqa: E402
from evaluate import evaluate, load_labels, markdown, write_pilot_csv  # noqa: E402
from pipeline import audit_record, process_case, read_application  # noqa: E402
from report import write_reports  # noqa: E402

PILOT_CASES = ["S-001", "S-002", "S-003", "S-006", "S-007", "S-009", "S-015"]


def ensure_mock_data():
    if not (ROOT / "mock" / "suppliers.db").exists() or not (ROOT / "mock" / "sanctions.csv").exists():
        from mock_data import build_db, write_sanctions
        build_db(ROOT / "mock" / "suppliers.db")
        write_sanctions(ROOT / "mock" / "sanctions.csv")


def make_tools(direct):
    if direct:
        from tools import check_sanctions_impl, load_sanctions, lookup_supplier_impl
        conn = sqlite3.connect(f"file:{ROOT / 'mock' / 'suppliers.db'}?mode=ro", uri=True)
        entries = load_sanctions(ROOT / "mock" / "sanctions.csv")
        return (lambda vat, name: lookup_supplier_impl(conn, vat, name),
                lambda name: check_sanctions_impl(entries, name))
    from mcp_client import McpToolClient
    client = McpToolClient()
    return client.lookup_supplier, client.check_sanctions


def make_models(offline, model_name):
    if offline:
        from offline import OfflineModel
        m = OfflineModel(offline)
        return m, m
    from llm import AnthropicModel
    m = AnthropicModel(model=model_name)
    return m, m


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--offline", choices=["rules", "oracle"], help="no API: regex baseline or label oracle")
    p.add_argument("--model", help="Anthropic model (default: ANTHROPIC_MODEL in .env, else claude-haiku-5-5)")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--cases", nargs="+", help="case ids, e.g. S-001 S-009")
    g.add_argument("--pilot", action="store_true", help="the 7 pilot cases")
    p.add_argument("--direct-tools", action="store_true", help="call the tool functions without MCP")
    p.add_argument("--out", help="output folder (default runs/<timestamp>_<model>)")
    p.add_argument("--price-in", type=float, help="USD per million input tokens, for the cost line")
    p.add_argument("--price-out", type=float, help="USD per million output tokens")
    a = p.parse_args(argv)

    ensure_mock_data()
    intake_model, summary_model = make_models(a.offline, a.model)
    lookup, sanctions = make_tools(a.direct_tools)
    labels = load_labels()

    case_ids = a.cases or (PILOT_CASES if a.pilot else sorted(labels))
    stamp = datetime.now().strftime("%Y%m%dT%H%M%S_%f")[:-3]
    model_tag = intake_model.model.replace("/", "-")
    out = Path(a.out) if a.out else ROOT / "runs" / f"{stamp}_{model_tag}"
    out.mkdir(parents=True, exist_ok=True)
    log = AuditLog(ROOT / "logs" / f"run_{stamp}.jsonl")
    log.write({"event": "run_started", "model": intake_model.model, "cases": case_ids,
               "tools": "direct" if a.direct_tools else "mcp"})

    results, texts = [], {}
    for case_id in case_ids:
        text, conversion_finding = read_application(ROOT / "cases" / f"{case_id}.txt")
        texts[case_id] = text
        r = process_case(case_id, text, intake_model, summary_model, lookup, sanctions, conversion_finding)
        results.append(r)
        log.write(audit_record(r))
        print(f"{case_id}  {r['decision_doc']['decision']:<13} {', '.join(r['decision_doc']['reason_codes']) or '-'}")

    (out / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    ev = evaluate(results, labels)
    write_pilot_csv(ev["scores"], out / "pilot_results.csv")
    (out / "evaluation.md").write_text(
        markdown(ev, a.price_in, a.price_out, title=f"Evaluation: {intake_model.model}, {len(results)} cases"),
        encoding="utf-8")
    index = write_reports(results, texts, out / "reports")
    log.write({"event": "run_finished", "cases": len(results), "decision_accuracy": ev["decision_accuracy"],
               "false_ok": ev["false_ok"]})

    print(f"\ndecision accuracy {ev['decision_accuracy']:.0%} · false-OK {ev['false_ok']} · "
          f"field accuracy {ev['field_accuracy']:.0%}")
    print(f"results:  {out}\nreports:  {index}\naudit log: {log.path}")
    return ev


if __name__ == "__main__":
    main()
