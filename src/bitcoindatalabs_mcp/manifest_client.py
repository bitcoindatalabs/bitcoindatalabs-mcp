"""Manifest-driven, SHA-256 content-addressed zero-clone client for bitcoindatalabs/mcp-data."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

DEFAULT_MANIFEST_URL = "https://mcp.bitcoindatalabs.org/manifest.json"
FALLBACK_MANIFEST_URL = "https://raw.githubusercontent.com/bitcoindatalabs/mcp-data/main/manifest.json"
DEFAULT_MANIFEST_TTL_SECONDS = 3600.0
SOFT_RESPONSE_BYTE_CAP = 16_000

_MEM_CACHE: dict[str, Any] = {}
_MANIFEST_MEM: dict[str, Any] = {"url": None, "fetched_at": 0.0, "doc": None, "base_url": None, "stale": False}


def get_manifest_url() -> str:
    return os.environ.get("BDL_MANIFEST_URL", "").strip() or DEFAULT_MANIFEST_URL


def get_cache_dir() -> Path:
    env_dir = os.environ.get("BDL_MCP_CACHE_DIR", "").strip()
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    return Path.home() / ".cache" / "bitcoindatalabs-mcp"


def get_manifest_ttl_seconds() -> float:
    raw = os.environ.get("BDL_MANIFEST_TTL_MINUTES", "60").strip()
    try:
        return max(0.0, float(raw) * 60.0)
    except ValueError:
        return DEFAULT_MANIFEST_TTL_SECONDS


def reset_memory_cache() -> None:
    """Clear in-process caches (primarily for unit tests)."""
    _MEM_CACHE.clear()
    _MANIFEST_MEM.update({"url": None, "fetched_at": 0.0, "doc": None, "base_url": None, "stale": False})


def _local_manifest_path(url: str) -> Path | None:
    if url.startswith("file://"):
        return Path(urlparse(url).path)
    p = Path(url).expanduser()
    if p.is_file():
        return p.resolve()
    if p.is_dir() and (p / "manifest.json").is_file():
        return (p / "manifest.json").resolve()
    return None


def _atomic_write_bytes(target: Path, data: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".tmp_", dir=str(target.parent))
    tmp_path = Path(tmp_name)
    try:
        os.close(fd)
        tmp_path.write_bytes(data)
        os.replace(tmp_path, target)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def _http_get_with_etag(url: str, cache_path: Path) -> tuple[bytes, bool]:
    """Fetch URL with ETag conditional request; returns (bytes, used_stale_fallback)."""
    etag_path = cache_path.with_suffix(cache_path.suffix + ".etag")
    headers = {"User-Agent": "bitcoindatalabs-mcp/1.0"}
    if cache_path.is_file() and etag_path.is_file():
        etag = etag_path.read_text(encoding="utf-8").strip()
        if etag:
            headers["If-None-Match"] = etag
    try:
        with httpx.Client(timeout=20.0, follow_redirects=True) as client:
            resp = client.get(url, headers=headers)
            if resp.status_code == 304 and cache_path.is_file():
                os.utime(cache_path, None)
                return cache_path.read_bytes(), False
            resp.raise_for_status()
            data = resp.content
            _atomic_write_bytes(cache_path, data)
            new_etag = resp.headers.get("etag")
            if new_etag:
                _atomic_write_bytes(etag_path, new_etag.encode("utf-8"))
            return data, False
    except Exception:
        if cache_path.is_file() and cache_path.stat().st_size > 0:
            return cache_path.read_bytes(), True
        raise


def get_manifest() -> tuple[dict[str, Any], str, bool]:
    """Return (manifest_doc, base_url_or_local_root, used_stale_fallback)."""
    url = get_manifest_url()
    now = time.time()
    ttl = get_manifest_ttl_seconds()
    if (
        _MANIFEST_MEM["doc"] is not None
        and _MANIFEST_MEM["url"] == url
        and (now - _MANIFEST_MEM["fetched_at"]) <= ttl
    ):
        return _MANIFEST_MEM["doc"], _MANIFEST_MEM["base_url"], _MANIFEST_MEM["stale"]

    local_mp = _local_manifest_path(url)
    if local_mp is not None:
        doc = json.loads(local_mp.read_text(encoding="utf-8"))
        base = f"file://{local_mp.parent}"
        _MANIFEST_MEM.update({"url": url, "fetched_at": now, "doc": doc, "base_url": base, "stale": False})
        return doc, base, False

    cache_path = get_cache_dir() / "manifest.json"
    candidates = [url]
    if url == DEFAULT_MANIFEST_URL:
        candidates.append(FALLBACK_MANIFEST_URL)

    last_err: Exception | None = None
    for cand in candidates:
        try:
            raw, stale = _http_get_with_etag(cand, cache_path)
            doc = json.loads(raw.decode("utf-8"))
            base = cand.rsplit("/", 1)[0]
            _MANIFEST_MEM.update({"url": url, "fetched_at": now, "doc": doc, "base_url": base, "stale": stale})
            return doc, base, stale
        except Exception as exc:
            last_err = exc

    if cache_path.is_file():
        doc = json.loads(cache_path.read_text(encoding="utf-8"))
        base = doc.get("fallback_base_url") or FALLBACK_MANIFEST_URL.rsplit("/", 1)[0]
        _MANIFEST_MEM.update({"url": url, "fetched_at": now, "doc": doc, "base_url": base, "stale": True})
        return doc, base, True
    raise RuntimeError(f"Failed to fetch Bitcoin Data Labs manifest from {candidates}: {last_err}")


def load_fact(rel_path: str) -> Any:
    """Load a verified JSON shard from manifest.json using content-addressed SHA-256 caching."""
    clean = rel_path.lstrip("/")
    if ".." in Path(clean).parts:
        raise ValueError(f"Invalid shard path: {rel_path!r}")

    manifest, base_url, _ = get_manifest()
    files_map = manifest.get("files") or {}
    meta = files_map.get(clean)
    if meta is None:
        raise FileNotFoundError(f"Shard not registered in manifest.json: {clean}")

    expected_sha = str(meta.get("sha256") or "")
    mem_key = f"{expected_sha}:{clean}"
    if mem_key in _MEM_CACHE:
        return _MEM_CACHE[mem_key]

    if base_url.startswith("file://"):
        local_root = Path(urlparse(base_url).path)
        raw = (local_root / clean).read_bytes()
    else:
        sha_cache = get_cache_dir() / "sha256" / f"{expected_sha}.json"
        if expected_sha and sha_cache.is_file() and sha_cache.stat().st_size > 0:
            raw = sha_cache.read_bytes()
        else:
            urls = [f"{base_url}/{clean}"]
            fb = manifest.get("fallback_base_url")
            if fb and fb != base_url:
                urls.append(f"{fb.rstrip('/')}/{clean}")
            raw = b""
            last_err: Exception | None = None
            with httpx.Client(timeout=25.0, follow_redirects=True) as client:
                for u in urls:
                    try:
                        resp = client.get(u, headers={"User-Agent": "bitcoindatalabs-mcp/1.0"})
                        resp.raise_for_status()
                        raw = resp.content
                        break
                    except Exception as exc:
                        last_err = exc
            if not raw:
                raise RuntimeError(f"Failed to fetch shard {clean}: {last_err}")
            if expected_sha:
                actual_sha = hashlib.sha256(raw).hexdigest()
                if actual_sha != expected_sha:
                    raise ValueError(f"SHA-256 verification failed for {clean}: expected {expected_sha}, got {actual_sha}")
                _atomic_write_bytes(sha_cache, raw)

    parsed = json.loads(raw.decode("utf-8"))
    if len(_MEM_CACHE) > 96:
        _MEM_CACHE.clear()
    _MEM_CACHE[mem_key] = parsed
    return parsed


def enrich_provenance(prov: dict[str, Any] | None, stale_override: bool = False) -> dict[str, Any]:
    """Ensure top-level provenance carries `is_stale` freshness check."""
    manifest, _, manifest_stale = get_manifest()
    out = dict(prov or {})
    pub = str(out.get("published_at") or manifest.get("published_at") or "")
    out.setdefault("source", "Bitcoin Data Labs")
    out.setdefault("citation", "Source: Bitcoin Data Labs (bitcoindatalabs.org)")
    out["published_at"] = pub
    is_stale = bool(stale_override or manifest_stale)
    if pub and not is_stale:
        try:
            pub_dt = datetime.fromisoformat(pub.replace("Z", "+00:00"))
            age_hours = (datetime.now(timezone.utc) - pub_dt).total_seconds() / 3600.0
            if age_hours > 192.0:  # >8 days since publish
                is_stale = True
        except ValueError:
            pass
    out["is_stale"] = is_stale
    return out


def enforce_byte_budget(payload: dict[str, Any], max_bytes: int = SOFT_RESPONSE_BYTE_CAP) -> dict[str, Any]:
    """Trim list payloads gracefully if serialized JSON exceeds the soft byte budget."""
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(encoded) <= max_bytes:
        return payload

    # Shallow-copy and progressively halve the largest list inside payload["data"] (or top-level)
    out = json.loads(encoded.decode("utf-8"))
    target = out.get("data") if isinstance(out.get("data"), dict) else out
    for _ in range(6):
        list_keys = [
            (k, len(v))
            for k, v in target.items()
            if isinstance(v, list) and len(v) > 3
        ]
        if not list_keys:
            break
        biggest_key = max(list_keys, key=lambda kv: kv[1])[0]
        new_len = max(3, len(target[biggest_key]) // 2)
        target[biggest_key] = target[biggest_key][:new_len]
        out["truncated"] = True
        out["truncation_note"] = (
            f"Trimmed '{biggest_key}' to {new_len} items to stay within the {max_bytes}-byte MCP context budget. "
            "Pass narrower date bounds, filters, or a smaller limit for exact slices."
        )
        if len(json.dumps(out, ensure_ascii=False, separators=(",", ":")).encode("utf-8")) <= max_bytes:
            break
    return out


def list_registered_tables() -> dict[str, dict[str, Any]]:
    """Return registered Phase 2 Parquet table metadata from manifest.json."""
    manifest, _, _ = get_manifest()
    tables = manifest.get("tables")
    return dict(tables) if isinstance(tables, dict) else {}


def load_parquet_table_path(table_name: str) -> tuple[Path, dict[str, Any]]:
    """Resolve, download (if remote), SHA-256 verify, and return the local cached Parquet path for a registered table."""
    clean = table_name.strip().lower()
    tables = list_registered_tables()
    if clean not in tables:
        valid = sorted(tables.keys())
        raise ValueError(f"Unknown table '{table_name}'. Registered tables: {valid}")

    meta = tables[clean]
    expected_sha = str(meta.get("sha256") or "")
    filename = str(meta.get("filename") or f"{clean}.parquet")

    # 1. Local built manifest staging shortcut (for offline/CI testing via BDL_MANIFEST_URL=file://...)
    local_mp = _local_manifest_path(get_manifest_url())
    if local_mp is not None:
        staged = local_mp.parent / "parquets_staging" / filename
        if staged.is_file():
            if expected_sha:
                actual = hashlib.sha256(staged.read_bytes()).hexdigest()
                if actual != expected_sha:
                    raise ValueError(f"SHA-256 mismatch on local staged Parquet {staged}")
            return staged, meta

    # 2. Content-addressed SHA-256 disk cache
    cache_root = get_cache_dir() / "sha256"
    cache_root.mkdir(parents=True, exist_ok=True)
    cache_file = cache_root / f"{expected_sha or clean}.parquet"
    if expected_sha and cache_file.is_file():
        return cache_file, meta

    # 3. Stream download from immutable dated GitHub Release URL with SHA-256 verification
    url = str(meta.get("url") or "")
    if not url:
        raise RuntimeError(f"Manifest entry for table '{clean}' has no download URL.")

    h = hashlib.sha256()
    fd, tmp_name = tempfile.mkstemp(prefix=".tmp_pq_", suffix=".parquet", dir=str(cache_root))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as out_f:
            with httpx.Client(timeout=120.0, follow_redirects=True) as client:
                with client.stream("GET", url, headers={"User-Agent": "bitcoindatalabs-mcp/1.1"}) as resp:
                    resp.raise_for_status()
                    for chunk in resp.iter_bytes(chunk_size=1 << 18):
                        if chunk:
                            out_f.write(chunk)
                            h.update(chunk)
        actual_sha = h.hexdigest()
        if expected_sha and actual_sha != expected_sha:
            raise ValueError(f"SHA-256 verification failed for {clean}: expected {expected_sha}, got {actual_sha}")
        os.replace(tmp_path, cache_file)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise

    return cache_file, meta
