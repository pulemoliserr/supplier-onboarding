"""Code checks for an extracted application: formats, checksums, documents, empty fields.

No model is involved here. Everything is plain code, so the result is repeatable.

A finding is a dict: {"code": ..., "source": "rule", "detail": ...}
"""
import re

REQUIRED_DOCUMENTS = ("trade_register", "bank_confirmation", "tax_certificate")
REQUIRED_FIELDS = ("company_name", "vat_id", "iban", "contact_email")


# --------------------------------------------------------------------------
# VAT ID (German USt-IdNr.): "DE" + 9 digits, the first digit is not 0, and the
# 9th digit is a check digit (ISO 7064 MOD 11,10 over the first 8 digits).
# Same rules as python-stdnum's stdnum.de.vat.
# --------------------------------------------------------------------------
def normalise_id(value):
    """Uppercase and remove spaces: 'de 811 128 135' -> 'DE811128135'."""
    return re.sub(r"\s+", "", value or "").upper()


def vat_check_digit(d8):
    """Check digit for the first 8 digits of a German VAT ID."""
    product = 10
    for ch in d8:
        s = (int(ch) + product) % 10 or 10
        product = (2 * s) % 11
    c = 11 - product
    return 0 if c == 10 else c


def make_vat(d8):
    """Build a VAT ID with a correct check digit (for synthetic test data)."""
    return f"DE{d8}{vat_check_digit(d8)}"


def vat_problem(vat_id):
    """Return None if the VAT ID is fine, otherwise a short reason."""
    v = normalise_id(vat_id)
    if not re.fullmatch(r"DE\d{9}", v):
        return f"{v!r} is not 'DE' plus 9 digits"
    if v[2] == "0":
        return f"{v!r} starts with 0 after 'DE', which German VAT IDs never do"
    expected = vat_check_digit(v[2:10])
    if expected != int(v[10]):
        return f"{v!r} has a wrong check digit (expected {expected})"
    return None


def vat_ok(vat_id):
    return vat_problem(vat_id) is None


# --------------------------------------------------------------------------
# IBAN (German): "DE" + 20 digits, MOD 97 checksum
# --------------------------------------------------------------------------
def iban_problem(iban):
    """Return None if the IBAN is fine, otherwise a short reason."""
    s = normalise_id(iban)
    if not re.fullmatch(r"DE\d{20}", s):
        return f"{s!r} is not 'DE' plus 20 digits"
    rearranged = s[4:] + s[:4]
    number = int("".join(str(int(c, 36)) for c in rearranged))  # A=10 ... Z=35
    if number % 97 != 1:
        return f"{s!r} fails the MOD 97 checksum"
    return None


def iban_ok(iban):
    return iban_problem(iban) is None


def make_iban(bban18):
    """Build a German IBAN from 18 digits (bank code + account) with correct check digits."""
    if not re.fullmatch(r"\d{18}", bban18):
        raise ValueError("bban18 must be exactly 18 digits")
    check = 98 - int(bban18 + "131400") % 97  # 'DE' -> 13 14, check digits 00
    return f"DE{check:02d}{bban18}"


# --------------------------------------------------------------------------
# All code checks for one extraction
# --------------------------------------------------------------------------
def _finding(code, detail):
    return {"code": code, "source": "rule", "detail": detail}


def validate(extraction):
    """Run every rule and return a list of findings (empty list = nothing wrong).

    Expects the extraction JSON: company_name, vat_id, iban, contact_email
    (a value or None) and documents_present (list of names).
    """
    findings = []

    for field in REQUIRED_FIELDS:
        if extraction.get(field) in (None, ""):
            findings.append(_finding("MISSING_FIELD", f"{field} is empty"))

    if extraction.get("vat_id"):
        problem = vat_problem(extraction["vat_id"])
        if problem:
            findings.append(_finding("VAT_FORMAT_INVALID", problem))

    if extraction.get("iban"):
        problem = iban_problem(extraction["iban"])
        if problem:
            findings.append(_finding("IBAN_INVALID", problem))

    present = set(extraction.get("documents_present") or [])
    for doc in REQUIRED_DOCUMENTS:
        if doc not in present:
            findings.append(_finding(f"MISSING_{doc.upper()}", f"{doc} is not present"))

    return findings
