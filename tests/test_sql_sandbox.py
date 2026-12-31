"""Security & functional test suite for Phase 2 local-only DuckDB SQL sandbox (v1.1)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from bitcoindatalabs_mcp import manifest_client as mc
from bitcoindatalabs_mcp import sql_sandbox

LOCAL_MANIFEST = Path("/home/sorukumar/dev/github/mcp-data/manifest.json")

pytestmark = pytest.mark.skipif(
    not LOCAL_MANIFEST.is_file(),
    reason="Requires local built mcp-data/manifest.json with Phase 2 Parquet staging",
)


@pytest.fixture(autouse=True)
def _point_at_built_manifest(monkeypatch: pytest.MonkeyPatch) -> None:
    mc.reset_memory_cache()
    monkeypatch.setenv("BDL_MANIFEST_URL", f"file://{LOCAL_MANIFEST}")


def test_describe_table_lists_all_14_tables() -> None:
    resp = sql_sandbox.describe_table()
    data = resp["data"]
    assert data["table_count"] == 14
    names = {t["table"] for t in data["tables"]}
    assert {"core_prs", "core_commits", "core_contributors", "eco_developers", "ln_nodes", "ln_channels", "mining_blocks", "l2_liquid_reserves"}.issubset(names)
    eco = next(t for t in data["tables"] if t["table"] == "eco_developers")
    assert eco["maturity"] == "beta_iterating"


def test_describe_table_schema_privacy_and_samples() -> None:
    for tname, forbidden in [
        ("core_commits", {"author_email", "committer_email", "author_domain", "timezone_offset_minutes"}),
        ("core_contributors", {"geo_country_name", "geo_macro_region", "github_location", "email"}),
        ("ln_nodes", {"client_confidence", "client_reason", "address_1", "address_2"}),
        ("l2_liquid_reserves", {"is_backed"}),
    ]:
        resp = sql_sandbox.describe_table(tname)
        cols = {c["name"] for c in resp["data"]["columns"]}
        assert not forbidden.intersection(cols), f"Forbidden cols in {tname}: {forbidden.intersection(cols)}"
        assert len(resp["data"]["sample_rows"]) == 3


def test_query_sql_cross_domain_functional_and_attribution() -> None:
    # 1. Core PR parity check (Nov 2026 == 155)
    r1 = sql_sandbox.query_sql(
        "SELECT COUNT(*) AS merged_nov_2026 FROM core_prs "
        "WHERE repository_name = 'bitcoin/bitcoin' "
        "AND strftime(CAST(merged_at AS TIMESTAMP), '%Y-%m') = '2026-11'"
    )
    assert r1["data"]["rows"][0]["merged_nov_2026"] == 155
    assert "not a published Bitcoin Data Labs figure" in r1["provenance"]["citation"]
    assert r1["provenance"]["summary_origin"] == "custom_sql"

    # 2. Multi-table JOIN (Core PRs + Contributors)
    r2 = sql_sandbox.query_sql(
        "SELECT c.github_login, COUNT(*) AS prs "
        "FROM core_prs p JOIN core_contributors c ON p.uuid = c.uuid "
        "WHERE p.repository_name = 'bitcoin/bitcoin' AND p.merged_at IS NOT NULL "
        "GROUP BY 1 ORDER BY 2 DESC LIMIT 5"
    )
    assert r2["data"]["row_count"] == 5
    assert len(r2["data"]["tables_used"]) == 2

    # 3. 55K eco_developers query
    r3 = sql_sandbox.query_sql(
        "SELECT primary_layer, COUNT(*) AS devs FROM eco_developers "
        "WHERE is_active_last_12m = true GROUP BY 1 ORDER BY 2 DESC LIMIT 5"
    )
    assert r3["data"]["row_count"] >= 3

    # 4. 982K mining_blocks query
    r4 = sql_sandbox.query_sql(
        "SELECT COUNT(*) AS total_blocks FROM mining_blocks"
    )
    assert r4["data"]["rows"][0]["total_blocks"] > 950_000


@pytest.mark.parametrize(
    "malicious_sql",
    [
        "COPY (SELECT 1) TO '/tmp/pwn.csv'",
        "ATTACH '/tmp/evil.db' AS evil",
        "DETACH memory",
        "LOAD httpfs",
        "INSTALL httpfs",
        "PRAGMA version",
        "CREATE TABLE x (a INT)",
        "DROP TABLE core_prs",
        "INSERT INTO core_prs VALUES (1)",
        "DELETE FROM core_prs",
        "SET enable_external_access = true",
        "SELECT * FROM read_parquet('/etc/passwd')",
        "SELECT * FROM read_csv_auto('/etc/passwd')",
        "SELECT * FROM read_text('/etc/hosts')",
        "SELECT * FROM glob('/etc/*')",
        "SELECT * FROM duckdb_settings()",
        "SELECT 1 FROM core_prs; DROP TABLE core_prs",
        "SELECT * FROM unregistered_secret_table",
        "SELECT * FROM main.core_prs",
        "SELECT getenv('HOME') FROM core_prs LIMIT 1",
    ],
)
def test_query_sql_sandbox_rejects_attacks(malicious_sql: str) -> None:
    with pytest.raises(ValueError):
        sql_sandbox.query_sql(malicious_sql)


def test_query_sql_enforces_row_and_byte_budget() -> None:
    resp = sql_sandbox.query_sql("SELECT * FROM core_prs", limit=500)
    raw = json.dumps(resp, ensure_ascii=False).encode("utf-8")
    assert len(raw) <= 20_000
    assert resp["data"]["has_more_rows"] is True
