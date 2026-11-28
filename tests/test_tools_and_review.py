from review_core import run_review
from seed_data import supplier_vat
from tools import check_sanctions_impl, lookup_supplier_impl


# ----------------------------------------------------------- lookup_supplier
def test_same_vat_id_is_a_duplicate(conn):
    r = lookup_supplier_impl(conn, supplier_vat("SUP-002"), "Some Other Name GmbH")
    assert r == {"matches": [{"supplier_id": "SUP-002", "match_type": "same_vat", "status": "active"}]}


def test_vat_id_is_normalised_before_the_lookup(conn):
    vat = supplier_vat("SUP-002")
    spaced = f"{vat[:2].lower()} {vat[2:5]} {vat[5:8]} {vat[8:]}"
    assert lookup_supplier_impl(conn, spaced, "x")["matches"][0]["supplier_id"] == "SUP-002"


def test_same_cleaned_name_as_a_blocked_supplier(conn):
    r = lookup_supplier_impl(conn, "DE000000000", "Schwarzmann Handels AG")
    assert [(m["supplier_id"], m["match_type"]) for m in r["matches"]] == [("SUP-900", "blocked_name")]


def test_same_name_as_an_active_supplier_is_not_a_match(conn):
    assert lookup_supplier_impl(conn, "", "Hartmann Logistik GmbH & Co. KG") == {"matches": []}


def test_empty_vat_id_matches_nothing(conn):
    assert lookup_supplier_impl(conn, "", "Unknown Firma GmbH") == {"matches": []}


def test_sql_injection_attempt_is_just_a_string(conn):
    assert lookup_supplier_impl(conn, "x' OR '1'='1", "x' OR '1'='1") == {"matches": []}
    assert conn.execute("SELECT COUNT(*) FROM suppliers").fetchone()[0] == 6


# ----------------------------------------------------------- check_sanctions
def test_exact_hit_even_with_other_spelling_of_the_legal_form(sanctions):
    hits = check_sanctions_impl(sanctions, "Dornfeld Industrial Export")["hits"]
    assert [(h["entry_id"], h["match_type"], h["distance"]) for h in hits] == [("SAN-001", "exact", 0)]


def test_near_hit_for_a_one_letter_typo(sanctions):
    hits = check_sanctions_impl(sanctions, "Baltic Meridian Shiping Ltd")["hits"]
    assert [(h["entry_id"], h["match_type"], h["distance"]) for h in hits] == [("SAN-002", "near", 1)]


def test_word_order_and_umlauts_do_not_hide_a_hit(sanctions):
    assert check_sanctions_impl(sanctions, "Export Industrial Dornfeld GmbH")["hits"][0]["match_type"] == "exact"


def test_unrelated_name_has_no_hit(sanctions):
    assert check_sanctions_impl(sanctions, "Brandt Metallbau GmbH") == {"hits": []}


def test_empty_name_has_no_hit(sanctions):
    assert check_sanctions_impl(sanctions, "") == {"hits": []}


# --------------------------------------------------------------- run_review
def direct_tools(conn, sanctions):
    return (lambda vat, name: lookup_supplier_impl(conn, vat, name),
            lambda name: check_sanctions_impl(sanctions, name))


def clean_extraction():
    return {
        "company_name": "Brandt Metallbau GmbH",
        "vat_id": "DE811128135",
        "iban": "DE89370400440532013000",
        "contact_email": "einkauf@brandt-metallbau.example",
        "documents_present": ["trade_register", "bank_confirmation", "tax_certificate"],
    }


def test_a_clean_application_is_ok(conn, sanctions):
    lookup, sanction = direct_tools(conn, sanctions)
    result = run_review(clean_extraction(), lookup, sanction)
    assert result["decision"] == "ok" and result["findings"] == []
    assert result["tools_called"] == ["lookup_supplier", "check_sanctions"]


def test_all_checks_run_so_findings_add_up(conn, sanctions):
    e = clean_extraction()
    e.update(company_name="Dornfeld Industrial Export GmbH", vat_id="DE811128136",
             documents_present=["trade_register"])
    lookup, sanction = direct_tools(conn, sanctions)
    result = run_review(e, lookup, sanction)
    assert result["decision"] == "flagged"
    assert sorted(f["code"] for f in result["findings"]) == [
        "MISSING_BANK_CONFIRMATION", "MISSING_TAX_CERTIFICATE", "SANCTIONS_EXACT", "VAT_FORMAT_INVALID"]


def test_a_failing_tool_is_check_not_run_and_never_ok(conn, sanctions):
    def broken(*_args):
        raise RuntimeError("database locked")
    _lookup, sanction = direct_tools(conn, sanctions)
    result = run_review(clean_extraction(), broken, sanction)
    assert result["decision"] == "flagged"
    [finding] = result["findings"]
    assert finding["code"] == "CHECK_NOT_RUN" and finding["source"] == "lookup_supplier"


def test_both_tools_failing_gives_two_findings(conn, sanctions):
    def broken(*_args):
        raise TimeoutError("no answer")
    result = run_review(clean_extraction(), broken, broken)
    assert [f["code"] for f in result["findings"]] == ["CHECK_NOT_RUN", "CHECK_NOT_RUN"]


def test_missing_values_are_passed_to_the_tools_as_empty_strings():
    seen = []
    run_review({"documents_present": []},
               lambda vat, name: seen.append(("lookup", vat, name)) or {"matches": []},
               lambda name: seen.append(("sanctions", name)) or {"hits": []})
    assert seen == [("lookup", "", ""), ("sanctions", "")]
