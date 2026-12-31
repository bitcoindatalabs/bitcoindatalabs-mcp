"""Offline fixture tests so GitHub Actions CI runs full MCP v1.0 verification without network or clones."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import sys
import tomllib
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters, stdio_client

from bitcoindatalabs_mcp import manifest_client as mc
from bitcoindatalabs_mcp import tools


def _write_fixture_bundle(root: Path) -> Path:
    files: dict[str, dict] = {}

    def put(rel: str, payload: dict) -> None:
        fp = root / rel
        fp.parent.mkdir(parents=True, exist_ok=True)
        raw = (json.dumps(payload, separators=(",", ":")) + "\n").encode("utf-8")
        fp.write_bytes(raw)
        files[rel] = {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}

    put("facts/catalog.json", {
        "schema_version": "1.0.0",
        "published_at": "2026-12-30T22:00:00Z",
        "data_through_by_domain": {"core_dev": "2026-12-27"},
        "metrics": [{"id": "core_prs_merged", "domain": "core_dev", "title": "Merged PRs"}],
        "leaderboards": [{"id": "core_contributors_commits", "domain": "core_dev", "title": "Top Authors"}],
        "reports": {"twib": {"count": 1, "latest": "2026-12-27"}},
        "research_studies": ["pq-exposure-migration"],
        "out_of_scope": ["Live BTC/USD spot price"],
        "out_of_scope_guidance": "BDL does not cover BTC spot price.",
        "attribution": {
            "organization": "Bitcoin Data Labs (501(c)(3) Nonprofit)",
            "orcid": "0009-0004-7944-3492",
            "code_repo": "https://github.com/bitcoindatalabs/bitcoindatalabs-mcp",
        },
    })
    put("facts/metrics/core_prs_merged.json", {
        "metric_id": "core_prs_merged",
        "title": "Bitcoin Core Merged Pull Requests",
        "unit": "PRs",
        "latest": {"period": "2026-11", "value": 155},
        "monthly": [{"period": "2026-11", "value": 155}],
        "yearly": [{"period": "2026", "value": 1547}],
        "provenance": {
            "source": "Bitcoin Data Labs",
            "citation": "Source: Bitcoin Data Labs (bitcoindatalabs.org)",
            "data_through": "2026-12-27",
            "published_at": "2026-12-30T22:00:00Z",
            "definition": "Merged PRs in bitcoin/bitcoin",
            "dashboard_url": "https://orange-dev.bitcoindatalabs.org/",
        },
    })
    manifest = {
        "schema_version": "1.0.0",
        "published_at": "2026-12-30T22:00:00Z",
        "base_url": f"file://{root}",
        "data_through_by_domain": {"core_dev": "2026-12-27"},
        "files": files,
    }
    mp = root / "manifest.json"
    mp.write_text(json.dumps(manifest), encoding="utf-8")
    return mp


def test_offline_manifest_and_tools_fixture(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    mp = _write_fixture_bundle(tmp_path)
    mc.reset_memory_cache()
    monkeypatch.setenv("BDL_MANIFEST_URL", f"file://{mp}")

    cat = tools.search_catalog()
    assert cat["data"]["schema_version"] == "1.0.0"
    assert cat["provenance"]["source"] == "Bitcoin Data Labs"

    met = tools.get_metric("core_prs_merged", granularity="month")
    assert met["data"]["series"][0]["value"] == 155

    bad = tools.get_metric("nonexistent_metric")
    assert "valid_metric_ids" in bad["data"]


def test_offline_mcp_stdio_handshake(tmp_path: Path) -> None:
    mp = _write_fixture_bundle(tmp_path)

    async def _run() -> tuple[list[str], list[str], list[str], dict, dict]:
        env = dict(os.environ)
        env["BDL_MANIFEST_URL"] = f"file://{mp}"
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "bitcoindatalabs_mcp.server"],
            env=env,
        )
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                t_list = await session.list_tools()
                r_list = await session.list_resources()
                p_list = await session.list_prompts()
                res = await session.call_tool("search_catalog", {})
                attr = await session.read_resource("bdl://attribution")
                return (
                    [t.name for t in t_list.tools],
                    [str(r.uri) for r in r_list.resources],
                    [p.name for p in p_list.prompts],
                    json.loads(res.content[0].text),
                    json.loads(attr.contents[0].text),
                )

    t_names, r_uris, p_names, cat_payload, attr_payload = asyncio.run(_run())
    assert len(t_names) == 15
    assert "get_metric" in t_names
    assert "get_report" in t_names
    assert "lookup_ln_nodes" in t_names
    assert len(r_uris) == 10
    assert len(p_names) == 6
    assert cat_payload["data"]["schema_version"] == "1.0.0"
    assert attr_payload["orcid"] == "0009-0004-7944-3492"


def test_server_manifest_and_version_sync() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    srv = json.loads((repo_root / "server.json").read_text(encoding="utf-8"))
    with (repo_root / "pyproject.toml").open("rb") as f:
        py_ver = tomllib.load(f)["project"]["version"]
    assert 1 <= len(srv["description"]) <= 100
    assert 1 <= len(srv["title"]) <= 100
    assert srv["version"] == py_ver == srv["packages"][0]["version"]


def test_registry_ownership_and_version_sync() -> None:
    root = Path(__file__).resolve().parents[1]
    readme = (root / "README.md").read_text(encoding="utf-8")
    assert "mcp-name: io.github.bitcoindatalabs/bitcoindatalabs-mcp" in readme
    srv = json.loads((root / "server.json").read_text(encoding="utf-8"))
    from bitcoindatalabs_mcp import __version__
    assert srv["version"] == __version__
    assert srv["packages"][0]["version"] == __version__
