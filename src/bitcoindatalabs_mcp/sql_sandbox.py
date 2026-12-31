"""Hardened local-only DuckDB SQL sandbox for bitcoindatalabs-mcp v1.1 (uvx stdio ONLY — never hosted).

Defense-in-depth isolation:
  1. Single read-only SELECT / WITH statement validation + explicit denylist for DDL/DML/IO/PRAGMA/extensions.
  2. Auto-detects referenced tables via DuckDB get_table_names() against the manifest.json allowlist.
  3. Preloads ONLY referenced SHA-256-verified allowlisted Parquet tables into TEMP TABLEs inside an
     in-memory DuckDB connection (threads=2, memory_limit=512MB, temp_directory="").
  4. Executes SET enable_external_access=false, autoload_known_extensions=false,
     autoinstall_known_extensions=false, and lock_configuration=true BEFORE running user SQL.
  5. Enforces a 15-second interrupt watchdog timer, fetchmany(limit + 1), 16 KB byte budget, and
     explicit non-published-BDL custom-analysis attribution.
"""

from __future__ import annotations

import datetime as dt
import decimal
import re
import threading
import time
from typing import Any

import duckdb

from bitcoindatalabs_mcp import manifest_client as mc

MAX_SQL_CHARS = 8_000
MAX_TABLES_PER_QUERY = 6
MAX_ROW_LIMIT = 500
DEFAULT_ROW_LIMIT = 200
QUERY_TIMEOUT_SECONDS = 15.0

CUSTOM_SQL_CITATION = (
    "Custom analysis of Bitcoin Data Labs open data (bitcoindatalabs.org); "
    "not a published Bitcoin Data Labs figure."
)

# Strip single-quoted string literals and SQL comments before lexical checks
_SQL_COMMENT_LINE_RE = re.compile(r"--[^\n]*")
_SQL_COMMENT_BLOCK_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
_SQL_STR_LITERAL_RE = re.compile(r"'(?:''|[^'])*'")

_FORBIDDEN_KEYWORDS_RE = re.compile(
    r"\b("
    r"COPY|ATTACH|DETACH|LOAD|INSTALL|PRAGMA|EXPORT|IMPORT|CALL|"
    r"CREATE|DROP|ALTER|INSERT|UPDATE|DELETE|MERGE|TRUNCATE|REPLACE|"
    r"SET|RESET|USE|EXECUTE|PREPARE|DEALLOCATE|VACUUM|CHECKPOINT|FORCE|"
    r"READ_PARQUET|READ_CSV|READ_CSV_AUTO|READ_JSON|READ_JSON_AUTO|"
    r"READ_NDJSON|READ_NDJSON_AUTO|READ_TEXT|READ_BLOB|PARQUET_SCAN|"
    r"PARQUET_METADATA|PARQUET_SCHEMA|CSV_SCAN|JSON_SCAN|GLOB|"
    r"DUCKDB_SETTINGS|DUCKDB_DATABASES|DUCKDB_EXTENSIONS|CURRENT_SETTING|"
    r"GETENV|SQLITE_SCAN|POSTGRES_SCAN|ICEBERG_SCAN|DELTA_SCAN"
    r")\b",
    re.IGNORECASE,
)


def _strip_literals_and_comments(sql: str) -> str:
    s = _SQL_COMMENT_BLOCK_RE.sub(" ", sql)
    s = _SQL_COMMENT_LINE_RE.sub(" ", s)
    s = _SQL_STR_LITERAL_RE.sub("''", s)
    return s.strip()


def _validate_readonly_sql(sql: str) -> str:
    if not isinstance(sql, str) or not sql.strip():
        raise ValueError("SQL query must be a non-empty string.")
    raw = sql.strip()
    if len(raw) > MAX_SQL_CHARS:
        raise ValueError(f"SQL query exceeds maximum length ({MAX_SQL_CHARS} characters).")

    # Allow a single optional trailing semicolon
    if raw.endswith(";"):
        raw = raw[:-1].rstrip()

    stripped = _strip_literals_and_comments(raw)
    if not stripped:
        raise ValueError("SQL query is empty after removing comments.")
    if ";" in stripped:
        raise ValueError("Multi-statement SQL queries (semicolons) are forbidden in the sandbox.")

    first_tok = stripped.split(None, 1)[0].upper()
    if first_tok not in ("SELECT", "WITH"):
        raise ValueError(f"Only read-only SELECT or WITH queries are permitted (got: {first_tok}).")

    bad = _FORBIDDEN_KEYWORDS_RE.search(stripped)
    if bad:
        raise ValueError(f"Forbidden SQL keyword or function in sandbox: {bad.group(1).upper()}")

    return raw


def _serialize_val(v: Any) -> Any:
    if v is None or isinstance(v, (bool, int, float, str)):
        return v
    if isinstance(v, decimal.Decimal):
        return float(v)
    if isinstance(v, (dt.datetime, dt.date)):
        return v.isoformat()
    if isinstance(v, (bytes, bytearray, memoryview)):
        return bytes(v).hex()
    if isinstance(v, list):
        return [_serialize_val(x) for x in v]
    if isinstance(v, dict):
        return {str(k): _serialize_val(val) for k, val in v.items()}
    return str(v)


def _extract_referenced_tables(sql: str, registered: dict[str, dict[str, Any]]) -> list[str]:
    """Use DuckDB parser to identify all table names referenced in the query and enforce allowlist."""
    parser_con = duckdb.connect(":memory:")
    try:
        parser_con.execute("SET enable_external_access = false")
        parser_con.execute("SET autoload_known_extensions = false")
        parser_con.execute("SET autoinstall_known_extensions = false")
        parser_con.execute("SET lock_configuration = true")
        raw_names = parser_con.get_table_names(sql, qualified=True)
    except Exception as exc:
        raise ValueError(f"Failed to parse SQL query: {exc}") from exc
    finally:
        parser_con.close()

    normalized: list[str] = []
    seen: set[str] = set()
    for name in sorted(raw_names):
        clean = re.split(r"\s+as\s+", name.strip(), maxsplit=1, flags=re.IGNORECASE)[0].strip().strip('"').lower()
        # Reject schema-qualified references like main.foo or system catalogs unless bare allowlisted table
        if "." in clean:
            raise ValueError(f"Schema-qualified table reference '{name}' is not allowed; use bare registered table names.")
        if clean not in registered:
            raise ValueError(
                f"Table '{clean}' is not a registered Bitcoin Data Labs table. "
                f"Call describe_table() to list valid tables: {sorted(registered.keys())}"
            )
        if clean not in seen:
            seen.add(clean)
            normalized.append(clean)

    if len(normalized) > MAX_TABLES_PER_QUERY:
        raise ValueError(f"Query references {len(normalized)} tables (max {MAX_TABLES_PER_QUERY} per query).")
    return normalized


def describe_table(table_name: str | None = None) -> dict[str, Any]:
    """List all registered Parquet tables or inspect one table's schema, row count, caveats, and sample rows."""
    tables = mc.list_registered_tables()
    if not tables:
        return mc.enforce_byte_budget({
            "data": {"error": "No Parquet tables registered in the current manifest.", "tables": []},
            "provenance": mc.enrich_provenance({"definition": "Registered BDL Parquet catalog for local DuckDB SQL."}),
        })

    if not table_name or not table_name.strip():
        summary = [
            {
                "table": tname,
                "domain": meta.get("domain"),
                "rows": meta.get("rows"),
                "size_mb": round(int(meta.get("bytes") or 0) / (1024 * 1024), 2),
                "data_through": meta.get("data_through"),
                "maturity": meta.get("maturity", "production"),
                "release_tag": meta.get("release_tag"),
                "description": meta.get("description"),
            }
            for tname, meta in sorted(tables.items())
        ]
        return mc.enforce_byte_budget({
            "data": {
                "table_count": len(summary),
                "tables": summary,
                "usage_hint": "Call describe_table('core_prs') for full column schema & sample rows, then run query_sql('SELECT ...').",
            },
            "provenance": mc.enrich_provenance({
                "definition": "Local-only DuckDB Parquet warehouse backed by immutable SHA-256-verified Bitcoin Data Labs GitHub Releases.",
                "dashboard_url": "https://bitcoindatalabs.org/mcp/",
            }),
        })

    clean = table_name.strip().lower()
    if clean not in tables:
        return mc.enforce_byte_budget({
            "data": {
                "error": f"Unknown table '{table_name}'.",
                "available_tables": sorted(tables.keys()),
            },
            "provenance": mc.enrich_provenance({"definition": "Table lookup error."}),
        })

    pq_path, meta = mc.load_parquet_table_path(clean)
    con = duckdb.connect(":memory:", config={"threads": 2, "memory_limit": "256MB"})
    try:
        cur = con.execute("SELECT * FROM read_parquet(?) LIMIT 3", [str(pq_path)])
        col_names = [d[0] for d in cur.description]
        sample_rows = [
            {col: _serialize_val(val) for col, val in zip(col_names, row)}
            for row in cur.fetchall()
        ]
    finally:
        con.close()

    return mc.enforce_byte_budget({
        "data": {
            "table": clean,
            "domain": meta.get("domain"),
            "rows": meta.get("rows"),
            "bytes": meta.get("bytes"),
            "data_through": meta.get("data_through"),
            "maturity": meta.get("maturity", "production"),
            "release_tag": meta.get("release_tag"),
            "sha256": meta.get("sha256"),
            "description": meta.get("description"),
            "caveats": meta.get("caveats") or [],
            "columns": meta.get("columns") or [],
            "sample_rows": sample_rows,
        },
        "provenance": mc.enrich_provenance({
            "data_through": meta.get("data_through"),
            "definition": meta.get("description"),
            "dashboard_url": "https://bitcoindatalabs.org/mcp/",
            "fact_url": meta.get("url"),
        }),
    })


def query_sql(sql: str, limit: int = DEFAULT_ROW_LIMIT) -> dict[str, Any]:
    """Execute a read-only DuckDB SQL query against allowlisted, SHA-256-verified Bitcoin Data Labs Parquet tables."""
    clean_sql = _validate_readonly_sql(sql)
    lim = max(1, min(int(limit or DEFAULT_ROW_LIMIT), MAX_ROW_LIMIT))

    tables = mc.list_registered_tables()
    if not tables:
        raise RuntimeError("No Parquet tables are registered in the current manifest.")

    referenced = _extract_referenced_tables(clean_sql, tables)

    # Download & SHA-256 verify referenced tables BEFORE opening the locked sandbox
    resolved: list[tuple[str, str, dict[str, Any]]] = []
    for tname in referenced:
        pq_path, meta = mc.load_parquet_table_path(tname)
        resolved.append((tname, str(pq_path), meta))

    t0 = time.monotonic()
    con = duckdb.connect(
        ":memory:",
        config={
            "threads": 2,
            "memory_limit": "512MB",
            "temp_directory": "",
        },
    )
    timer: threading.Timer | None = None
    try:
        # Step 1: Preload ONLY allowlisted SHA-256-verified Parquets into TEMP TABLEs
        for tname, pq_str, _ in resolved:
            con.execute(f"CREATE TEMP TABLE \"{tname}\" AS SELECT * FROM read_parquet(?)", [pq_str])

        # Step 2: Lock down DuckDB completely BEFORE running any user SQL
        con.execute("SET enable_external_access = false")
        con.execute("SET autoload_known_extensions = false")
        con.execute("SET autoinstall_known_extensions = false")
        con.execute("SET lock_configuration = true")

        # Step 3: Execute user SQL under a hard 15s interrupt watchdog
        timer = threading.Timer(QUERY_TIMEOUT_SECONDS, con.interrupt)
        timer.daemon = True
        timer.start()

        cur = con.execute(clean_sql)
        col_names = [d[0] for d in (cur.description or [])]
        raw_rows = cur.fetchmany(lim + 1)
    except duckdb.InterruptException as exc:
        raise TimeoutError(f"SQL query exceeded the {QUERY_TIMEOUT_SECONDS:.0f}s execution timeout.") from exc
    finally:
        if timer is not None:
            timer.cancel()
        con.close()

    elapsed_ms = round((time.monotonic() - t0) * 1000.0, 1)
    has_more = len(raw_rows) > lim
    rows_out = [
        {col: _serialize_val(val) for col, val in zip(col_names, r)}
        for r in raw_rows[:lim]
    ]

    tables_used = [
        {
            "table": tname,
            "release_tag": meta.get("release_tag"),
            "data_through": meta.get("data_through"),
            "maturity": meta.get("maturity", "production"),
            "sha256_prefix": str(meta.get("sha256") or "")[:12],
        }
        for tname, _, meta in resolved
    ]
    data_through = min((str(m.get("data_through") or "") for _, _, m in resolved if m.get("data_through")), default=None)

    return mc.enforce_byte_budget({
        "data": {
            "columns": col_names,
            "row_count": len(rows_out),
            "has_more_rows": has_more,
            "limit_applied": lim,
            "elapsed_ms": elapsed_ms,
            "tables_used": tables_used,
            "rows": rows_out,
        },
        "provenance": mc.enrich_provenance({
            "source": "Bitcoin Data Labs (Custom Local SQL)",
            "citation": CUSTOM_SQL_CITATION,
            "data_through": data_through,
            "summary_origin": "custom_sql",
            "definition": "Ad-hoc read-only DuckDB query executed locally against allowlisted SHA-256-verified BDL Parquet releases.",
            "dashboard_url": "https://bitcoindatalabs.org/mcp/",
            "caveat": "Custom SQL result computed locally by caller; verify methodology against published BDL dashboards before quoting as an official BDL headline figure.",
        }),
    })
