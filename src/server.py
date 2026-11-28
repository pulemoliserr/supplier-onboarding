"""MCP server with two read-only tools: lookup_supplier and check_sanctions.

Run it by itself (it talks over stdio, so it waits silently for a client):

    python src/server.py

Data locations (environment variables, defaults in brackets):
    SUPPLIER_DB     [mock/suppliers.db]
    SANCTIONS_CSV   [mock/sanctions.csv]

If the data cannot be read the tool raises an error. MCP then answers with isError=true,
and the review step turns that into CHECK_NOT_RUN. A failed check is never read as "no hit".
"""
import os
import sqlite3
from pathlib import Path

from tools import check_sanctions_impl, load_sanctions, lookup_supplier_impl

# The SDK renamed FastMCP to MCPServer in version 2. Support both.
try:
    from mcp.server.mcpserver import MCPServer as _Server  # mcp 2.x
except ImportError:  # pragma: no cover
    from mcp.server.fastmcp import FastMCP as _Server  # mcp 1.x

ROOT = Path(__file__).resolve().parent.parent
mcp = _Server("supplier-checks")


def _db_path():
    return os.environ.get("SUPPLIER_DB", str(ROOT / "mock" / "suppliers.db"))


def _sanctions_path():
    return os.environ.get("SANCTIONS_CSV", str(ROOT / "mock" / "sanctions.csv"))


@mcp.tool()
def lookup_supplier(vat_id: str, company_name: str) -> dict:
    """Find an existing supplier with the same VAT ID (duplicate) or the same cleaned name
    as a blocked supplier. Read-only."""
    # mode=ro opens the database read-only and fails if the file does not exist
    conn = sqlite3.connect(f"file:{_db_path()}?mode=ro", uri=True)
    try:
        return lookup_supplier_impl(conn, vat_id, company_name)
    finally:
        conn.close()


@mcp.tool()
def check_sanctions(name: str) -> dict:
    """Compare a company name with the sanctions list: exact or near hits. Read-only."""
    return check_sanctions_impl(load_sanctions(_sanctions_path()), name)


if __name__ == "__main__":
    mcp.run()  # stdio
