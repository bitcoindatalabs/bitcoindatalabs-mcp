/**
 * Exact MCP tool, resource, and prompt definitions for bitcoindatalabs-mcp v1.0.
 * Zero runtime dependencies -> ~25 KB bundle -> <0.5 ms cold start on Cloudflare Workers Free.
 */

const READ_ONLY = {
  readOnlyHint: true,
  destructiveHint: false,
  idempotentHint: true,
  openWorldHint: true,
};

export const TOOL_DEFS = [
  {
    name: "search_catalog",
    title: "Search BDL Catalog",
    description:
      "List available Bitcoin Data Labs metric IDs, leaderboard boards, recurring reports, research studies, freshness dates, and explicit out-of-scope topics.",
    inputSchema: {
      type: "object",
      properties: {
        query: { type: "string", description: "Optional keyword filter" },
        domain: { type: "string", description: "Optional domain: core_dev | lightning | mining | l2 | ecosystem | funding" },
      },
      additionalProperties: false,
    },
    annotations: READ_ONLY,
  },
  {
    name: "get_metric",
    title: "Get BDL Metric",
    description:
      "Get a verified Bitcoin Data Labs time-series or structural metric (core_prs_merged, core_ttm_p50, core_commits, core_active_reviewers, core_open_backlog, core_bus_factor, core_sponsorship_share, core_geography_regions, core_knots_divergence, core_releases, ln_network_daily, ln_weekly_flows, mining_hhi, mining_pool_shares, l2_liquid_reserves, l2_liquid_pegout_delay, eco_layer_migrations, eco_monthly_activity).",
    inputSchema: {
      type: "object",
      required: ["metric_id"],
      properties: {
        metric_id: { type: "string", description: "Metric ID from search_catalog" },
        start: { type: "string", description: "Inclusive start period (e.g. '2025-01' or '2020')" },
        end: { type: "string", description: "Inclusive end period (e.g. '2026-12')" },
        granularity: { type: "string", description: "Granularity: month | year | week | day" },
      },
      additionalProperties: false,
    },
    annotations: READ_ONLY,
  },
  {
    name: "get_leaderboard",
    title: "Get BDL Leaderboard",
    description:
      "Get ranked leaderboards: core_contributors_commits, core_contributors_prs, core_reviewers, core_maintainers, ln_nodes_plebrank, ln_nodes_capacity, ln_movers_weekly, mining_pools, ecosystem_repos, oss_apps, developer_sponsors, eco_developers_top.",
    inputSchema: {
      type: "object",
      required: ["board"],
      properties: {
        board: { type: "string", description: "Leaderboard ID from search_catalog" },
        period: { type: "string", description: "Period (e.g. 'latest', '2026_ytd', '2025', 'all_time', '30d', '7d', 'entities', 'active')" },
        filter_by: { type: "string", description: "Optional substring filter across rows" },
        limit: { type: "integer", minimum: 1, maximum: 50, description: "Max rows (default 20)" },
      },
      additionalProperties: false,
    },
    annotations: READ_ONLY,
  },
  {
    name: "get_report",
    title: "Get BDL Report",
    description:
      "Read published Bitcoin Data Labs reports: twib (This Week in Bitcoin), core_monthly (State of Bitcoin Core), ln_weekly (Weekly LN Report), ln_monthly (Monthly LN Digest), or deep_dives. Pass an invalid period to list available archive periods.",
    inputSchema: {
      type: "object",
      required: ["report_type"],
      properties: {
        report_type: { type: "string", description: "twib | core_monthly | ln_weekly | ln_monthly | deep_dives" },
        period: { type: "string", description: "'latest' or period ID (e.g. '2026-12-27', '2026-11')" },
        section: { type: "string", description: "summary | all | shipped" },
      },
      additionalProperties: false,
    },
    annotations: READ_ONLY,
  },
  {
    name: "search_discussions",
    title: "Search Core Meetings & Discussions",
    description:
      "Search 98+ weekly Bitcoin Core Dev IRC meetings and rolling Delving Bitcoin & Bitcoin-Dev Mailing List discussion pulse.",
    inputSchema: {
      type: "object",
      properties: {
        query: { type: "string", description: "Keyword search across topics, decisions, and thread subjects" },
        source: { type: "string", description: "all | meetings | delving | mailing_list" },
        author: { type: "string", description: "Participant or thread author substring" },
        bip: { type: "string", description: "BIP number filter (e.g. '362' or '119')" },
        date_from: { type: "string", description: "Earliest meeting date YYYY-MM-DD" },
        limit: { type: "integer", minimum: 1, maximum: 30, description: "Max items per section (default 15)" },
      },
      additionalProperties: false,
    },
    annotations: READ_ONLY,
  },
  {
    name: "lookup_contributor",
    title: "Lookup Core Contributor",
    description:
      "Look up a Bitcoin Core contributor's commits, PRs, reviews, review latency, BIPs, funding sponsors, expertise domains, and recent yearly activity.",
    inputSchema: {
      type: "object",
      required: ["name"],
      properties: {
        name: { type: "string", description: "Contributor display name or GitHub username (e.g. 'Pieter Wuille', 'sipa')" },
      },
      additionalProperties: false,
    },
    annotations: READ_ONLY,
  },
  {
    name: "lookup_ln_nodes",
    title: "Lookup or Compare LN Nodes",
    description:
      "Look up or side-by-side compare 1 to 5 public Lightning Network nodes or multi-node entities (e.g. ['ACINQ', 'Bitfinex']). Groups multi-node operators and reports exact shared channels.",
    inputSchema: {
      type: "object",
      required: ["queries"],
      properties: {
        queries: {
          type: "array",
          items: { type: "string" },
          minItems: 1,
          maxItems: 5,
          description: "1 to 5 node aliases, entity names, or pubkey prefixes",
        },
        include_shared_channels: { type: "boolean", description: "Compute shared channels between compared nodes/entities (default true)" },
      },
      additionalProperties: false,
    },
    annotations: READ_ONLY,
  },
  {
    name: "lookup_mining_pool",
    title: "Lookup Mining Pool",
    description:
      "Look up profiles, genesis-to-tip block counts, 30-day shares, and recent unknown mining clusters across 167+ Bitcoin mining pools.",
    inputSchema: {
      type: "object",
      properties: {
        name: { type: "string", description: "Pool name or slug substring (e.g. 'Foundry', 'AntPool', 'Ocean')" },
        include_unknown_clusters: { type: "boolean", description: "Include recent unattributed mining cluster summary" },
      },
      additionalProperties: false,
    },
    annotations: READ_ONLY,
  },
  {
    name: "lookup_ecosystem_project",
    title: "Lookup Bitcoin OSS Project/Repo",
    description:
      "Search 109 curated Bitcoin ecosystem projects and 1,009 OSS repos for stars, security maturity tier, SECURITY.md adoption, issue health, bus factor, and review ratio.",
    inputSchema: {
      type: "object",
      properties: {
        query: { type: "string", description: "Project or repository substring (e.g. 'sparrow', 'lnd', 'cashu')" },
        layer: { type: "string", description: "Stack layer filter (e.g. 'Lightning Network', 'Wallets')" },
        security_tier: { type: "string", description: "Security maturity tier: high | medium | low" },
        limit: { type: "integer", minimum: 1, maximum: 30, description: "Max matches (default 20)" },
      },
      additionalProperties: false,
    },
    annotations: READ_ONLY,
  },
  {
    name: "get_l2_audit",
    title: "Get L2 Reserve Audit",
    description:
      "Audit Bitcoin Layer 2 reserves, backing ratio, peg-out delays/halts, block gaps, federation custody, and verification boundaries (currently Liquid Network).",
    inputSchema: {
      type: "object",
      properties: {
        network: { type: "string", description: "L2 network (default 'liquid')" },
        section: { type: "string", description: "summary | scorecard | halts | incidents" },
      },
      additionalProperties: false,
    },
    annotations: READ_ONLY,
  },
  {
    name: "get_bip_status",
    title: "Search BIPs",
    description: "Search 220 Bitcoin Improvement Proposals (BIPs) by number, title, theme, author, or status.",
    inputSchema: {
      type: "object",
      properties: {
        query: { type: "string", description: "BIP number, keyword, author, or theme" },
        status: { type: "string", description: "Status filter (e.g. 'Deployed', 'Draft', 'Final', 'Closed')" },
        limit: { type: "integer", minimum: 1, maximum: 100, description: "Max BIPs (default 25)" },
      },
      additionalProperties: false,
    },
    annotations: READ_ONLY,
  },
  {
    name: "lookup_funding",
    title: "Lookup Developer Funding",
    description:
      "Query 20+ Bitcoin OSS developer funding organizations, 277+ sponsored developers, Core commit footprints, and maintainer funding flows.",
    inputSchema: {
      type: "object",
      properties: {
        query: { type: "string", description: "Developer, grant, or keyword filter" },
        sponsor: { type: "string", description: "Sponsor organization filter (e.g. 'Brink', 'OpenSats', 'Spiral')" },
        limit: { type: "integer", minimum: 1, maximum: 60, description: "Max entries (default 25)" },
      },
      additionalProperties: false,
    },
    annotations: READ_ONLY,
  },
  {
    name: "search_research",
    title: "Search BDL Research Studies",
    description:
      "Search Bitcoin Data Labs' 6 arXiv cs.CR security studies (DOIs, BibTeX, empirical metrics) and Coldcard weak-RNG aggregate forensics.",
    inputSchema: {
      type: "object",
      properties: {
        query: { type: "string", description: "Keyword or arXiv ID filter across papers" },
        study: {
          type: "string",
          description:
            "Study ID: ln-client-diversity | ln-upgrade-dynamics | ln-force-close-costs | mempool-policy-adoption | cold-storage-key-rotation | pq-exposure-migration | coldcard-forensics",
        },
        section: { type: "string", description: "Study section (default 'summary')" },
      },
      additionalProperties: false,
    },
    annotations: READ_ONLY,
  },
];

export const RESOURCE_DEFS = [
  { uri: "bdl://overview", name: "overview", description: "Complete BDL catalog, freshness, and out-of-scope boundaries", mimeType: "application/json" },
  { uri: "bdl://attribution", name: "attribution", description: "BDL attribution, ORCID, licensing, and corrections contact", mimeType: "application/json" },
  { uri: "bdl://reports/twib/latest", name: "twib-latest", description: "Latest This Week in Bitcoin report", mimeType: "application/json" },
  { uri: "bdl://reports/core-monthly/latest", name: "core-monthly-latest", description: "Latest State of Bitcoin Core monthly report", mimeType: "application/json" },
  { uri: "bdl://reports/ln-weekly/latest", name: "ln-weekly-latest", description: "Latest Weekly Lightning Network report", mimeType: "application/json" },
  { uri: "bdl://reports/ln-monthly/latest", name: "ln-monthly-latest", description: "Latest Monthly Lightning Network digest", mimeType: "application/json" },
  { uri: "bdl://lightning/snapshot", name: "ln-snapshot", description: "Latest daily public Lightning Network telemetry", mimeType: "application/json" },
  { uri: "bdl://l2/liquid", name: "l2-liquid", description: "Latest Liquid Network L2 reserve and peg-out audit", mimeType: "application/json" },
  { uri: "bdl://mining/latest", name: "mining-latest", description: "Latest 30-day mining pool shares, HHI (0-10000), and sampling noise", mimeType: "application/json" },
  { uri: "bdl://papers", name: "papers", description: "All 6 Bitcoin Data Labs arXiv cs.CR papers with DOIs and BibTeX", mimeType: "application/json" },
];

export const PROMPT_DEFS = [
  {
    name: "weekly_newsroom_brief",
    description: "Newsroom weekly briefing combining This Week in Bitcoin, Core IRC meetings, Lightning Weekly Report, and 30d Mining concentration.",
    arguments: [],
  },
  {
    name: "fact_check_bitcoin_claim",
    description: "Fact-check a Bitcoin protocol, developer, Lightning, Liquid, or mining claim with primary BDL provenance.",
    arguments: [{ name: "claim", description: "Claim to verify", required: true }],
  },
  {
    name: "contributor_dossier",
    description: "Build a verified contributor dossier for a Bitcoin Core developer.",
    arguments: [{ name: "developer_name", description: "Developer name or GitHub handle", required: true }],
  },
  {
    name: "lightning_operator_benchmark",
    description: "Benchmark and compare 2-5 Lightning Network operators across capacity, PlebRank, fees, multi-node entities, and shared channels.",
    arguments: [{ name: "operators", description: "Comma-separated operators (default: ACINQ, Bitfinex)", required: false }],
  },
  {
    name: "l2_reserve_audit",
    description: "Audit Liquid Network L2 reserves, peg-out reliability, halts, and federation custody boundaries.",
    arguments: [],
  },
  {
    name: "bitcoin_security_research_brief",
    description: "Synthesize all 6 Bitcoin Data Labs arXiv cs.CR security studies with DOIs and BibTeX.",
    arguments: [],
  },
];
