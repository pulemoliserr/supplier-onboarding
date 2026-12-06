"""Tests added after Angie's review of pull request #1. One section per review point."""
import itertools
import json
import random
import re
from pathlib import Path

import jsonschema
import pytest

from decide import decide
from evaluate import evaluate, load_labels
from evidence import check_evidence
from generate_cases import CASES, _build_numbers, _taken_vats, generate
from llm import ModelReply
from offline import OfflineModel, oracle_extract, rules_extract
from pipeline import FREE_TEXT_CASE_ID, audit_record, decision_document, is_free_text, process_case
from tools import check_sanctions_impl, lookup_supplier_impl
from validate import vat_ok

ROOT = Path(__file__).resolve().parent.parent
LABELS = load_labels()
ALL_CODES = [row.split(",")[0] for row in
             (ROOT / "schemas" / "reason_codes.csv").read_text(encoding="utf-8").splitlines()[1:] if row]
VAT_IN_TEXT = re.compile(r"(?i)(?<![A-Za-z0-9])DE(?:[ ]?\d){8,10}(?![ ]?\d)")


def text_of(case_id):
    return (ROOT / "cases" / f"{case_id}.txt").read_text(encoding="utf-8")


# 1. Every generated VAT ID that is meant to be valid starts with a non-zero digit
#    and passes the same validator the pipeline uses.

def test_generated_valid_vat_ids_start_nonzero_and_pass():
    """200 seeds, not just the shipped seed 7, so the rule holds for any regeneration."""
    for seed in range(200):
        _check_seed(seed)


def _check_seed(seed):
    rng, taken = random.Random(seed), _taken_vats()
    for case in CASES:
        vat, other_vat, _iban, _old_iban = _build_numbers(case, rng, taken)
        meant_valid = [other_vat] if other_vat else []
        if case.vat_mode in ("valid",) or case.vat_mode.startswith("supplier:"):
            meant_valid.append(vat)
        for v in meant_valid:
            assert v[2] != "0", f"seed {seed}, {case.id}: {v} starts with 0 after DE"
            assert vat_ok(v), f"seed {seed}, {case.id}: {v} fails the validator"
        if case.vat_mode in ("short", "bad_digit"):
            assert not vat_ok(vat), f"seed {seed}, {case.id}: planted invalid VAT {vat} passes"


def test_every_vat_in_the_committed_cases_is_valid_unless_planted_invalid():
    """The same check on the files we actually ship, including S-015's second VAT ID."""
    planted_invalid = {c.id for c in CASES if c.vat_mode in ("short", "bad_digit")}
    for case_id in LABELS:
        found = {m.group(0).replace(" ", "").upper() for m in VAT_IN_TEXT.finditer(text_of(case_id))}
        assert found, f"{case_id} has no VAT ID in its text"
        for v in found:
            if case_id in planted_invalid:
                assert not vat_ok(v), f"{case_id}: planted invalid VAT {v} passes"
            else:
                assert v[2] != "0" and vat_ok(v), f"{case_id}: {v} should be a valid VAT ID"


def test_committed_cases_match_the_generator(tmp_path):
    generate(tmp_path, seed=7)
    for case_id in LABELS:
        assert (tmp_path / "cases" / f"{case_id}.txt").read_text(encoding="utf-8") == text_of(case_id)


# 2. EVIDENCE_NOT_FOUND together with missing fields, and every combination the
#    decision schema has to accept.

def test_every_combination_of_reason_codes_gives_a_schema_valid_decision():
    """All 2^13 combinations: decide() and the schema's ok / missing_items / flagged rules
    must always agree, so no real case can produce a decision document that fails."""
    assert len(ALL_CODES) == 13
    schema = json.loads((ROOT / "schemas" / "decision.schema.json").read_text(encoding="utf-8"))
    validator = jsonschema.Draft202012Validator(schema)
    checked = 0
    for r in range(len(ALL_CODES) + 1):
        for combo in itertools.combinations(ALL_CODES, r):
            findings = [{"code": c, "source": "test", "detail": ""} for c in combo]
            doc = {"schema_version": "1.0", "case_id": "S-001", "decision": decide(findings),
                   "reason_codes": list(combo), "tools_called": [], "confidence": "low", "summary": "x"}
            errors = list(validator.iter_errors(doc))
            assert not errors, f"{combo} -> {doc['decision']}: {errors[0].message}"
            checked += 1
    assert checked == 2 ** 13


def test_evidence_failure_and_missing_field_coexist_and_flag(conn, sanctions):
    """The model leaves the IBAN empty and invents an email: MISSING_FIELD and
    EVIDENCE_NOT_FOUND both appear, the case is flagged, and the document is schema-valid."""
    x = rules_extract("S-001", text_of("S-001"))
    x["iban"], x["evidence"]["iban"] = None, None
    x["contact_email"] = "accounts@brandt-metallbau.example"
    x["evidence"]["contact_email"] = "Contact: accounts@brandt-metallbau.example"

    class Fixed:
        model = "fixed"

        def complete(self, system, user, task=None):
            return ModelReply(json.dumps(x), 10, 5, "fixed", 0.0)

    r = process_case("S-001", text_of("S-001"), Fixed(), OfflineModel("rules"),
                     lambda v, n: lookup_supplier_impl(conn, v, n), lambda n: check_sanctions_impl(sanctions, n))
    codes = r["decision_doc"]["reason_codes"]
    assert {"MISSING_FIELD", "EVIDENCE_NOT_FOUND"} <= set(codes)
    assert r["decision_doc"]["decision"] == "flagged"
    assert r["summary_input"]["checks"]["fields_missing"] == ["iban"]
    assert r["summary_input"]["checks"]["evidence_missing"] == ["contact_email"]


def test_one_field_is_never_both_missing_and_evidence_failed():
    """An empty value has nothing to prove, so the evidence check skips it."""
    x = rules_extract("S-001", text_of("S-001"))
    x["vat_id"], x["evidence"]["vat_id"] = None, "made-up quote"
    assert [f for f in check_evidence(x, text_of("S-001")) if f["field"] == "vat_id"] == []


def test_missing_items_document_rejects_a_flag_code():
    """The schema really enforces the split: missing_items with a flag code is refused."""
    findings = [{"code": "MISSING_FIELD", "source": "t", "detail": ""}]
    doc = decision_document("S-001", "missing_items", findings, [], "low", "x")
    assert doc["decision"] == "missing_items"
    with pytest.raises(jsonschema.ValidationError):
        decision_document("S-001", "missing_items",
                          findings + [{"code": "EVIDENCE_NOT_FOUND", "source": "t", "detail": ""}], [], "low", "x")


# 3. Free-text case IDs (S-900 to S-999) stay out of the pilot and the evaluation.

def test_labels_never_use_the_free_text_range():
    assert FREE_TEXT_CASE_ID == "S-900" and is_free_text(FREE_TEXT_CASE_ID)
    assert not any(is_free_text(c) for c in LABELS)
    assert all(not is_free_text(c.id) for c in CASES)


def test_evaluation_excludes_free_text_cases(conn, sanctions):
    tools = (lambda v, n: lookup_supplier_impl(conn, v, n), lambda n: check_sanctions_impl(sanctions, n))
    m = OfflineModel("rules")
    labelled = process_case("S-001", text_of("S-001"), m, m, *tools)
    free = process_case(FREE_TEXT_CASE_ID, text_of("S-001"), m, m, *tools)
    ev = evaluate([labelled, free], LABELS)
    assert ev["cases"] == 1 and ev["excluded"] == [FREE_TEXT_CASE_ID]
    assert audit_record(free)["free_text"] is True and audit_record(labelled)["free_text"] is False


def test_oracle_refuses_free_text_cases():
    with pytest.raises(ValueError, match="no label"):
        oracle_extract(FREE_TEXT_CASE_ID, "any text", LABELS)


# 4. The app tells people its audit log is temporary.

def test_temporary_audit_log_is_documented():
    app = (ROOT / "streamlit_app.py").read_text(encoding="utf-8")
    assert "This log is temporary" in app
    assert "lost when the" in (ROOT / "README.md").read_text(encoding="utf-8")
    assert "Streamlit Community Cloud" in (ROOT / "src" / "audit.py").read_text(encoding="utf-8")
