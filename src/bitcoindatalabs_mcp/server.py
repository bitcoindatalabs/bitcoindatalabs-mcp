"""Bitcoin Data Labs MCP Server (v1.0) — Persona-driven, zero-clone open Bitcoin & Lightning telemetry."""

from __future__ import annotations

import json
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from bitcoindatalabs_mcp import sql_sandbox, tools

READ_ONLY_ANNOTATIONS = ToolAnnotations(
    readOnlyHint=True,
    destructiveHint=False,
    idempotentHint=True,
    openWorldHint=True,
)

mcp = MCPServer(
    name="bitcoindatalabs-mcp",
    title="Bitcoin Data Labs MCP",
    description=(
        "Comprehensive open Bitcoin & Lightning telemetry from Bitcoin Data Labs (501(c)(3)): "
        "Bitcoin Core PRs/commits/reviewers/maintainers, This Week in Bitcoin & IRC meetings, "
        "State of Bitcoin Core monthly reports, Lightning Network nodes/entities/weekly & monthly reports, "
        "Liquid L2 reserve audit, 2009-2026 mining pools & HHI, 1,009 OSS repos & funding, and 6 arXiv cs.CR security studies."
    ),
    instructions=(
        "Bitcoin Data Labs MCP serves verified, publish-time empirical Bitcoin & Lightning facts with built-in provenance.\n"
        "Routing guide:\n"
        "- Call search_catalog() first to discover metric IDs, leaderboard boards, reports, freshness, and explicit out-of-scope boundaries.\n"
        "- For recurring briefings & newsletters, call get_report(report_type='twib'|'core_monthly'|'ln_weekly'|'ln_monthly'|'deep_dives').\n"
        "- For time-series questions ('how many PRs merged in 2026?', 'mining HHI trend', 'LN capacity'), call get_metric(metric_id, start, end, granularity).\n"
        "- For rankings ('biggest contributor', 'top reviewers', 'top LN hubs', 'top mining pools', 'top OSS apps'), call get_leaderboard(board, period).\n"
        "- For custom ad-hoc cross-table analysis (local uvx only): call describe_table() to inspect 14 SHA-256-verified Parquet tables, then run read-only query_sql(sql).\n"
        "- For entity lookups: lookup_contributor(), lookup_ln_nodes(queries=[...]), lookup_mining_pool(), lookup_ecosystem_project(), lookup_funding(), get_l2_audit(), get_bip_status(), search_discussions(), search_research().\n"
        "Integrity rules: ALWAYS cite provenance.citation ('Source: Bitcoin Data Labs (bitcoindatalabs.org)') and provenance.data_through; "
        "respect period_complete and mining sampling-noise caveats; never claim BDL covers BTC spot price, ETF flows, or exchange reserves."
    ),
    website_url="https://bitcoindatalabs.org/mcp/",
)


def _json_str(payload: Any) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False, default=str)


# =============================================================================
# 13 PERSONA-DRIVEN CORE TOOLS
# =============================================================================


@mcp.tool(annotations=READ_ONLY_ANNOTATIONS)
def search_catalog(query: str | None = None, domain: str | None = None) -> dict[str, Any]:
    """List available Bitcoin Data Labs metric IDs, leaderboard boards, recurring reports, research studies, freshness dates, and explicit out-of-scope topics."""
    return tools.search_catalog(query=query, domain=domain)


@mcp.tool(annotations=READ_ONLY_ANNOTATIONS)
def get_metric(
    metric_id: str,
    start: str | None = None,
    end: str | None = None,
    granularity: str = "month",
) -> dict[str, Any]:
    """Get a verified Bitcoin Data Labs time-series or structural metric (e.g., core_prs_merged, core_commits, core_bus_factor, core_sponsorship_share, core_geography_regions, core_releases, ln_network_daily, ln_weekly_flows, mining_hhi, mining_pool_shares, l2_liquid_reserves, l2_liquid_pegout_delay, eco_layer_migrations, eco_monthly_activity)."""
    return tools.get_metric(metric_id=metric_id, start=start, end=end, granularity=granularity)


@mcp.tool(annotations=READ_ONLY_ANNOTATIONS)
def get_leaderboard(
    board: str,
    period: str = "latest",
    filter_by: str | None = None,
    limit: int = 20,
) -> dict[str, Any]:
    """Get ranked leaderboards: core_contributors_commits, core_contributors_prs, core_reviewers, core_maintainers, ln_nodes_plebrank, ln_nodes_capacity, ln_movers_weekly, mining_pools, ecosystem_repos, oss_apps, developer_sponsors, eco_developers_top."""
    return tools.get_leaderboard(board=board, period=period, filter_by=filter_by, limit=limit)


@mcp.tool(annotations=READ_ONLY_ANNOTATIONS)
def get_report(
    report_type: str,
    period: str = "latest",
    section: str = "summary",
) -> dict[str, Any]:
    """Read published Bitcoin Data Labs reports: `twib` (This Week in Bitcoin), `core_monthly` (State of Bitcoin Core), `ln_weekly` (Weekly LN Report), `ln_monthly` (Monthly LN Digest), or `deep_dives`. Pass an invalid period to see the archive index."""
    return tools.get_report(report_type=report_type, period=period, section=section)


@mcp.tool(annotations=READ_ONLY_ANNOTATIONS)
def search_discussions(
    query: str | None = None,
    source: str = "all",
    author: str | None = None,
    bip: str | None = None,
    date_from: str | None = None,
    limit: int = 15,
) -> dict[str, Any]:
    """Search 98+ weekly Bitcoin Core Dev IRC meetings and rolling Delving Bitcoin & Bitcoin-Dev Mailing List discussion pulse (source: all | meetings | delving | mailing_list)."""
    return tools.search_discussions(
        query=query,
        source=source,
        author=author,
        bip=bip,
        date_from=date_from,
        limit=limit,
    )


@mcp.tool(annotations=READ_ONLY_ANNOTATIONS)
def lookup_contributor(name: str) -> dict[str, Any]:
    """Look up a Bitcoin Core contributor's commits, PRs, reviews, review latency, BIPs, funding sponsors, expertise domains, and recent yearly activity."""
    return tools.lookup_contributor(name=name)


@mcp.tool(annotations=READ_ONLY_ANNOTATIONS)
def lookup_ln_nodes(
    queries: list[str],
    include_shared_channels: bool = True,
) -> dict[str, Any]:
    """Look up or side-by-side compare 1 to 5 Lightning Network nodes or multi-node entities (e.g., ['ACINQ', 'Bitfinex']). Groups multi-node operators and reports exact shared channels."""
    return tools.lookup_ln_nodes(queries=queries, include_shared_channels=include_shared_channels)


@mcp.tool(annotations=READ_ONLY_ANNOTATIONS)
def lookup_mining_pool(
    name: str | None = None,
    include_unknown_clusters: bool = False,
) -> dict[str, Any]:
    """Look up profiles, genesis-to-tip block counts, 30-day shares, and recent unknown mining clusters across 167+ Bitcoin mining pools."""
    return tools.lookup_mining_pool(name=name, include_unknown_clusters=include_unknown_clusters)


@mcp.tool(annotations=READ_ONLY_ANNOTATIONS)
def lookup_ecosystem_project(
    query: str | None = None,
    layer: str | None = None,
    security_tier: str | None = None,
    limit: int = 20,
) -> dict[str, Any]:
    """Search 109 curated Bitcoin ecosystem projects and 1,009 OSS repos for stars, security maturity tier, SECURITY.md adoption, issue health, bus factor, and review ratio."""
    return tools.lookup_ecosystem_project(
        query=query,
        layer=layer,
        security_tier=security_tier,
        limit=limit,
    )


@mcp.tool(annotations=READ_ONLY_ANNOTATIONS)
def get_l2_audit(network: str = "liquid", section: str = "summary") -> dict[str, Any]:
    """Audit Bitcoin Layer 2 reserves, backing ratio, peg-out delays/halts, block gaps, federation custody, and verification boundaries (section: summary | scorecard | halts | incidents)."""
    return tools.get_l2_audit(network=network, section=section)


@mcp.tool(annotations=READ_ONLY_ANNOTATIONS)
def get_bip_status(
    query: str | None = None,
    status: str | None = None,
    limit: int = 25,
) -> dict[str, Any]:
    """Search 220 Bitcoin Improvement Proposals (BIPs) by number, title, theme, author, or status (e.g., Deployed, Draft, Final, Closed)."""
    return tools.get_bip_status(query=query, status=status, limit=limit)


@mcp.tool(annotations=READ_ONLY_ANNOTATIONS)
def lookup_funding(
    query: str | None = None,
    sponsor: str | None = None,
    limit: int = 25,
) -> dict[str, Any]:
    """Query 20+ Bitcoin OSS developer funding organizations, 277+ sponsored developers, Core commit footprints, and maintainer funding flows."""
    return tools.lookup_funding(query=query, sponsor=sponsor, limit=limit)


@mcp.tool(annotations=READ_ONLY_ANNOTATIONS)
def search_research(
    query: str | None = None,
    study: str | None = None,
    section: str = "summary",
) -> dict[str, Any]:
    """Search Bitcoin Data Labs' 6 arXiv cs.CR security studies (DOIs, BibTeX, empirical metrics) and Coldcard weak-RNG aggregate forensics."""
    return tools.search_research(query=query, study=study, section=section)




# =============================================================================
# 2 LOCAL-ONLY POWER TOOLS (v1.1 — Python uvx stdio ONLY, NEVER hosted remotely)
# =============================================================================


@mcp.tool(annotations=READ_ONLY_ANNOTATIONS)
def describe_table(table_name: str | None = None) -> dict[str, Any]:
    """[Local uvx only] List all 14 SHA-256-verified Bitcoin Data Labs Parquet tables (core_prs, core_commits, core_contributors, core_review_metrics, core_bips, eco_developers, eco_repo_health, eco_monthly_trends, ln_nodes, ln_channels, ln_ranks, mining_blocks, l2_liquid_reserves, l2_liquid_pegouts) or inspect one table's columns, caveats, and 3 sample rows."""
    return sql_sandbox.describe_table(table_name=table_name)


@mcp.tool(annotations=READ_ONLY_ANNOTATIONS)
def query_sql(sql: str, limit: int = 200) -> dict[str, Any]:
    """[Local uvx only] Execute a sandboxed, read-only DuckDB SELECT/WITH query across allowlisted SHA-256-verified Bitcoin Data Labs Parquet tables. Auto-detects referenced tables (call describe_table() first). Results carry non-published-BDL custom-analysis attribution."""
    return sql_sandbox.query_sql(sql=sql, limit=limit)


# =============================================================================
# MCP RESOURCES
# =============================================================================


@mcp.resource("bdl://overview", mime_type="application/json")
def overview_resource() -> str:
    """Complete Bitcoin Data Labs MCP catalog, freshness dates, and out-of-scope boundaries."""
    return _json_str(tools.search_catalog())


@mcp.resource("bdl://attribution", mime_type="application/json")
def attribution_resource() -> str:
    """Bitcoin Data Labs attribution, ORCID, CC BY 4.0 / MIT licensing, and corrections contact."""
    return _json_str(tools.search_catalog()["data"]["attribution"])


@mcp.resource("bdl://reports/twib/latest", mime_type="application/json")
def twib_latest_resource() -> str:
    """Latest This Week in Bitcoin executive summary."""
    return _json_str(tools.get_report(report_type="twib", period="latest"))


@mcp.resource("bdl://reports/core-monthly/latest", mime_type="application/json")
def core_monthly_latest_resource() -> str:
    """Latest State of Bitcoin Core monthly intelligence report."""
    return _json_str(tools.get_report(report_type="core_monthly", period="latest"))


@mcp.resource("bdl://reports/ln-weekly/latest", mime_type="application/json")
def ln_weekly_latest_resource() -> str:
    """Latest Weekly Lightning Network report."""
    return _json_str(tools.get_report(report_type="ln_weekly", period="latest"))


@mcp.resource("bdl://reports/ln-monthly/latest", mime_type="application/json")
def ln_monthly_latest_resource() -> str:
    """Latest Monthly Lightning Network digest."""
    return _json_str(tools.get_report(report_type="ln_monthly", period="latest"))


@mcp.resource("bdl://lightning/snapshot", mime_type="application/json")
def ln_snapshot_resource() -> str:
    """Latest daily public Lightning Network snapshot with 24h and 7d deltas."""
    return _json_str(tools.get_metric("ln_network_daily"))


@mcp.resource("bdl://l2/liquid", mime_type="application/json")
def l2_liquid_resource() -> str:
    """Latest Liquid Network L2 reserve, peg-out, and custody audit summary."""
    return _json_str(tools.get_l2_audit("liquid", "summary"))


@mcp.resource("bdl://mining/latest", mime_type="application/json")
def mining_latest_resource() -> str:
    """Latest 30-day Bitcoin mining pool shares, HHI (0-10000), and sampling noise."""
    return _json_str(tools.get_leaderboard("mining_pools", period="30d", limit=15))


@mcp.resource("bdl://papers", mime_type="application/json")
def papers_resource() -> str:
    """All 6 Bitcoin Data Labs arXiv cs.CR papers with DOIs and BibTeX."""
    return _json_str(tools.search_research())


# =============================================================================
# PERSONA PROMPTS
# =============================================================================


@mcp.prompt(description="Newsroom weekly briefing combining This Week in Bitcoin, Core IRC meetings, Lightning Weekly Report, and 30d Mining concentration.")
def weekly_newsroom_brief() -> str:
    return (
        "Produce a crisp, publication-ready weekly Bitcoin engineering & network briefing using Bitcoin Data Labs MCP:\n"
        "1. Call get_report(report_type='twib', period='latest') for Bitcoin Core PR velocity, TLDR, and IRC meeting highlights.\n"
        "2. Call get_report(report_type='ln_weekly', period='latest') for Lightning net BTC flow, force-close %, and top movers.\n"
        "3. Call get_leaderboard(board='mining_pools', period='30d', limit=6) for 30-day mining share & HHI (include block count & sampling noise).\n"
        "Cite exact data_through dates, dashboard URLs, 'Source: Bitcoin Data Labs (bitcoindatalabs.org)', and label any AI-summarized TWIB/IRC text."
    )


@mcp.prompt(description="Fact-check a Bitcoin protocol, developer, Lightning, Liquid, or mining claim with primary BDL provenance.")
def fact_check_bitcoin_claim(claim: str) -> str:
    return (
        f"Fact-check this claim using Bitcoin Data Labs MCP: {claim!r}\n"
        "1. Call search_catalog() first — if the claim involves BTC price, ETFs, or exchange balances, explicitly state BDL does not cover it.\n"
        "2. Query the exact metric/leaderboard/lookup tool. Watch for partial-year YTD comparisons (period_complete), short-window mining variance, and multi-node LN entities.\n"
        "3. Deliver Verdict (Supported / Partially Supported / Misleading / Out of Scope), exact numbers, date cutoff, caveats, and dashboard verification link."
    )


@mcp.prompt(description="Build a verified contributor dossier for a Bitcoin Core developer (commits, PRs, reviews, BIPs, funding, discussions).")
def contributor_dossier(developer_name: str) -> str:
    return (
        f"Compile a factual profile for {developer_name} using Bitcoin Data Labs MCP:\n"
        f"1. Call lookup_contributor(name={developer_name!r}) and lookup_funding(query={developer_name!r}).\n"
        f"2. Call search_discussions(author={developer_name!r}, limit=10) for recent IRC meeting and Delving participation.\n"
        "Summarize career & recent-year contributions clearly, noting bots/merge commits are separated and citing Bitcoin Data Labs."
    )


@mcp.prompt(description="Benchmark and compare 2-5 Lightning Network operators across capacity, PlebRank, fees, multi-node entities, and shared channels.")
def lightning_operator_benchmark(operators: str = "ACINQ, Bitfinex") -> str:
    items = [x.strip() for x in operators.split(",") if x.strip()]
    return (
        f"Benchmark Lightning operators {items} using Bitcoin Data Labs MCP:\n"
        f"1. Call lookup_ln_nodes(queries={items!r}, include_shared_channels=True).\n"
        "2. Call get_metric(metric_id='ln_network_daily') for network-wide share context.\n"
        "Compare entity-level totals (noting multi-node fleets and pub_keys), median routing fees, centrality ranks, and direct shared channels."
    )


@mcp.prompt(description="Audit Liquid Network L2 reserves, peg-out reliability, halts, and federation custody boundaries.")
def l2_reserve_audit() -> str:
    return (
        "Produce an independent Liquid Network L2 audit brief using Bitcoin Data Labs MCP:\n"
        "1. Call get_l2_audit(network='liquid', section='summary') and get_l2_audit(network='liquid', section='halts').\n"
        "2. Call get_metric(metric_id='l2_liquid_reserves', granularity='month') for historical backing ratios.\n"
        "Report exact reserve BTC, L-BTC supply, cutoff height, peg-out p50/p95 wait times, longest halts, and explicit verification boundaries (never summarize as a naive boolean)."
    )


@mcp.prompt(description="Synthesize all 6 Bitcoin Data Labs arXiv cs.CR security studies with DOIs and BibTeX.")
def bitcoin_security_research_brief() -> str:
    return (
        "Produce an empirical policy & security brief across all 6 Bitcoin Data Labs arXiv cs.CR studies:\n"
        "1. Call search_research() for all 6 DOIs, findings, and BibTeX.\n"
        "2. Drill into relevant studies via search_research(study='<id>', section='summary').\n"
        "Cite exact arXiv DOIs, data cutoffs, and explainer URLs."
    )


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
