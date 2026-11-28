import pytest

from decide import decide
from validate import (
    iban_ok, make_iban, make_vat, normalise_id, validate, vat_check_digit, vat_ok,
)

# Published example numbers: DE136695976 and DE811128135 are valid German VAT IDs,
# DE89370400440532013000 is the well-known IBAN example.
VALID_VATS = ["DE136695976", "DE811128135", "DE123456788"]
VALID_IBANS = ["DE89370400440532013000", "DE23100000001234567890"]


def good_extraction(**changes):
    e = {
        "company_name": "Brandt Metallbau GmbH",
        "vat_id": "DE811128135",
        "iban": "DE89370400440532013000",
        "contact_email": "einkauf@brandt-metallbau.example",
        "documents_present": ["trade_register", "bank_confirmation", "tax_certificate"],
    }
    e.update(changes)
    return e


def codes(findings):
    return sorted(f["code"] for f in findings)


# ----------------------------------------------------------------- VAT ID
@pytest.mark.parametrize("vat", VALID_VATS)
def test_valid_vat_ids_pass(vat):
    assert vat_ok(vat)


def test_the_old_example_vat_id_fails_its_check_digit():
    # DE123456789 was used as an example in the schema document. Its check digit is wrong.
    assert not vat_ok("DE123456789")
    assert vat_ok("DE123456788")


@pytest.mark.parametrize("vat", ["DE12345678", "DE1234567890", "FR12345678901", "DE12345678A", ""])
def test_wrong_shape_fails(vat):
    assert not vat_ok(vat)


def test_wrong_check_digit_fails():
    assert not vat_ok("DE811128136")


def test_spaces_and_case_are_ignored():
    assert vat_ok("de 811 128 135")
    assert normalise_id("de 811 128 135") == "DE811128135"


def test_make_vat_always_passes():
    for d8 in ["10000000", "12345678", "99999999", "20871356"]:
        assert vat_ok(make_vat(d8))


def test_check_digit_range():
    assert all(0 <= vat_check_digit(f"{n:08d}") <= 9 for n in range(0, 100000, 997))


# ------------------------------------------------------------------- IBAN
@pytest.mark.parametrize("iban", VALID_IBANS)
def test_valid_ibans_pass(iban):
    assert iban_ok(iban)


def test_iban_with_spaces_and_lowercase_passes():
    assert iban_ok("de89 3704 0044 0532 0130 00")


@pytest.mark.parametrize("iban", [
    "DE89370400440532013001",      # last digit changed: checksum fails
    "DE8937040044053201300",       # one digit short
    "FR1420041010050500013M02606",  # not German
    "",
])
def test_bad_ibans_fail(iban):
    assert not iban_ok(iban)


def test_make_iban_always_passes_and_rejects_bad_input():
    assert iban_ok(make_iban("370400440532013000"))
    assert make_iban("370400440532013000") == "DE89370400440532013000"
    with pytest.raises(ValueError):
        make_iban("123")


# ----------------------------------------------------------- validate()
def test_a_good_extraction_has_no_findings():
    assert validate(good_extraction()) == []


def test_findings_have_the_agreed_shape():
    f = validate(good_extraction(vat_id="DE811128136"))[0]
    assert set(f) == {"code", "source", "detail"} and f["source"] == "rule"


def test_empty_fields_are_reported_once_each():
    e = good_extraction(contact_email=None, company_name="")
    assert codes(validate(e)) == ["MISSING_FIELD", "MISSING_FIELD"]


def test_a_missing_vat_id_is_missing_not_invalid():
    assert codes(validate(good_extraction(vat_id=None))) == ["MISSING_FIELD"]


def test_each_missing_document_has_its_own_code():
    e = good_extraction(documents_present=["trade_register"])
    assert codes(validate(e)) == ["MISSING_BANK_CONFIRMATION", "MISSING_TAX_CERTIFICATE"]


def test_invalid_numbers_get_their_codes():
    e = good_extraction(vat_id="DE811128136", iban="DE89370400440532013001")
    assert codes(validate(e)) == ["IBAN_INVALID", "VAT_FORMAT_INVALID"]


def test_no_documents_key_means_all_three_missing():
    e = good_extraction()
    del e["documents_present"]
    assert len(validate(e)) == 3


# --------------------------------------------------------------- decide()
def f(code):
    return {"code": code, "source": "rule", "detail": ""}


def test_no_findings_means_ok():
    assert decide([]) == "ok"


def test_only_missing_things_means_missing_items():
    assert decide([f("MISSING_FIELD"), f("MISSING_TAX_CERTIFICATE")]) == "missing_items"


def test_any_other_code_means_flagged():
    assert decide([f("VAT_FORMAT_INVALID")]) == "flagged"


def test_flagged_beats_missing_items():
    assert decide([f("MISSING_FIELD"), f("SANCTIONS_NEAR")]) == "flagged"


def test_a_check_that_did_not_run_is_never_ok():
    assert decide([f("CHECK_NOT_RUN")]) == "flagged"
    assert decide([f("TEXT_CONVERSION_FAILED")]) == "flagged"
    assert decide([f("EVIDENCE_NOT_FOUND")]) == "flagged"


def test_vat_leading_zero_is_invalid():
    # python-stdnum rejects German VAT IDs whose first digit is 0
    from validate import make_vat, vat_ok, vat_problem
    v = make_vat("07924402")
    assert not vat_ok(v)
    assert "starts with 0" in vat_problem(v)
