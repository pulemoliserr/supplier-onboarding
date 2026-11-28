"""Name cleaning and fuzzy matching, used by both MCP tools.

Cleaning makes spelling variants equal: case, umlauts, '&' versus 'und', legal forms
and word order. Matching then allows a few letters of difference, depending on length.
Pure Python, no dependencies. For a long sanctions list, swap in rapidfuzz.
"""
import re
import unicodedata

LEGAL_FORMS = {
    "gmbh", "mbh", "ag", "kg", "ohg", "ug", "gbr", "se", "ek", "eg", "kgaa", "co",
    "haftungsbeschraenkt", "ltd", "llc", "inc", "sa", "sarl", "bv", "nv",
}
STOP_WORDS = {"und"}


def clean_name(name):
    """'Müller & Söhne GmbH' -> 'mueller soehne' (lowercase, no legal form, words sorted)."""
    s = (name or "").lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        s = s.replace(a, b)
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.replace("&", " und ").replace(".", "")
    s = re.sub(r"[^a-z0-9]+", " ", s)
    tokens = s.split()
    kept = [t for t in tokens if t not in LEGAL_FORMS and t not in STOP_WORDS]
    if not kept:  # the name was only a legal form: keep what there is
        kept = [t for t in tokens if t not in STOP_WORDS]
    return " ".join(sorted(kept))


def levenshtein(a, b):
    """Number of single-letter edits between two strings."""
    if a == b:
        return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def allowed_distance(a, b):
    """How many letters may differ: stricter for short names (assumption, tune it)."""
    n = max(len(a), len(b))
    if n < 6:
        return 0
    if n < 12:
        return 1
    return 2


def compare(clean_a, clean_b):
    """Return (match_type, distance): 'exact', 'near' or None."""
    if not clean_a or not clean_b:
        return None, None
    d = levenshtein(clean_a, clean_b)
    if d == 0:
        return "exact", 0
    if d <= allowed_distance(clean_a, clean_b):
        return "near", d
    return None, d
