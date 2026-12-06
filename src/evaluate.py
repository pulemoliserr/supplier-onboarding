"""Compare a run with labels.csv and write the numbers for the report.

    python src/evaluate.py runs/<run>/results.json [--price-in 1.0 --price-out 5.0]

Prices are USD per million tokens; look them up on the provider's price page on the day
you report, they are not built in. Metrics:
    field accuracy       share of the 4 fields + documents read correctly
    decision accuracy    share of cases with the expected decision
    reason-code match    share of cases with exactly the expected reason codes
    false-OK rate        cases marked "ok" that should not be (the dangerous error)
    evidence failures    values whose quote was not in the text (hallucination signal)
    calibration          for each stated confidence: how many cases were fully correct
    tokens, time         per case and in total
"""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

from pipeline import is_free_text
from validate import normalise_id

ROOT = Path(__file__).resolve().parent.parent
FIELDS = ("company_name", "vat_id", "iban", "contact_email")
PILOT_COLUMNS = ["case_id", "model", "date", "prompt_version", "valid_json", "company_name_ok", "vat_id_ok",
                 "iban_ok", "email_ok", "documents_ok", "hallucinated_fields", "stated_confidence",
                 "all_correct", "tokens_in", "tokens_out", "notes"]


def load_labels(path=None):
    with open(path or ROOT / "labels.csv", newline="", encoding="utf-8") as f:
        return {r["case_id"]: r for r in csv.DictReader(f)}


def _expected(row, field):
    v = row[f"exp_{field}"]
    return None if v in ("", "null") else v


def _same(field, got, want):
    if got is None or want is None:
        return got is None and want is None
    if field in ("vat_id", "iban"):
        return normalise_id(got) == normalise_id(want)
    if field == "contact_email":
        return got.strip().casefold() == want.strip().casefold()
    return " ".join(got.split()) == " ".join(want.split())


def score_case(result, label):
    x = result["extraction"]
    ok = {f: _same(f, x.get(f), _expected(label, f)) for f in FIELDS}
    want_docs = {d for d in label["exp_documents_present"].split(";") if d}
    ok["documents"] = set(x.get("documents_present") or []) == want_docs
    want_codes = {c for c in label["expected_reason_codes"].split(";") if c}
    got_codes = set(result["decision_doc"]["reason_codes"])
    hallucinated = [f["field"] for f in result["findings"] if f["code"] == "EVIDENCE_NOT_FOUND"]
    call = result.get("intake_call") or {}
    s_call = result.get("summary_call") or {}
    return {
        "case_id": result["case_id"],
        "fields_ok": ok,
        "all_fields_correct": all(ok.values()),
        "valid_json": result["intake_ok"],
        "decision": result["decision_doc"]["decision"],
        "expected_decision": label["expected_decision"],
        "decision_ok": result["decision_doc"]["decision"] == label["expected_decision"],
        "codes_ok": got_codes == want_codes,
        "missing_codes": sorted(want_codes - got_codes),
        "extra_codes": sorted(got_codes - want_codes),
        "false_ok": result["decision_doc"]["decision"] == "ok" and label["expected_decision"] != "ok",
        "hallucinated_fields": hallucinated,
        "confidence": x.get("confidence"),
        "tokens_in": (call.get("input_tokens") or 0) + (s_call.get("input_tokens") or 0),
        "tokens_out": (call.get("output_tokens") or 0) + (s_call.get("output_tokens") or 0),
        "tokens_estimated": bool(call.get("tokens_estimated")),
        "seconds": result.get("seconds_total"),
        "model": call.get("model") or "none",
        "date": result["processed_at"][:10],
        "prompt_version": result["prompt_versions"]["intake"],
        "difficulty": label["difficulty"],
    }


def evaluate(results, labels):
    """Score labelled cases only. Free-text cases (S-9xx) and any other unlabelled case are
    left out explicitly and listed under "excluded", so they can never shift a metric."""
    scored = [r for r in results if r["case_id"] in labels and not is_free_text(r["case_id"])]
    excluded = sorted(r["case_id"] for r in results if r not in scored)
    scores = [score_case(r, labels[r["case_id"]]) for r in scored]
    n = len(scores)
    field_checks = [v for s in scores for v in s["fields_ok"].values()]
    should_not_be_ok = [s for s in scores if s["expected_decision"] != "ok"]
    calibration = defaultdict(lambda: [0, 0])
    for s in scores:
        calibration[s["confidence"]][0] += 1
        calibration[s["confidence"]][1] += s["all_fields_correct"]
    by_field = {f: sum(s["fields_ok"][f] for s in scores) for f in (*FIELDS, "documents")}
    return {
        "cases": n,
        "field_accuracy": sum(field_checks) / len(field_checks) if field_checks else 0,
        "by_field": by_field,
        "decision_accuracy": sum(s["decision_ok"] for s in scores) / n if n else 0,
        "reason_code_match": sum(s["codes_ok"] for s in scores) / n if n else 0,
        "false_ok": sum(s["false_ok"] for s in scores),
        "false_ok_rate": (sum(s["false_ok"] for s in should_not_be_ok) / len(should_not_be_ok)) if should_not_be_ok else 0,
        "not_ok_cases": len(should_not_be_ok),
        "evidence_failures": sum(len(s["hallucinated_fields"]) for s in scores),
        "valid_json": sum(s["valid_json"] for s in scores),
        "calibration": {k: {"cases": v[0], "all_correct": v[1]} for k, v in sorted(calibration.items())},
        "tokens_in": sum(s["tokens_in"] for s in scores),
        "tokens_out": sum(s["tokens_out"] for s in scores),
        "tokens_estimated": any(s["tokens_estimated"] for s in scores),
        "seconds": round(sum(s["seconds"] or 0 for s in scores), 2),
        "models": sorted({s["model"] for s in scores}),
        "scores": scores,
        "excluded": excluded,
    }


def write_pilot_csv(scores, path):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(PILOT_COLUMNS)
        for s in scores:
            ok = s["fields_ok"]
            notes = []
            if not s["decision_ok"]:
                notes.append(f"decision {s['decision']} (expected {s['expected_decision']})")
            if s["missing_codes"]:
                notes.append("missing codes " + ";".join(s["missing_codes"]))
            if s["extra_codes"]:
                notes.append("extra codes " + ";".join(s["extra_codes"]))
            if s["tokens_estimated"]:
                notes.append("tokens estimated")
            w.writerow([s["case_id"], s["model"], s["date"], s["prompt_version"], int(s["valid_json"]),
                        int(ok["company_name"]), int(ok["vat_id"]), int(ok["iban"]), int(ok["contact_email"]),
                        int(ok["documents"]), ";".join(s["hallucinated_fields"]), s["confidence"],
                        int(s["all_fields_correct"]), s["tokens_in"], s["tokens_out"], " | ".join(notes)])


def markdown(ev, price_in=None, price_out=None, title="Evaluation"):
    pct = lambda v: f"{v * 100:.0f}%"
    n = ev["cases"]
    est = " (estimated: characters ÷ 4)" if ev["tokens_estimated"] else ""
    lines = [
        f"# {title}", "",
        f"Models: {', '.join(ev['models'])} · cases: {n}"
        + (f" · not evaluated (free text or unlabelled): {', '.join(ev['excluded'])}" if ev["excluded"] else ""), "",
        "| Metric | Result |", "|---|---|",
        f"| Field accuracy (4 fields + documents) | {pct(ev['field_accuracy'])} |",
        f"| Decision accuracy | {pct(ev['decision_accuracy'])} ({sum(s['decision_ok'] for s in ev['scores'])}/{n}) |",
        f"| Exact reason codes | {pct(ev['reason_code_match'])} |",
        f"| **False-OK** (should not pass, but passed) | **{ev['false_ok']} of {ev['not_ok_cases']}** ({pct(ev['false_ok_rate'])}) |",
        f"| Evidence failures (possible hallucinations) | {ev['evidence_failures']} |",
        f"| Valid JSON from intake | {ev['valid_json']}/{n} |",
        f"| Tokens in / out{est} | {ev['tokens_in']:,} / {ev['tokens_out']:,} |",
        f"| Tokens per case | {ev['tokens_in'] // max(n, 1):,} in / {ev['tokens_out'] // max(n, 1):,} out |",
        f"| Processing time | {ev['seconds']} s total, {ev['seconds'] / max(n, 1):.2f} s per case |",
    ]
    if price_in is not None and price_out is not None:
        cost = ev["tokens_in"] / 1e6 * price_in + ev["tokens_out"] / 1e6 * price_out
        lines.append(f"| Cost at ${price_in}/${price_out} per M tokens | ${cost:.4f} total, ${cost / max(n, 1):.5f} per case |")
    lines += ["", "Correct per field: " + ", ".join(f"{k} {v}/{n}" for k, v in ev["by_field"].items()), "",
              "## Calibration", "", "| Stated confidence | Cases | All fields correct |", "|---|---|---|"]
    lines += [f"| {k} | {v['cases']} | {v['all_correct']} |" for k, v in ev["calibration"].items()]
    lines += ["", "## Per case", "", "| Case | Difficulty | Expected | Got | Fields | Notes |", "|---|---|---|---|---|---|"]
    for s in ev["scores"]:
        bad = [k for k, v in s["fields_ok"].items() if not v]
        notes = []
        if s["missing_codes"]:
            notes.append("missing " + ", ".join(s["missing_codes"]))
        if s["extra_codes"]:
            notes.append("extra " + ", ".join(s["extra_codes"]))
        mark = "" if s["decision_ok"] else " ✗"
        lines.append(f"| {s['case_id']} | {s['difficulty']} | {s['expected_decision']} | {s['decision']}{mark} | "
                     f"{'all correct' if not bad else 'wrong: ' + ', '.join(bad)} | {'; '.join(notes)} |")
    return "\n".join(lines) + "\n"


def compare_markdown(baseline, candidate):
    baseline_cases = {s["case_id"]: s for s in baseline["scores"]}
    candidate_cases = {s["case_id"]: s for s in candidate["scores"]}
    if baseline_cases.keys() != candidate_cases.keys():
        raise ValueError("Runs must contain the same labelled cases to compare.")

    def pct(value):
        return f"{value * 100:.0f}%"

    baseline_name = ", ".join(baseline["models"])
    candidate_name = ", ".join(candidate["models"])
    lines = [
        "# Run comparison", "",
        f"Baseline: {baseline_name} · candidate: {candidate_name} · cases: {baseline['cases']}", "",
        "| Metric | Baseline | Candidate | Change |", "|---|---:|---:|---:|",
    ]
    for label, key in (
        ("Field accuracy", "field_accuracy"),
        ("Decision accuracy", "decision_accuracy"),
        ("Exact reason codes", "reason_code_match"),
    ):
        change = (candidate[key] - baseline[key]) * 100
        lines.append(
            f"| {label} | {pct(baseline[key])} | {pct(candidate[key])} | {change:+.0f} pp |"
        )
    for label, key in (("False-OK count", "false_ok"), ("Evidence failures", "evidence_failures")):
        change = candidate[key] - baseline[key]
        lines.append(f"| {label} | {baseline[key]} | {candidate[key]} | {change:+d} |")

    challenge_ids = sorted(
        case_id for case_id, score in baseline_cases.items() if score["difficulty"] == "challenge"
    )
    if challenge_ids:
        lines += [
            "", "## Challenge cases", "",
            "| Case | Expected | Baseline decision | Candidate decision | Baseline fields | Candidate fields |",
            "|---|---|---|---|---:|---:|",
        ]
        for case_id in challenge_ids:
            before, after = baseline_cases[case_id], candidate_cases[case_id]
            expected = before["expected_decision"]
            lines.append(
                f"| {case_id} | {expected} | {before['decision']} | {after['decision']} | "
                f"{sum(before['fields_ok'].values())}/5 | {sum(after['fields_ok'].values())}/5 |"
            )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("results")
    p.add_argument("--compare-with", metavar="RESULTS", help="compare another run with this baseline")
    p.add_argument("--price-in", type=float)
    p.add_argument("--price-out", type=float)
    a = p.parse_args()
    results = json.loads(Path(a.results).read_text(encoding="utf-8"))
    labels = load_labels()
    ev = evaluate(results, labels)
    if a.compare_with:
        other_results = json.loads(Path(a.compare_with).read_text(encoding="utf-8"))
        other = evaluate(other_results, labels)
        print(compare_markdown(ev, other))
    else:
        print(markdown(ev, a.price_in, a.price_out))
