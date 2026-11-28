"""End-to-end test through the real MCP server over stdio (starts server.py as a process)."""
import pytest

pytest.importorskip("mcp")

from mcp_client import McpToolClient, ToolFailed
from review_core import run_review
from seed_data import supplier_vat


@pytest.fixture()
def client(mock_dir):
    return McpToolClient(env={
        "SUPPLIER_DB": str(mock_dir / "suppliers.db"),
        "SANCTIONS_CSV": str(mock_dir / "sanctions.csv"),
    })


def test_lookup_supplier_over_mcp(client):
    r = client.lookup_supplier(supplier_vat("SUP-001"), "Hartmann Logistik GmbH & Co. KG")
    assert [m["match_type"] for m in r["matches"]] == ["same_vat"]


def test_check_sanctions_over_mcp(client):
    r = client.check_sanctions("Baltic Meridian Shiping Ltd")
    assert r["hits"][0]["match_type"] == "near"


def test_the_server_lists_exactly_two_tools(mock_dir):
    import asyncio
    import os
    import sys

    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    from mcp_client import SERVER

    async def names():
        params = StdioServerParameters(command=sys.executable, args=[SERVER],
                                       env={**os.environ, "SUPPLIER_DB": str(mock_dir / "suppliers.db"),
                                            "SANCTIONS_CSV": str(mock_dir / "sanctions.csv")})
        async with stdio_client(params) as (r, w):
            async with ClientSession(r, w) as s:
                await s.initialize()
                return sorted(t.name for t in (await s.list_tools()).tools)

    assert asyncio.run(names()) == ["check_sanctions", "lookup_supplier"]


def test_a_missing_database_is_a_tool_error_not_an_empty_result(mock_dir):
    broken = McpToolClient(env={
        "SUPPLIER_DB": str(mock_dir / "does_not_exist.db"),
        "SANCTIONS_CSV": str(mock_dir / "sanctions.csv"),
    })
    with pytest.raises(ToolFailed):
        broken.lookup_supplier("DE811128135", "Brandt Metallbau GmbH")


def test_review_through_mcp_turns_a_broken_tool_into_check_not_run(mock_dir):
    broken = McpToolClient(env={
        "SUPPLIER_DB": str(mock_dir / "does_not_exist.db"),
        "SANCTIONS_CSV": str(mock_dir / "sanctions.csv"),
    })
    extraction = {
        "company_name": "Brandt Metallbau GmbH", "vat_id": "DE811128135",
        "iban": "DE89370400440532013000", "contact_email": "a@b.example",
        "documents_present": ["trade_register", "bank_confirmation", "tax_certificate"],
    }
    result = run_review(extraction, broken.lookup_supplier, broken.check_sanctions)
    assert result["decision"] == "flagged"
    assert [f["code"] for f in result["findings"]] == ["CHECK_NOT_RUN"]
    assert result["findings"][0]["source"] == "lookup_supplier"
