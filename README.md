<!-- mcp-name: io.github.bitcoindatalabs/bitcoindatalabs-mcp -->

# Bitcoin Data Labs MCP (`bitcoindatalabs-mcp`)

[![PyPI](https://img.shields.io/pypi/v/bitcoindatalabs-mcp.svg)](https://pypi.org/project/bitcoindatalabs-mcp/)
[![License: MIT](https://img.shields.io/badge/Code-MIT-green.svg)](LICENSE)
[![Data: CC BY 4.0](https://img.shields.io/badge/Data-CC%20BY%204.0-orange.svg)](https://github.com/bitcoindatalabs/mcp-data)
[![Remote MCP](https://img.shields.io/badge/Remote%20MCP-mcp.bitcoindatalabs.org-f7931a.svg)](https://bitcoindatalabs.org/mcp/)

**The comprehensive, open-data Model Context Protocol (MCP) server for Bitcoin, Lightning Network, Layer 2s, Mining Pools, and Bitcoin Open-Source Engineering.**

Built by [Bitcoin Data Labs](https://bitcoindatalabs.org) (501(c)(3) nonprofit). Every tool response carries built-in provenance (`data_through`, `published_at`, `definition`, `dashboard_url`, `fact_url`, and quote-ready attribution `"Source: Bitcoin Data Labs (bitcoindatalabs.org)"`) backed by SHA-256-verified publish-time facts in [`bitcoindatalabs/mcp-data`](https://github.com/bitcoindatalabs/mcp-data).

---

## Quick Connect (2 Ways — Both Free, Zero Auth)

### 1. Remote MCP — Zero Install (Recommended for Journalists, Analysts, Claude.ai, ChatGPT & Desktop Connectors)

Paste one URL into your AI client's Remote MCP / Connector settings:

```text
https://mcp.bitcoindatalabs.org/mcp
```

### 2. Local `uvx` (Recommended for Developers, Claude Code, Cursor, Antigravity & Offline Caching)

```json
{
  "mcpServers": {
    "bitcoindatalabs-mcp": {
      "command": "uvx",
      "args": ["bitcoindatalabs-mcp@latest"]
    }
  }
}
```

Or via Claude Code CLI:

```bash
claude mcp add --transport http bitcoindatalabs https://mcp.bitcoindatalabs.org/mcp
# or local stdio:
claude mcp add bitcoindatalabs -- uvx bitcoindatalabs-mcp@latest
```

---

## 13 Persona-Driven Tools (Identical on Remote HTTP & Local `uvx`)

| Tool | What It Answers |
|---|---|
| `search_catalog` | Discover all 18 metrics, 12 leaderboards, 5 report series, 7 research studies, freshness dates, and explicit out-of-scope boundaries |
| `get_metric` | Verified time-series & structural metrics: Core PR merges (with exact YTD vs. prior-year same-date parity), time-to-merge, commits, active reviewers, open backlog, bus factor, sponsored vs. independent share, aggregate geography (`k >= 5`), Core vs. Knots, releases, daily LN capacity/deltas, weekly LN flows, 2009–2026 mining HHI (`0–10,000`), Liquid reserves & peg-out delays, ecosystem migrations & monthly activity |
| `get_leaderboard` | Ranked leaderboards (bots & merge commits explicitly separated): Core top authors (commits & PRs), human reviewers, maintainers, LN PlebRank, LN capacity (entities & nodes), weekly LN movers, mining pools (`1d`/`7d`/`30d`/`90d`/`2026_ytd`/`2025`/`all_time` with 95% sampling noise), 1,009 ecosystem repos, 29+ OSS apps, developer sponsors, and top multi-repo ecosystem developers |
| `get_report` | Full recurring publication archive: **This Week in Bitcoin** (`twib`, 30+ weeks), **State of Bitcoin Core** (`core_monthly`, PDF links), **Weekly Lightning Report** (`ln_weekly`, 13+ weeks + PDFs), **Monthly Lightning Digest** (`ln_monthly`), and **Deep Dives** (`deep_dives`) |
| `search_discussions` | Search 98+ weekly Bitcoin Core Dev IRC meetings (AI-labeled synopses + primary IRC log URLs) and 7d/30d/90d Delving Bitcoin & Bitcoin-Dev Mailing List discussion pulse |
| `lookup_contributor` | Full Bitcoin Core contributor dossier (commits, PRs, reviews, latency, BIPs, funding sponsors, expertise domains, recent yearly output — no emails, no per-person geography) |
| `lookup_ln_nodes` | Look up or side-by-side compare 1–5 public Lightning nodes or multi-node operators (`ACINQ`, `Bitfinex`, `Kraken`, `LNBIG`), with entity totals, spoofable-alias pubkeys, exact shared channels, and operator-disclosed-only client labels |
| `lookup_mining_pool` | Profiles across 167+ Bitcoin mining pools from genesis to tip plus recent unknown mining clusters |
| `lookup_ecosystem_project` | Search 109 curated projects & 1,009 Bitcoin OSS repos for stars, security maturity tier, `SECURITY.md`, issue health, bus factor, and review ratio |
| `get_l2_audit` | Independent cross-chain Liquid Network audit: mainchain BTC reserves vs. L-BTC supply, backing ratio, DynaFed custody, peg-out p50/p95 wait times, halts, block gaps, incidents, and verification boundaries |
| `get_bip_status` | Search all 220 Bitcoin Improvement Proposals by number, keyword, author, theme, or status |
| `lookup_funding` | Query 20+ grant organizations, 277+ sponsored developers, Core commit footprints, and 1-year maintainer funding Sankey |
| `search_research` | Query all 6 Bitcoin Data Labs arXiv `cs.CR` security studies (DOIs, BibTeX, empirical metrics) + Coldcard weak-RNG aggregate forensics |

---


### Local-Only Power Tools (`v1.1` — `uvx` Stdio Only)

When running locally via `uvx bitcoindatalabs-mcp@latest`, two additional sandboxed DuckDB SQL tools are registered alongside the 13 core tools (never hosted on the free Cloudflare Worker):

- **`describe_table(table_name=None)`** — Lists all **14 allowlisted, PII-scrubbed, SHA-256-verified Parquet tables** (~18.4 MB total across `core_prs`, `core_commits`, `core_contributors`, `core_review_metrics`, `core_bips`, `eco_developers`, `eco_repo_health`, `eco_monthly_trends`, `ln_nodes`, `ln_channels`, `ln_ranks`, `mining_blocks`, `l2_liquid_reserves`, `l2_liquid_pegouts`) or returns exact schema, caveats, and 3 sample rows.
- **`query_sql(sql, limit=200)`** — Auto-detects referenced tables, downloads & SHA-256-caches only those Parquets from immutable dated `bitcoindatalabs/mcp-data` Releases, preloads them as `TEMP TABLE`s, locks down DuckDB (`enable_external_access=false`, `autoload_known_extensions=false`, `lock_configuration=true`, 512 MB RAM, 15s timeout), and stamps custom results as non-published BDL analysis.

## Privacy, Integrity & Attribution Guarantees
- **Data License:** CC BY 4.0 — Credit: `Source: Bitcoin Data Labs (bitcoindatalabs.org)`
- **Code License:** MIT
- **Privacy by Design:** Zero raw email addresses; zero per-person developer geography (country/region aggregates `k >= 5` only); per-node Lightning client family shown only when operator-disclosed; AI-summarized TWIB/IRC text explicitly labeled `summary_origin: "ai_summarized"` with primary log links.
- **Explicit Out-of-Scope Boundaries:** Bitcoin Data Labs does **not** publish BTC spot prices, ETF flows, exchange reserves, or private Lightning channel balances.
- **Corrections & Suppression Contact:** `sorukumar@bitcoindatalabs.org`
