/**
 * Fact shard loader for Cloudflare Workers Free:
 *   1. Reads from bundled Static Assets (`env.ASSETS`) when present (0 external I/O, <2ms CPU).
 *   2. Falls back transparently to edge-cached `DATA_FALLBACK_BASE_URL` (bitcoindatalabs/mcp-data on GitHub Raw)
 *      via Cloudflare's edge cache (5-min TTL) so live data updates stay fresh automatically.
 */

export interface FactStoreEnv {
  ASSETS?: Fetcher;
  DATA_FALLBACK_BASE_URL?: string;
}

const DEFAULT_FALLBACK = "https://raw.githubusercontent.com/bitcoindatalabs/mcp-data/main";
const SOFT_BYTE_CAP = 16_000;

export class FactStore {
  private readonly env: FactStoreEnv;
  private readonly reqCache = new Map<string, unknown>();
  private manifestCache: { doc: Record<string, unknown>; stale: boolean } | null = null;

  constructor(env: FactStoreEnv) {
    this.env = env;
  }

  private get fallbackBase(): string {
    return (this.env.DATA_FALLBACK_BASE_URL || DEFAULT_FALLBACK).replace(/\/+$/, "");
  }

  async fetchRaw(relPath: string): Promise<Response> {
    const clean = relPath.replace(/^\/+/, "");
    if (clean.includes("..")) {
      throw new Error(`Invalid shard path: ${relPath}`);
    }

    // 1. Try Workers Static Assets binding first
    if (this.env.ASSETS) {
      try {
        const assetResp = await this.env.ASSETS.fetch(new Request(`https://assets.local/${clean}`));
        if (assetResp.ok) {
          return assetResp;
        }
      } catch {
        // Fall through to edge-cached GitHub Raw fallback
      }
    }

    // 2. Edge-cached fallback to bitcoindatalabs/mcp-data
    const url = `${this.fallbackBase}/${clean}`;
    const resp = await fetch(url, {
      headers: { "User-Agent": "bitcoindatalabs-mcp-worker/1.0" },
      cf: { cacheEverything: true, cacheTtl: 300 },
    } as RequestInit);
    if (!resp.ok) {
      throw new Error(`Failed to fetch ${clean}: HTTP ${resp.status}`);
    }
    return resp;
  }

  async getManifest(): Promise<{ doc: Record<string, unknown>; stale: boolean }> {
    if (this.manifestCache) {
      return this.manifestCache;
    }
    const resp = await this.fetchRaw("manifest.json");
    const doc = (await resp.json()) as Record<string, unknown>;
    this.manifestCache = { doc, stale: false };
    return this.manifestCache;
  }

  async loadFact<T = Record<string, unknown>>(relPath: string): Promise<T> {
    const clean = relPath.replace(/^\/+/, "");
    if (this.reqCache.has(clean)) {
      return this.reqCache.get(clean) as T;
    }
    const resp = await this.fetchRaw(clean);
    const data = (await resp.json()) as T;
    this.reqCache.set(clean, data);
    return data;
  }

  async enrichProvenance(prov: Record<string, unknown> | undefined | null): Promise<Record<string, unknown>> {
    const { doc: manifest } = await this.getManifest();
    const out: Record<string, unknown> = { ...(prov || {}) };
    const pub = String(out.published_at || manifest.published_at || "");
    if (!out.source) out.source = "Bitcoin Data Labs";
    if (!out.citation) out.citation = "Source: Bitcoin Data Labs (bitcoindatalabs.org)";
    out.published_at = pub;

    let isStale = false;
    if (pub) {
      const ts = Date.parse(pub);
      if (!Number.isNaN(ts)) {
        const ageHours = (Date.now() - ts) / 3_600_000;
        if (ageHours > 192) isStale = true;
      }
    }
    out.is_stale = isStale;
    return out;
  }

  async wrap(data: Record<string, unknown>, provenance?: Record<string, unknown> | null): Promise<Record<string, unknown>> {
    const payload: Record<string, unknown> = {
      data,
      provenance: await this.enrichProvenance(provenance),
    };
    return enforceByteBudget(payload, SOFT_BYTE_CAP);
  }
}

export function enforceByteBudget(payload: Record<string, unknown>, maxBytes = SOFT_BYTE_CAP): Record<string, unknown> {
  const enc = new TextEncoder();
  let serialized = JSON.stringify(payload);
  if (enc.encode(serialized).length <= maxBytes) {
    return payload;
  }
  const out = JSON.parse(serialized) as Record<string, unknown>;
  const target = (typeof out.data === "object" && out.data !== null ? out.data : out) as Record<string, unknown>;

  for (let i = 0; i < 6; i++) {
    const listKeys = Object.entries(target)
      .filter(([, v]) => Array.isArray(v) && v.length > 3)
      .map(([k, v]) => [k, (v as unknown[]).length] as const);
    if (listKeys.length === 0) break;
    listKeys.sort((a, b) => b[1] - a[1]);
    const biggestKey = listKeys[0][0];
    const arr = target[biggestKey] as unknown[];
    const newLen = Math.max(3, Math.floor(arr.length / 2));
    target[biggestKey] = arr.slice(0, newLen);
    out.truncated = true;
    out.truncation_note = `Trimmed '${biggestKey}' to ${newLen} items to stay within the ${maxBytes}-byte MCP context budget. Pass narrower date bounds, filters, or a smaller limit for exact slices.`;
    serialized = JSON.stringify(out);
    if (enc.encode(serialized).length <= maxBytes) break;
  }
  return out;
}
