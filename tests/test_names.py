import pytest

from names import allowed_distance, clean_name, compare, levenshtein


def test_umlauts_ampersand_legal_form_and_case():
    assert clean_name("Müller & Söhne GmbH") == clean_name("Mueller und Soehne")


def test_word_order_does_not_matter():
    assert clean_name("Hartmann Logistik KG") == clean_name("Logistik Hartmann")


def test_legal_forms_are_dropped():
    assert clean_name("Hartmann Logistik GmbH & Co. KG") == clean_name("Hartmann Logistik KG")
    assert clean_name("Schwarzmann Handels AG") == clean_name("Schwarzmann Handels GmbH")


def test_punctuation_and_hyphens():
    assert clean_name("Müller-Metall e.K.") == "metall mueller"


def test_a_name_that_is_only_a_legal_form_is_kept():
    assert clean_name("GmbH") == "gmbh"


def test_empty_and_none():
    assert clean_name("") == "" and clean_name(None) == ""


@pytest.mark.parametrize("a,b,d", [("kitten", "sitting", 3), ("abc", "abc", 0), ("", "abc", 3)])
def test_levenshtein(a, b, d):
    assert levenshtein(a, b) == d


def test_allowed_distance_grows_with_length():
    assert allowed_distance("abc", "abd") == 0
    assert allowed_distance("abcdefgh", "abcdefgx") == 1
    assert allowed_distance("a" * 20, "a" * 20) == 2


def test_compare_exact_near_and_none():
    assert compare("baltic meridian shipping", "baltic meridian shipping") == ("exact", 0)
    assert compare("baltic meridian shiping", "baltic meridian shipping") == ("near", 1)
    assert compare("completely different name", "baltic meridian shipping")[0] is None


def test_short_names_must_match_exactly():
    assert compare("ost", "obst") == (None, 1)


def test_empty_names_never_match():
    assert compare("", "") == (None, None)
