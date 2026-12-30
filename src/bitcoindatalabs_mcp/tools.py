"""Thin, deterministic read/filter/wrap handlers for all 13 Bitcoin Data Labs MCP v1.0 tools.

All aggregation happens once at publish time in bitcoindatalabs/mcp-data.
This module strictly loads, filters, and wraps pre-verified JSON shards so Python (uvx)
and Cloudflare Workers (remote HTTP) stay 100% numerically identical.
"""

from __future__ import annotations

from typing import Any

from bitcoindatalabs_mcp import manifest_client as mc

VALID_METRICS = {
    "core_prs_merged",
    "core_ttm_p50",
    "core_commits",
    "core_active_reviewers",
    "core_open_backlog",
    "core_bus_factor",
    "core_sponsorship_share",
    "core_geography_regions",
    "core_knots_divergence",
    "core_releases",
    "ln_network_daily",
    "ln_weekly_flows",
    "mining_hhi",
    "mining_pool_shares",
    "l2_liquid_reserves",
    "l2_liquid_pegout_delay",
    "eco_layer_migrations",
    "eco_monthly_activity",
}

VALID_BOARDS = {
    "core_contributors_commits",
    "core_contributors_prs",
    "core_reviewers",
    "core_maintainers",
    "ln_nodes_plebrank",
    "ln_nodes_capacity",
    "ln_movers_weekly",
    "mining_pools",
    "ecosystem_repos",
    "oss_apps",
    "developer_sponsors",
    "eco_developers_top",
}

VALID_REPORTS = {"twib", "core_monthly", "ln_weekly", "ln_monthly", "deep_dives"}

VALID_STUDIES = {
    "ln-client-diversity",
    "ln-upgrade-dynamics",
    "ln-force-close-costs",
    "mempool-policy-adoption",
    "cold-storage-key-rotation",
    "pq-exposure-migration",
    "coldcard-forensics",
}


def _wrap(data: dict[str, Any], provenance: dict[str, Any] | None) -> dict[str, Any]:
    return mc.enforce_byte_budget({
        "data": data,
        "provenance": mc.enrich_provenance(provenance),
    })


def search_catalog(query: str | None = None, domain: str | None = None) -> dict[str, Any]:
    """Discover available Bitcoin Data Labs metrics, leaderboards, reports, studies, freshness, and out-of-scope boundaries."""
    cat = mc.load_fact("facts/catalog.json")
    q = query.strip().lower() if query else None
    dom = domain.strip().lower() if domain else None

    metrics = cat.get("metrics") or []
    boards = cat.get("leaderboards") or []
    if dom:
        metrics = [m for m in metrics if dom in str(m.get("domain", "")).lower()]
        boards = [b for b in boards if dom in str(b.get("domain", "")).lower()]
    if q:
        metrics = [m for m in metrics if q in f"{m.get('id')} {m.get('title')} {m.get('domain')}".lower()]
        boards = [b for b in boards if q in f"{b.get('id')} {b.get('title')} {b.get('domain')}".lower()]

    return _wrap(
        {
            "schema_version": cat.get("schema_version"),
            "data_through_by_domain": cat.get("data_through_by_domain"),
            "metrics": metrics,
            "leaderboards": boards,
            "reports": cat.get("reports"),
            "research_studies": cat.get("research_studies"),
            "out_of_scope": cat.get("out_of_scope"),
            "out_of_scope_guidance": cat.get("out_of_scope_guidance"),
            "attribution": cat.get("attribution"),
        },
        {
            "data_through": max((cat.get("data_through_by_domain") or {}).values(), default=""),
            "published_at": cat.get("published_at"),
            "definition": "Complete catalog of Bitcoin Data Labs empirical telemetry, recurring reports, research studies, and explicit out-of-scope topics.",
            "dashboard_url": "https://bitcoindatalabs.org/mcp/",
            "fact_url": "https://mcp.bitcoindatalabs.org/facts/catalog.json",
        },
    )


def get_metric(
    metric_id: str,
    start: str | None = None,
    end: str | None = None,
    granularity: str = "month",
) -> dict[str, Any]:
    """Query any Bitcoin Data Labs time-series or structural metric (Core PRs, commits, bus factor, LN capacity/flows, mining HHI, Liquid reserves, ecosystem trends)."""
    mid = metric_id.strip().lower()
    if mid not in VALID_METRICS:
        return _wrap(
            {"error": f"Unknown metric_id: {metric_id!r}", "valid_metric_ids": sorted(VALID_METRICS)},
            {"definition": "Invalid metric_id requested.", "dashboard_url": "https://bitcoindatalabs.org/mcp/"},
        )

    doc = mc.load_fact(f"facts/metrics/{mid}.json")
    gran = granularity.strip().lower()
    series_key = None
    if gran in ("year", "yearly") and "yearly" in doc:
        series_key = "yearly"
    elif gran in ("day", "daily") and ("daily_recent_90d" in doc or "daily_breakdown" in doc):
        series_key = "daily_recent_90d" if "daily_recent_90d" in doc else "daily_breakdown"
    elif gran in ("week", "weekly") and "weekly" in doc:
        series_key = "weekly"
    elif "monthly" in doc:
        series_key = "monthly"
    elif "yearly" in doc:
        series_key = "yearly"
    elif "weekly" in doc:
        series_key = "weekly"

    out_data: dict[str, Any] = {
        "metric_id": doc.get("metric_id"),
        "title": doc.get("title"),
        "unit": doc.get("unit"),
    }
    for passthrough in (
        "latest", "latest_30d", "ytd_comparison", "headline", "tip_height",
        "as_of", "date_range", "classified_node_types", "featured_node",
        "recent_spotlights", "latest_close_types", "rolling_windows",
        "regions", "countries", "coverage", "metadata", "hygiene",
        "divergence", "overlap", "total_releases", "recent_releases",
        "tracking_issues", "vital_signs", "yearly_layer_totals", "top_flows",
    ):
        if passthrough in doc and doc[passthrough] is not None:
            out_data[passthrough] = doc[passthrough]

    if series_key and isinstance(doc.get(series_key), list):
        series = doc[series_key]
        if start:
            s_val = start.strip()
            series = [r for r in series if str(r.get("period") or r.get("date") or "") >= s_val]
        if end:
            e_val = end.strip()
            series = [r for r in series if str(r.get("period") or r.get("date") or "") <= e_val]
        if not start and not end and len(series) > 36:
            out_data["total_periods_available"] = len(series)
            series = series[-36:]
        out_data["granularity"] = series_key
        out_data["series"] = series

    return _wrap(out_data, doc.get("provenance"))


def get_leaderboard(
    board: str,
    period: str = "latest",
    filter_by: str | None = None,
    limit: int = 20,
) -> dict[str, Any]:
    """Query ranked leaderboards across Bitcoin Core contributors/PRs/reviewers/maintainers, LN nodes/entities/movers, mining pools, ecosystem repos, OSS apps, sponsors, and multi-repo devs."""
    bid = board.strip().lower()
    if bid not in VALID_BOARDS:
        return _wrap(
            {"error": f"Unknown board: {board!r}", "valid_boards": sorted(VALID_BOARDS)},
            {"definition": "Invalid leaderboard requested.", "dashboard_url": "https://bitcoindatalabs.org/mcp/"},
        )

    doc = mc.load_fact(f"facts/leaderboards/{bid}.json")
    periods_map = doc.get("periods") or {}
    req_period = period.strip().lower() if period else "latest"
    if req_period == "latest" or req_period == "":
        chosen_period = doc.get("default_period") or next(iter(periods_map.keys()))
    elif req_period in periods_map:
        chosen_period = req_period
    else:
        return _wrap(
            {
                "error": f"Unknown period {period!r} for board {bid!r}",
                "available_periods": doc.get("available_periods") or list(periods_map.keys()),
            },
            doc.get("provenance"),
        )

    rows = list(periods_map.get(chosen_period) or [])
    if filter_by:
        needle = filter_by.strip().lower()
        rows = [r for r in rows if needle in str(r).lower()]

    lim = max(1, min(int(limit), 50))
    out_data: dict[str, Any] = {
        "board": bid,
        "title": doc.get("title"),
        "period": chosen_period,
        "available_periods": doc.get("available_periods") or list(periods_map.keys()),
        "total_matched": len(rows),
        "rows": rows[:lim],
    }
    if "summary" in doc:
        out_data["summary"] = doc["summary"]
    if "tip_height" in doc:
        out_data["tip_height"] = doc["tip_height"]
    if "week_label" in doc:
        out_data["week_label"] = doc["week_label"]
    if "window_metadata" in doc and chosen_period in doc["window_metadata"]:
        out_data["window_metadata"] = doc["window_metadata"][chosen_period]

    return _wrap(out_data, doc.get("provenance"))


def get_report(
    report_type: str,
    period: str = "latest",
    section: str = "summary",
) -> dict[str, Any]:
    """Read recurring Bitcoin Data Labs reports: `twib` (This Week in Bitcoin), `core_monthly` (State of Bitcoin Core), `ln_weekly` (Weekly LN Report), `ln_monthly` (Monthly LN Digest), or `deep_dives`."""
    rtype = report_type.strip().lower()
    idx_doc = mc.load_fact("facts/reports/index.json")
    rtypes = idx_doc.get("report_types") or {}
    if rtype not in VALID_REPORTS or rtype not in rtypes:
        return _wrap(
            {"error": f"Unknown report_type: {report_type!r}", "valid_report_types": sorted(VALID_REPORTS)},
            {"definition": "Invalid report_type requested.", "dashboard_url": "https://bitcoindatalabs.org/mcp/"},
        )

    if rtype == "deep_dives":
        dd = mc.load_fact("facts/reports/deep_dives.json")
        analyses = dd.get("analyses") or []
        if period and period.strip().lower() != "latest":
            needle = period.strip().lower()
            analyses = [a for a in analyses if needle in f"{a.get('slug')} {a.get('title')} {a.get('summary')}".lower()]
        return _wrap({"report_type": "deep_dives", "count": len(analyses), "analyses": analyses}, dd.get("provenance"))

    meta = rtypes[rtype]
    entries = meta.get("periods") or []
    req = period.strip().lower() if period else "latest"
    chosen = entries[0] if (req == "latest" and entries) else next((e for e in entries if str(e.get("period", "")).lower() == req), None)
    if chosen is None:
        return _wrap(
            {
                "error": f"Period {period!r} not found for report_type={rtype!r}",
                "available_periods": [
                    {"period": e.get("period"), "label": e.get("label"), "headline": e.get("headline"), "pdf_url": e.get("pdf_url")}
                    for e in entries[:25]
                ],
            },
            {"definition": f"Available archive periods for {rtype}.", "dashboard_url": "https://bitcoindatalabs.org/"},
        )

    doc = mc.load_fact(chosen["path"])
    sec = section.strip().lower() if section else "summary"
    if sec == "all":
        data = {k: v for k, v in doc.items() if k != "provenance"}
    elif rtype == "twib":
        data = {
            "report_type": "twib",
            "period": doc.get("period"),
            "start_date": doc.get("start_date"),
            "end_date": doc.get("end_date"),
            "stats": doc.get("stats"),
            "previous_stats": doc.get("previous_stats"),
            "headline": doc.get("headline"),
            "bullets": doc.get("bullets"),
            "tldr": doc.get("tldr"),
            "meeting": doc.get("meeting"),
            "shoutouts": doc.get("shoutouts"),
            "merged_highlights": (doc.get("merged_highlights") or [])[:10],
            "discussions": (doc.get("discussions") or [])[:5],
            "recent_periods": [e["period"] for e in entries[:10]],
        }
    elif rtype == "core_monthly":
        data = {
            "report_type": "core_monthly",
            "period": doc.get("period"),
            "label": doc.get("label"),
            "data_through": doc.get("data_through"),
            "pdf_url": doc.get("pdf_url"),
            "headline": doc.get("headline"),
            "kpis": doc.get("kpis"),
            "scorecard": doc.get("scorecard"),
            "shipped": doc.get("shipped") if sec in ("shipped", "all") else {"merged_count": (doc.get("shipped") or {}).get("merged_count"), "domains": (doc.get("shipped") or {}).get("domains")},
            "people": doc.get("people"),
            "roadmap": doc.get("roadmap"),
            "recent_periods": [e["period"] for e in entries[:10]],
        }
    else:
        data = {k: v for k, v in doc.items() if k != "provenance"}
        data["recent_periods"] = [e["period"] for e in entries[:10]]

    return _wrap(data, doc.get("provenance"))


def search_discussions(
    query: str | None = None,
    source: str = "all",
    author: str | None = None,
    bip: str | None = None,
    date_from: str | None = None,
    limit: int = 15,
) -> dict[str, Any]:
    """Search 98+ weekly Bitcoin Core Dev IRC meetings and 7d/30d/90d Delving Bitcoin & Bitcoin-Dev Mailing List discussion pulse."""
    doc = mc.load_fact("facts/lookups/discussions.json")
    lim = max(1, min(int(limit), 30))
    src = source.strip().lower() if source else "all"
    q = query.strip().lower() if query else None
    auth = author.strip().lower() if author else None
    bip_q = bip.strip().lower().replace("bip-", "").replace("bip ", "") if bip else None

    meetings_out = []
    if src in ("all", "meetings", "irc"):
        for m in doc.get("meetings") or []:
            if date_from and str(m.get("date") or "") < date_from.strip():
                continue
            if auth and auth not in " ".join(m.get("key_participants") or []).lower():
                continue
            hay = " ".join([
                str(m.get("date") or ""),
                " ".join(m.get("key_participants") or []),
                " ".join(m.get("topics_discussed") or []),
                " ".join(m.get("decisions_made") or []),
                " ".join(m.get("action_items") or []),
            ]).lower()
            if q and q not in hay:
                continue
            if bip_q and f"bip {bip_q}" not in hay and f"bip-{bip_q}" not in hay and f"bip{bip_q}" not in hay:
                continue
            meetings_out.append(m)

    pulse90 = (doc.get("pulse_windows") or {}).get("90d") or {}
    pulse30 = (doc.get("pulse_windows") or {}).get("30d") or {}
    threads_out = []
    if src in ("all", "delving", "mailing_list", "pulse"):
        for ht in (pulse90.get("hot_threads") or []):
            if src in ("delving", "mailing_list") and src not in str(ht.get("source") or "").lower():
                continue
            if auth and auth not in str(ht.get("author") or "").lower():
                continue
            hay = f"{ht.get('subject')} {ht.get('author')} {ht.get('bips')} {ht.get('source')}".lower()
            if q and q not in hay:
                continue
            if bip_q and bip_q not in hay:
                continue
            threads_out.append(ht)

    return _wrap(
        {
            "total_meetings_archived": doc.get("meeting_count"),
            "matched_meetings_count": len(meetings_out),
            "meetings": meetings_out[:lim],
            "pulse_30d_summary": {
                "total_messages": pulse30.get("total_messages"),
                "total_threads": pulse30.get("total_threads"),
                "unique_voices": pulse30.get("unique_voices"),
                "top_bips": (pulse30.get("top_bips") or [])[:10],
                "themes": (pulse30.get("themes") or [])[:8],
            },
            "matched_hot_threads": threads_out[:lim],
        },
        doc.get("provenance"),
    )


def lookup_contributor(name: str) -> dict[str, Any]:
    """Look up a Bitcoin Core contributor's full profile: commits, PRs, reviews, latency, BIPs, funding, domains, and recent yearly activity (no per-person geography or emails)."""
    q = name.strip().lower()
    if not q:
        return _wrap({"error": "Provide a contributor name or GitHub handle."}, {"definition": "Contributor lookup."})

    idx = mc.load_fact("facts/lookups/contributors_index.json")
    matches = []
    for row in idx.get("rows") or []:
        uid, disp, gh, sh, ac, revs = row
        exact = (disp.lower() == q or gh.lower() == q)
        if exact or q in disp.lower() or q in gh.lower():
            matches.append((0 if exact else 1, -(ac + revs), uid, sh))
    matches.sort()
    top_matches = matches[:5]

    profiles = []
    loaded_shards: dict[str, dict[str, Any]] = {}
    for _, _, uid, sh in top_matches:
        if sh not in loaded_shards:
            shard_doc = mc.load_fact(f"facts/lookups/contributors/{sh}.json")
            loaded_shards[sh] = {item["id"]: item for item in (shard_doc.get("items") or [])}
        prof = loaded_shards[sh].get(uid)
        if prof:
            profiles.append(prof)

    return _wrap(
        {
            "query": name,
            "matched_count": len(matches),
            "profiles": profiles,
        },
        {
            "data_through": idx.get("data_through"),
            "definition": "Public Bitcoin Core contributor metrics resolved across git commits, GitHub PRs, reviews, BIPs, and disclosed grants. Per-person geographic locations and email addresses are intentionally excluded.",
            "dashboard_url": "https://network.bitcoindatalabs.org/directory.html",
            "fact_url": "https://mcp.bitcoindatalabs.org/facts/lookups/contributors_index.json",
        },
    )


def lookup_ln_nodes(
    queries: list[str] | str,
    include_shared_channels: bool = True,
) -> dict[str, Any]:
    """Look up or compare 1 to 5 public Lightning Network nodes/entities by alias, entity name, or pubkey prefix. Groups multi-node operators (e.g. Bitfinex, ACINQ) and reports shared channels."""
    q_list = [queries] if isinstance(queries, str) else list(queries or [])
    q_list = [str(x).strip() for x in q_list if str(x).strip()][:5]
    if not q_list:
        return _wrap({"error": "Provide 1 to 5 Lightning node aliases, entity names, or pubkey prefixes."}, {"definition": "LN node lookup."})

    ent_doc = mc.load_fact("facts/lookups/ln_entities.json")
    idx_doc = mc.load_fact("facts/lookups/ln_nodes_index.json")
    entities = ent_doc.get("entities") or []
    idx_rows = idx_doc.get("rows") or []

    shard_cache: dict[str, dict[str, dict[str, Any]]] = {}

    def _load_full_node(pk16: str, sh: str) -> dict[str, Any] | None:
        if sh not in shard_cache:
            sd = mc.load_fact(f"facts/lookups/ln_nodes/{sh}.json")
            shard_cache[sh] = {item["pub_key"][:16]: item for item in (sd.get("items") or [])}
        return shard_cache[sh].get(pk16)

    resolved_groups: list[dict[str, Any]] = []
    loaded_full_nodes: list[tuple[str, dict[str, Any]]] = []

    for q in q_list:
        ql = q.lower()
        # 1. Check multi-node entity match first (prevents undercounting Bitfinex/ACINQ/Kraken!)
        ent_matches = [
            e for e in entities
            if ql == str(e.get("entity") or "").lower() or ql in str(e.get("entity") or "").lower()
        ]
        # 2. Also find top node candidates by alias / entity / pubkey prefix
        cand_rows = []
        for row in idx_rows:
            pk16, alias, ent, prank, cap_btc, chans, sh = row
            if ql in alias.lower() or ql in ent.lower() or pk16.lower().startswith(ql):
                cand_rows.append(row)
        cand_rows.sort(key=lambda r: (r[3], -r[4]))
        top_cands = cand_rows[:5]

        detailed_nodes = []
        for row in top_cands[:3]:
            full = _load_full_node(row[0], row[6])
            if full:
                loaded_full_nodes.append((q, full))
                node_out = {k: v for k, v in full.items() if k != "peer_links"}
                detailed_nodes.append(node_out)

        resolved_groups.append({
            "query": q,
            "matched_entities": ent_matches[:3],
            "total_node_candidates": len(cand_rows),
            "top_candidates_summary": [
                {"pub_key_prefix": r[0], "alias": r[1], "entity": r[2] or None, "pleb_rank": r[3] if r[3] < 999999 else None, "capacity_btc": r[4], "channels": r[5]}
                for r in top_cands
            ],
            "detailed_nodes": detailed_nodes,
        })

    # Compute exact shared channels between compared query groups
    shared_channels = []
    if include_shared_channels and len(q_list) >= 2:
        # Collect member pubkeys per query (from matched entity nodes + detailed nodes)
        group_pks: list[tuple[str, list[dict[str, Any]]]] = []
        for grp in resolved_groups:
            pks_map: dict[str, dict[str, Any]] = {}
            for em in grp["matched_entities"][:1]:
                for mn in em.get("nodes") or []:
                    pk = mn["pub_key"]
                    sh = pk[2:4].lower()
                    fn = _load_full_node(pk[:16], sh)
                    if fn:
                        pks_map[pk] = fn
            for dn in grp["detailed_nodes"]:
                pk = dn["pub_key"]
                sh = pk[2:4].lower()
                fn = _load_full_node(pk[:16], sh)
                if fn:
                    pks_map[pk] = fn
            group_pks.append((grp["query"], list(pks_map.values())))

        for i in range(len(group_pks)):
            for j in range(i + 1, len(group_pks)):
                q1, nodes1 = group_pks[i]
                q2, nodes2 = group_pks[j]
                pairs = []
                tot_sats = 0
                tot_ch = 0
                for n1 in nodes1:
                    plinks = n1.get("peer_links") or {}
                    for n2 in nodes2:
                        if n1["pub_key"] == n2["pub_key"]:
                            continue
                        link = plinks.get(n2["pub_key"][:16])
                        if link:
                            tot_sats += link[0]
                            tot_ch += link[1]
                            pairs.append({
                                "node1_alias": n1["alias"],
                                "node1_pub_key": n1["pub_key"],
                                "node2_alias": n2["alias"],
                                "node2_pub_key": n2["pub_key"],
                                "channels": link[1],
                                "capacity_btc": round(link[0] / 1e8, 4),
                            })
                shared_channels.append({
                    "between": [q1, q2],
                    "shared_channel_count": tot_ch,
                    "shared_capacity_btc": round(tot_sats / 1e8, 4),
                    "node_pairs": pairs[:10],
                })

    return _wrap(
        {
            "results": resolved_groups,
            "shared_channels": shared_channels if include_shared_channels and len(q_list) >= 2 else None,
        },
        {
            "data_through": idx_doc.get("data_through"),
            "definition": "Active public Lightning Network nodes and multi-node entities. Aliases are self-declared and spoofable — always confirm by pub_key. Per-node client family is reported ONLY when operator-disclosed; aggregate client shares are in search_research(study='ln-client-diversity').",
            "dashboard_url": "https://lightning.bitcoindatalabs.org/node-comparison.html" if len(q_list) > 1 else "https://lightning.bitcoindatalabs.org/node-explorer.html",
            "fact_url": "https://mcp.bitcoindatalabs.org/facts/lookups/ln_entities.json",
            "caveats": [
                "Lightning aliases are free-text and spoofable; always cite pub_key or curated entity grouping.",
                "Multi-node operators (e.g., Bitfinex, ACINQ, LNBIG, Kraken) appear under matched_entities with summed capacity.",
            ],
        },
    )


def lookup_mining_pool(name: str | None = None, include_unknown_clusters: bool = False) -> dict[str, Any]:
    """Look up profiles, genesis-to-tip block counts, 30d share, growth, and unknown mining clusters across 167+ Bitcoin mining pools."""
    doc = mc.load_fact("facts/lookups/mining_pools_index.json")
    pools = doc.get("pools") or []
    if name:
        needle = name.strip().lower()
        pools = [
            p for p in pools
            if needle in str(p.get("name") or "").lower()
            or needle in str(p.get("slug") or "").lower()
        ]
    out: dict[str, Any] = {
        "tip_height": doc.get("tip_height"),
        "matched_count": len(pools),
        "pools": pools[:20],
    }
    if include_unknown_clusters or not name:
        out["unknown_clusters_summary"] = doc.get("unknown_clusters_summary")
    return _wrap(out, doc.get("provenance"))


def lookup_ecosystem_project(
    query: str | None = None,
    layer: str | None = None,
    security_tier: str | None = None,
    limit: int = 20,
) -> dict[str, Any]:
    """Search 109 curated Bitcoin ecosystem projects and 1,009 OSS repositories for stars, security maturity tier, SECURITY.md, issue health, bus factor, and review culture."""
    lim = max(1, min(int(limit), 30))
    proj_doc = mc.load_fact("facts/lookups/eco_projects.json")
    repo_idx = mc.load_fact("facts/lookups/eco_repos_index.json")

    q = query.strip().lower() if query else None
    lay = layer.strip().lower() if layer else None
    tier = security_tier.strip().lower() if security_tier else None

    matched_projects = []
    for p in proj_doc.get("projects") or []:
        if lay and lay not in str(p.get("layer") or "").lower():
            continue
        if q:
            hay = f"{p.get('project')} {p.get('description')} {p.get('github')} {' '.join(p.get('repositories') or [])}".lower()
            if q not in hay:
                continue
        matched_projects.append(p)

    matched_idx = []
    for r in repo_idx.get("rows") or []:
        rn, pn, rlay, stars, sec_score, rtier, sh = r
        if lay and lay not in rlay.lower():
            continue
        if tier and rtier.lower() != tier:
            continue
        if q and q not in f"{rn} {pn} {rlay}".lower():
            continue
        matched_idx.append(r)
    matched_idx.sort(key=lambda r: (-r[4], -r[3], r[0].lower()))

    # Hydrate top matched repos from letter shards
    shard_cache: dict[str, dict[str, dict[str, Any]]] = {}
    detailed_repos = []
    for r in matched_idx[:lim]:
        rn, sh = r[0], r[6]
        if sh not in shard_cache:
            sd = mc.load_fact(f"facts/lookups/eco_repos/{sh}.json")
            shard_cache[sh] = {item["repo"]: item for item in (sd.get("items") or [])}
        full = shard_cache[sh].get(rn)
        if full:
            detailed_repos.append(full)

    return _wrap(
        {
            "summary": proj_doc.get("summary"),
            "matched_project_count": len(matched_projects),
            "projects": matched_projects[:lim],
            "matched_repo_count": len(matched_idx),
            "repositories": detailed_repos,
        },
        proj_doc.get("provenance"),
    )


def get_l2_audit(network: str = "liquid", section: str = "summary") -> dict[str, Any]:
    """Audit Bitcoin Layer 2 / sidechain reserves, backing ratio, peg-out delays & halts, block gaps, federation custody, and incidents (currently Liquid Network)."""
    net = network.strip().lower()
    if net != "liquid":
        return _wrap(
            {"error": f"L2 network {network!r} not yet audited.", "available_networks": ["liquid"]},
            {"definition": "L2 Watch audit catalog.", "dashboard_url": "https://bitcoindatalabs.org/l2-watch/"},
        )
    doc = mc.load_fact("facts/lookups/l2_liquid.json")
    sec = section.strip().lower() if section else "summary"
    if sec == "halts":
        data = {
            "network": "liquid",
            "pegout_halts_total": doc.get("pegout_halts_total"),
            "longest_pegout_halts": doc.get("longest_pegout_halts"),
            "recent_pegout_halts": doc.get("recent_pegout_halts"),
            "verification_boundaries": doc.get("verification_boundaries"),
        }
    elif sec == "incidents":
        data = {
            "network": "liquid",
            "incidents": doc.get("incidents"),
            "block_gaps": doc.get("block_gaps"),
            "verification_boundaries": doc.get("verification_boundaries"),
        }
    elif sec == "scorecard":
        data = {
            "network": "liquid",
            "latest_reserves": doc.get("latest_reserves"),
            "scorecard": doc.get("scorecard"),
            "custody_model": doc.get("custody_model"),
            "verification_boundaries": doc.get("verification_boundaries"),
        }
    else:
        data = {
            "network": "liquid",
            "latest_reserves": doc.get("latest_reserves"),
            "custody_model": doc.get("custody_model"),
            "pegout_halts_total": doc.get("pegout_halts_total"),
            "top_5_longest_halts": (doc.get("longest_pegout_halts") or [])[:5],
            "block_gaps_count": len(doc.get("block_gaps") or []),
            "incidents_count": len(doc.get("incidents") or []),
            "key_scorecard": {
                k: (doc.get("scorecard") or {}).get(k)
                for k in (
                    "reserve_sats", "supply_sats", "backing_ratio", "min_backing_ratio",
                    "days_below_full_backing", "pegout_delay_p50_s", "pegout_delay_p95_s",
                    "longest_redemption_halt_s", "longest_block_gap_s", "emergency_path_spends",
                )
            },
            "verification_boundaries": doc.get("verification_boundaries"),
        }
    return _wrap(data, doc.get("provenance"))


def get_bip_status(
    query: str | None = None,
    status: str | None = None,
    limit: int = 25,
) -> dict[str, Any]:
    """Search Bitcoin Improvement Proposals (BIPs) by number, keyword, author, theme, or status."""
    doc = mc.load_fact("facts/lookups/bips.json")
    lim = max(1, min(int(limit), 100))
    q = query.strip().lower() if query else None
    st = status.strip().lower() if status else None
    matched = []
    for b in doc.get("bips") or []:
        if st and st not in str(b.get("status") or "").lower():
            continue
        if q:
            hay = f"{b.get('bip_id')} bip-{b.get('bip_id')} bip {b.get('bip_id')} {b.get('title')} {b.get('theme')} {b.get('authors')}".lower()
            if q not in hay:
                continue
        matched.append(b)
    return _wrap(
        {
            "total_bips": doc.get("total_bips"),
            "matched_count": len(matched),
            "status_breakdown": doc.get("status_breakdown"),
            "bips": matched[:lim],
        },
        doc.get("provenance"),
    )


def lookup_funding(
    query: str | None = None,
    sponsor: str | None = None,
    limit: int = 25,
) -> dict[str, Any]:
    """Query Bitcoin open-source developer sponsors, funded developers, Core commit footprints, and 1-year maintainer funding Sankey."""
    doc = mc.load_fact("facts/lookups/funding.json")
    lim = max(1, min(int(limit), 60))
    needle = (sponsor or query or "").strip().lower() or None

    sponsors = doc.get("sponsors") or []
    core_focus = doc.get("core_sponsor_focus") or []
    devs = doc.get("sponsored_developers") or []
    if needle:
        sponsors = [s for s in sponsors if needle in f"{s.get('name')} {s.get('id')} {s.get('type')} {s.get('description')}".lower()]
        core_focus = [c for c in core_focus if needle in f"{c.get('name')} {c.get('id')} {c.get('top_devs')}".lower()]
        devs = [d for d in devs if needle in f"{d.get('canonical_name')} {d.get('github')} {d.get('grants')}".lower()]

    return _wrap(
        {
            "last_updated": doc.get("last_updated"),
            "total_sponsors": doc.get("total_sponsors"),
            "total_sponsored_developers": doc.get("total_sponsored_developers"),
            "sponsors": sponsors[:lim],
            "core_sponsor_focus": core_focus[:lim],
            "sponsored_developers": devs[:lim],
            "maintainer_sankey_1yr": doc.get("maintainer_sankey_1yr") if not needle else None,
        },
        doc.get("provenance"),
    )


def search_research(
    query: str | None = None,
    study: str | None = None,
    section: str = "summary",
) -> dict[str, Any]:
    """Query Bitcoin Data Labs' 6 arXiv cs.CR security studies (DOIs, BibTeX, empirical metrics) and Coldcard weak-RNG aggregate forensics."""
    papers_doc = mc.load_fact("facts/research/papers.json")
    if study:
        sid = study.strip().lower()
        if sid not in VALID_STUDIES:
            return _wrap(
                {"error": f"Unknown study: {study!r}", "valid_studies": sorted(VALID_STUDIES)},
                papers_doc.get("provenance"),
            )
        st_doc = mc.load_fact(f"facts/research/studies/{sid}.json")
        sec = section.strip().lower() if section else "summary"
        sections = st_doc.get("sections") or {}
        if sec == "summary":
            out = {
                "study": sid,
                "paper": st_doc.get("paper"),
                "title": st_doc.get("title"),
                "summary": st_doc.get("summary"),
                "available_sections": ["summary"] + sorted(sections.keys()),
            }
        elif sec in sections:
            out = {"study": sid, "paper": st_doc.get("paper"), "section": sec, sec: sections[sec]}
        else:
            out = {
                "error": f"Unknown section {section!r} for study {sid!r}",
                "available_sections": ["summary"] + sorted(sections.keys()),
            }
        return _wrap(out, st_doc.get("provenance"))

    papers = papers_doc.get("papers") or []
    if query:
        q = query.strip().lower()
        papers = [
            p for p in papers
            if q in f"{p.get('id')} {p.get('arxiv')} {p.get('title')} {p.get('finding')}".lower()
        ]
    return _wrap(
        {
            "count": len(papers),
            "available_studies": sorted(VALID_STUDIES),
            "papers": papers,
        },
        papers_doc.get("provenance"),
    )
