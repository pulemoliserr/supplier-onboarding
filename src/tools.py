"""The logic of the two read-only tools. Plain functions, so they are easy to test.

server.py wraps these as MCP tools. Tests call them directly.
"""
import csv

from names import clean_name, compare
from validate import normalise_id


def load_sanctions(path):
    """Read the sanctions CSV (entry_id, name, country) and add the cleaned name."""
    with open(path, newline="", encoding="utf-8") as f:
        return [
            {"entry_id": r["entry_id"], "name": r["name"], "name_clean": clean_name(r["name"])}
            for r in csv.DictReader(f)
        ]


def lookup_supplier_impl(conn, vat_id, company_name):
    """Same VAT ID as an existing supplier (duplicate), or same cleaned name as a blocked one.

    `conn` is an open sqlite3 connection. All SQL is parameterised.
    """
    matches = []

    vat = normalise_id(vat_id)
    if vat:
        rows = conn.execute(
            "SELECT supplier_id, status FROM suppliers WHERE vat_id = ? ORDER BY supplier_id",
            (vat,),
        )
        for supplier_id, status in rows:
            matches.append({"supplier_id": supplier_id, "match_type": "same_vat", "status": status})

    name = clean_name(company_name)
    if name:
        rows = conn.execute(
            "SELECT supplier_id, status FROM suppliers "
            "WHERE status = 'blocked' AND name_clean = ? ORDER BY supplier_id",
            (name,),
        )
        for supplier_id, status in rows:
            matches.append({"supplier_id": supplier_id, "match_type": "blocked_name", "status": status})

    return {"matches": matches}


def check_sanctions_impl(entries, name):
    """Compare a company name with the sanctions list: exact or near hits."""
    cleaned = clean_name(name)
    hits = []
    for e in entries:
        match_type, distance = compare(cleaned, e["name_clean"])
        if match_type:
            hits.append({
                "entry_id": e["entry_id"],
                "listed_name": e["name"],
                "match_type": match_type,
                "distance": distance,
            })
    hits.sort(key=lambda h: (h["distance"], h["entry_id"]))
    return {"hits": hits}
