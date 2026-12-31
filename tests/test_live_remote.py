"""Live remote canary tests verifying https://mcp.bitcoindatalabs.org and bitcoindatalabs/mcp-data over HTTPS."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import httpx
import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from bitcoindatalabs_mcp import manifest_client as mc
from bitcoindatalabs_mcp import tools


def test_remote_production_manifest_and_python_tools(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    mc.reset_memory_cache()
    monkeypatch.setenv("BDL_MANIFEST_URL", mc.DEFAULT_MANIFEST_URL)
    monkeypatch.setenv("BDL_MCP_CACHE_DIR", str(tmp_path))

    cat = tools.search_catalog()
    assert cat["data"]["schema_version"] == "1.0.0"
    assert len(cat["data"]["metrics"]) >= 16

    prs = tools.get_metric("core_prs_merged", start="2026-01", end="2026-12", granularity="month")
    nov = next((r for r in prs["data"]["series"] if r["period"] == "2026-11"), None)
    assert nov and nov["value"] == 155

    twib = tools.get_report("twib", period="latest")
    assert twib["provenance"]["summary_origin"] == "ai_summarized"

    ln = tools.lookup_ln_nodes(["ACINQ", "Bitfinex"])
    assert len(ln["data"]["results"]) == 2
    assert ln["data"]["shared_channels"] is not None


def test_remote_production_streamable_http_mcp() -> None:
    health = httpx.get("https://mcp.bitcoindatalabs.org/health", timeout=15.0)
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    async def _run() -> None:
        async with streamable_http_client("https://mcp.bitcoindatalabs.org/mcp") as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tlist = await session.list_tools()
                assert len(tlist.tools) == 13
                res = await session.call_tool("get_l2_audit", {"network": "liquid"})
                payload = json.loads(res.content[0].text)
                assert "is_backed" not in payload["data"]
                assert payload["data"]["latest_reserves"]["reserve_btc"] > 500

    asyncio.run(_run())


def test_remote_production_parquet_release_and_sql(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Verify live GitHub Release Parquet download, SHA-256 verification, and sandboxed DuckDB SQL."""
    from bitcoindatalabs_mcp import manifest_client as mc
    from bitcoindatalabs_mcp import sql_sandbox

    mc.reset_memory_cache()
    monkeypatch.setenv("BDL_MANIFEST_URL", "https://raw.githubusercontent.com/bitcoindatalabs/mcp-data/main/manifest.json")
    monkeypatch.setenv("BDL_MCP_CACHE_DIR", str(tmp_path))

    cat = sql_sandbox.describe_table()
    assert cat["data"]["table_count"] == 14

    r = sql_sandbox.query_sql(
        "SELECT status, COUNT(*) AS n FROM core_bips GROUP BY 1 ORDER BY 2 DESC LIMIT 5"
    )
    assert r["data"]["row_count"] >= 3
    assert "not a published Bitcoin Data Labs figure" in r["provenance"]["citation"]
    # Verify SHA-256 cached parquet file exists inside tmp_path/sha256/
    cached = list((tmp_path / "sha256").glob("*.parquet"))
    assert len(cached) == 1
