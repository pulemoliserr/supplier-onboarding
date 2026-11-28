"""The schema files in schemas/ must agree with the code."""
import csv
import json
from pathlib import Path

import pytest

from decide import MISSING_CODES, decide
from tools import check_sanctions_impl, lookup_supplier_impl

ROOT = Path(__file__).resolve().parent.parent
SCHEMAS = ROOT / "schemas"
jsonschema = pytest.importorskip("jsonschema")


def _codes():
    with open(SCHEMAS / "reason_codes.csv", newline="", encoding="utf-8") as f:
        return {r["reason_code"]: r["decision"] for r in csv.DictReader(f)}


def test_reason_code_table_matches_decide():
    for code, decision in _codes().items():
        assert decide([{"code": code}]) == decision, code
    assert MISSING_CODES <= set(_codes())


def test_tool_outputs_match_schema(conn, sanctions):
    tools = json.loads((SCHEMAS / "tools.schema.json").read_text(encoding="utf-8"))
    for vat, name in [("", ""), ("DE208713567", "Schwarzmann Handels GmbH"), ("DE526018156", "Brandt Metallbau GmbH")]:
        jsonschema.validate(lookup_supplier_impl(conn, vat, name), tools["lookup_supplier"]["outputSchema"])
    for name in ["", "Dornfeld Industrial Export GmbH", "Dornfeld Industrial Exprt", "Brandt Metallbau GmbH"]:
        jsonschema.validate(check_sanctions_impl(sanctions, name), tools["check_sanctions"]["outputSchema"])
