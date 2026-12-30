"""Live remote canary: asserts every raw.githubusercontent.com dataset path returns HTTP 200."""

from __future__ import annotations

import re
from pathlib import Path

import httpx
import pytest

from bitcoindatalabs_mcp import queries


def test_remote_all_referenced_paths_return_200() -> None:
    src = Path(queries.__file__).read_text(encoding="utf-8")
    pairs: set[tuple[str, str]] = set()
    for m in re.finditer(r'load_json\(\s*"([^"]+)"\s*,\s*"([^"]+)"', src):
        pairs.add((m.group(1), m.group(2)))
    for m in re.finditer(r'\(\s*"([^"]+)"\s*,\s*"([^"]+)"\s*\)', src):
        if "/" in m.group(2):
            pairs.add((m.group(1), m.group(2)))

    assert len(pairs) >= 30
    failures: list[str] = []
    with httpx.Client(timeout=15.0, follow_redirects=True) as client:
        for repo, path in sorted(pairs):
            if "{" in path:
                continue
            url = f"https://raw.githubusercontent.com/bitcoindatalabs/{repo}/main/{path}"
            resp = client.head(url)
            if resp.status_code != 200:
                failures.append(f"{resp.status_code} {repo}/{path}")
    assert not failures, f"Broken remote dataset paths: {failures}"


def test_remote_core_and_bips_end_to_end(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BDL_FORCE_REMOTE", "1")
    monkeypatch.setenv("BDL_MCP_CACHE_DIR", str(tmp_path))

    core = queries.get_core_dev_health("latest")
    assert core["maintainer_count"] >= 10
    assert len(core["kpis"]) >= 4

    bips = queries.get_bip_status(query="340", limit=10)
    assert bips["total_bips"] >= 200
    assert bips["total_returned"] >= 1
