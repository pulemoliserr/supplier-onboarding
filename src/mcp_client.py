"""A small synchronous client for server.py.

Simple rather than fast: every call starts the server, makes the call and stops it again
(about a second). That is fine for 15 test cases. Any failure raises ToolFailed, which
review_core.run_review turns into a CHECK_NOT_RUN finding.

    client = McpToolClient()
    client.lookup_supplier("DE811128135", "Brandt Metallbau GmbH")
    client.check_sanctions("Brandt Metallbau GmbH")
"""
import asyncio
import json
import os
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVER = str(Path(__file__).resolve().parent / "server.py")


class ToolFailed(Exception):
    """A tool could not run, or returned an error."""


class McpToolClient:
    def __init__(self, env=None, timeout=30):
        """`env` adds or overrides environment variables for the server (e.g. SUPPLIER_DB)."""
        self.env = env or {}
        self.timeout = timeout

    async def _call(self, tool, arguments):
        params = StdioServerParameters(
            command=sys.executable,
            args=[SERVER],
            env={**os.environ, **self.env},
        )
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.call_tool(tool, arguments)
        text = " ".join(getattr(c, "text", "") for c in result.content)
        # mcp 2.x calls the flag is_error, mcp 1.x calls it isError
        is_error = getattr(result, "is_error", None)
        if is_error is None:
            is_error = getattr(result, "isError", False)
        if is_error:
            raise ToolFailed(f"{tool} returned an error: {text[:200]}")
        try:
            return json.loads(text)
        except ValueError as e:
            raise ToolFailed(f"{tool} returned something that is not JSON: {text[:200]}") from e

    def call(self, tool, arguments):
        try:
            return asyncio.run(asyncio.wait_for(self._call(tool, arguments), self.timeout))
        except ToolFailed:
            raise
        except Exception as e:  # server did not start, timeout, broken pipe ...
            raise ToolFailed(f"{tool} could not run: {e!r}") from e

    def lookup_supplier(self, vat_id, company_name):
        return self.call("lookup_supplier", {"vat_id": vat_id or "", "company_name": company_name or ""})

    def check_sanctions(self, name):
        return self.call("check_sanctions", {"name": name or ""})
