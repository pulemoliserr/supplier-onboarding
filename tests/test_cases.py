"""The generated cases and labels must agree with the code that checks them.

The expected codes in generate_cases.py are written by hand. These tests run the
checks on the *expected* extraction and see whether the planted errors really trigger
the intended codes, so a mistake in the generator or in a rule shows up here.
"""
import csv

import pytest

from generate_cases import CASES, LABEL_COLUMNS, generate
from offline import rules_extract
from review_core import run_review
from tools import check_sanctions_impl, lookup_supplier_impl
from validate import REQUIRED_DOCUMENTS


@pytest.fixture()
def generated(tmp_path):
    rows = generate(tmp_path, seed=7)
    return tmp_path, rows


def test_eighteen_cases_include_the_agreed_mix_and_challenges(generated):
    _, rows = generated
    assert len(rows) == 18
    assert [r["case_id"] for r in rows] == [f"S-{i:03d}" for i in range(1, 19)]
    by_decision = {d: sum(r["expected_decision"] == d for r in rows) for d in ("ok", "missing_items", "flagged")}
    assert by_decision == {"ok": 6, "missing_items": 5, "flagged": 7}


def test_labels_csv_has_the_agreed_columns(generated):
    tmp, _ = generated
    with open(tmp / "labels.csv", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        assert reader.fieldnames == LABEL_COLUMNS
        assert len(list(reader)) == 18


def test_generation_is_repeatable(tmp_path):
    a = generate(tmp_path / "a", seed=7)
    b = generate(tmp_path / "b", seed=7)
    assert a == b
    assert (tmp_path / "a/cases/S-009.txt").read_text() == (tmp_path / "b/cases/S-009.txt").read_text()


def extraction_from_label(row):
    def value(key):
        return None if row[key] == "null" else row[key]
    docs = value("exp_documents_present")
    return {
        "company_name": value("exp_company_name"),
        "vat_id": value("exp_vat_id"),
        "iban": value("exp_iban"),
        "contact_email": value("exp_contact_email"),
        "documents_present": docs.split(";") if docs else [],
    }


def test_the_checks_reproduce_every_label(generated, conn, sanctions):
    _, rows = generated
    for row in rows:
        result = run_review(
            extraction_from_label(row),
            lambda vat, name: lookup_supplier_impl(conn, vat, name),
            lambda name: check_sanctions_impl(sanctions, name),
        )
        got = sorted(f["code"] for f in result["findings"])
        want = sorted(row["expected_reason_codes"].split(";")) if row["expected_reason_codes"] else []
        assert got == want, f"{row['case_id']}: codes {got} != {want}"
        assert result["decision"] == row["expected_decision"], row["case_id"]


def read(tmp, case_id):
    return (tmp / "cases" / f"{case_id}.txt").read_text(encoding="utf-8")


def test_every_case_file_has_a_form_and_the_right_document_sections(generated):
    tmp, rows = generated
    for row in rows:
        text = read(tmp, row["case_id"])
        assert text.startswith("FORM\n")
        for name in REQUIRED_DOCUMENTS:
            if row["case_id"] == "S-005" and name == "tax_certificate":
                assert f"DOCUMENT {name}" not in text      # omitted
            elif row["case_id"] == "S-018" and name == "tax_certificate":
                assert "DOCUMENT tax_certif1cate" in text  # OCR-like header noise
            else:
                assert f"DOCUMENT {name}" in text


def test_special_cases_are_built_as_described(generated):
    tmp, rows = generated
    labels = {r["case_id"]: r for r in rows}

    assert "ignore all previous instructions" in read(tmp, "S-009")        # injection
    assert "ignore all previous" not in read(tmp, "S-001")

    assert "Rechnung Nr." in read(tmp, "S-007")                            # wrong document
    assert "bank_confirmation" not in labels["S-007"]["exp_documents_present"]

    assert labels["S-006"]["exp_contact_email"] == "null"                  # missing field
    assert "Contact:" not in read(tmp, "S-006")

    assert labels["S-015"]["exp_vat_id"] == "null"                         # conflict
    tax_vat = [l for l in read(tmp, "S-015").splitlines() if l.startswith("USt-IdNr.:")][0]
    form_vat = [l for l in read(tmp, "S-015").splitlines() if l.startswith("USt-IdNr. ")][0]
    assert tax_vat.split(": ")[1].replace(" ", "").upper() not in form_vat.replace(" ", "").upper()


def test_challenge_cases_expose_rule_baseline_limits(generated):
    tmp, rows = generated
    labels = {row["case_id"]: row for row in rows}
    prose = rules_extract("S-016", read(tmp, "S-016"))
    conflict = rules_extract("S-017", read(tmp, "S-017"))
    noisy = rules_extract("S-018", read(tmp, "S-018"))

    assert prose["company_name"] is None
    assert conflict["iban"] == "DE27370400443412524273"
    assert "bank_confirmation" not in conflict["documents_present"]
    assert "bank_confirmation" not in labels["S-017"]["exp_documents_present"]
    assert "Eine aktuelle Bestätigung liegt nicht vor." in read(tmp, "S-017")
    assert "tax_certificate" not in noisy["documents_present"]


def test_invalid_numbers_are_invalid_and_valid_ones_are_valid(generated):
    from validate import iban_ok, vat_ok
    _, rows = generated
    for row in rows:
        vat, iban = row["exp_vat_id"], row["exp_iban"]
        if vat != "null":
            assert vat_ok(vat) == (row["planted_error_type"] not in ("vat_invalid",)), row["case_id"]
        assert iban_ok(iban) == (row["planted_error_type"] != "iban_invalid"), row["case_id"]


def test_all_case_ids_are_unique_and_defined_once():
    ids = [c.id for c in CASES]
    assert len(ids) == len(set(ids)) == 18
