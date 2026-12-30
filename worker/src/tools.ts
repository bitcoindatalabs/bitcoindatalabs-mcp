/**
 * Thin, deterministic read/filter/wrap handlers for all 13 Bitcoin Data Labs MCP v1.0 tools.
 * Mirrors Python bitcoindatalabs_mcp/tools.py 1-to-1 over the exact same sharded facts in mcp-data.
 */

import type { FactStore } from "./store.js";

type Obj = Record<string, unknown>;

export const VALID_METRICS = new Set([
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
]);

export const VALID_BOARDS = new Set([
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
]);

export const VALID_REPORTS = new Set(["twib", "core_monthly", "ln_weekly", "ln_monthly", "deep_dives"]);

export const VALID_STUDIES = new Set([
  "ln-client-diversity",
  "ln-upgrade-dynamics",
  "ln-force-close-costs",
  "mempool-policy-adoption",
  "cold-storage-key-rotation",
  "pq-exposure-migration",
  "coldcard-forensics",
]);

function clamp(n: number | undefined, lo: number, hi: number, fallback: number): number {
  const v = typeof n === "number" && Number.isFinite(n) ? Math.trunc(n) : fallback;
  return Math.max(lo, Math.min(v, hi));
}

export async function searchCatalog(store: FactStore, args: { query?: string; domain?: string }): Promise<Obj> {
  const cat = await store.loadFact<Obj>("facts/catalog.json");
  const q = args.query?.trim().toLowerCase() || null;
  const dom = args.domain?.trim().toLowerCase() || null;

  let metrics = (cat.metrics as Obj[]) || [];
  let boards = (cat.leaderboards as Obj[]) || [];
  if (dom) {
    metrics = metrics.filter((m) => String(m.domain || "").toLowerCase().includes(dom));
    boards = boards.filter((b) => String(b.domain || "").toLowerCase().includes(dom));
  }
  if (q) {
    metrics = metrics.filter((m) => `${m.id} ${m.title} ${m.domain}`.toLowerCase().includes(q));
    boards = boards.filter((b) => `${b.id} ${b.title} ${b.domain}`.toLowerCase().includes(q));
  }

  const dtMap = (cat.data_through_by_domain as Record<string, string>) || {};
  const maxDt = Object.values(dtMap).sort().at(-1) || "";

  return store.wrap(
    {
      schema_version: cat.schema_version,
      data_through_by_domain: dtMap,
      metrics,
      leaderboards: boards,
      reports: cat.reports,
      research_studies: cat.research_studies,
      out_of_scope: cat.out_of_scope,
      out_of_scope_guidance: cat.out_of_scope_guidance,
      attribution: cat.attribution,
    },
    {
      data_through: maxDt,
      published_at: cat.published_at,
      definition: "Complete catalog of Bitcoin Data Labs empirical telemetry, recurring reports, research studies, and explicit out-of-scope topics.",
      dashboard_url: "https://bitcoindatalabs.org/mcp/",
      fact_url: "https://mcp.bitcoindatalabs.org/facts/catalog.json",
    },
  );
}

export async function getMetric(
  store: FactStore,
  args: { metric_id: string; start?: string; end?: string; granularity?: string },
): Promise<Obj> {
  const mid = (args.metric_id || "").trim().toLowerCase();
  if (!VALID_METRICS.has(mid)) {
    return store.wrap(
      { error: `Unknown metric_id: ${args.metric_id}`, valid_metric_ids: [...VALID_METRICS].sort() },
      { definition: "Invalid metric_id requested.", dashboard_url: "https://bitcoindatalabs.org/mcp/" },
    );
  }

  const doc = await store.loadFact<Obj>(`facts/metrics/${mid}.json`);
  const gran = (args.granularity || "month").trim().toLowerCase();
  let seriesKey: string | null = null;
  if ((gran === "year" || gran === "yearly") && "yearly" in doc) seriesKey = "yearly";
  else if ((gran === "day" || gran === "daily") && ("daily_recent_90d" in doc || "daily_breakdown" in doc)) {
    seriesKey = "daily_recent_90d" in doc ? "daily_recent_90d" : "daily_breakdown";
  } else if ((gran === "week" || gran === "weekly") && "weekly" in doc) seriesKey = "weekly";
  else if ("monthly" in doc) seriesKey = "monthly";
  else if ("yearly" in doc) seriesKey = "yearly";
  else if ("weekly" in doc) seriesKey = "weekly";

  const outData: Obj = {
    metric_id: doc.metric_id,
    title: doc.title,
    unit: doc.unit,
  };
  const passthroughKeys = [
    "latest", "latest_30d", "ytd_comparison", "headline", "tip_height",
    "as_of", "date_range", "classified_node_types", "featured_node",
    "recent_spotlights", "latest_close_types", "rolling_windows",
    "regions", "countries", "coverage", "metadata", "hygiene",
    "divergence", "overlap", "total_releases", "recent_releases",
    "tracking_issues", "vital_signs", "yearly_layer_totals", "top_flows",
  ];
  for (const k of passthroughKeys) {
    if (k in doc && doc[k] !== null && doc[k] !== undefined) outData[k] = doc[k];
  }

  if (seriesKey && Array.isArray(doc[seriesKey])) {
    let series = doc[seriesKey] as Obj[];
    if (args.start) {
      const sVal = args.start.trim();
      series = series.filter((r) => String(r.period || r.date || "") >= sVal);
    }
    if (args.end) {
      const eVal = args.end.trim();
      series = series.filter((r) => String(r.period || r.date || "") <= eVal);
    }
    if (!args.start && !args.end && series.length > 36) {
      outData.total_periods_available = series.length;
      series = series.slice(-36);
    }
    outData.granularity = seriesKey;
    outData.series = series;
  }

  return store.wrap(outData, doc.provenance as Obj);
}

export async function getLeaderboard(
  store: FactStore,
  args: { board: string; period?: string; filter_by?: string; limit?: number },
): Promise<Obj> {
  const bid = (args.board || "").trim().toLowerCase();
  if (!VALID_BOARDS.has(bid)) {
    return store.wrap(
      { error: `Unknown board: ${args.board}`, valid_boards: [...VALID_BOARDS].sort() },
      { definition: "Invalid leaderboard requested.", dashboard_url: "https://bitcoindatalabs.org/mcp/" },
    );
  }

  const doc = await store.loadFact<Obj>(`facts/leaderboards/${bid}.json`);
  const periodsMap = (doc.periods as Record<string, Obj[]>) || {};
  const reqPeriod = (args.period || "latest").trim().toLowerCase();
  let chosen: string;
  if (reqPeriod === "latest" || reqPeriod === "") {
    chosen = String(doc.default_period || Object.keys(periodsMap)[0]);
  } else if (reqPeriod in periodsMap) {
    chosen = reqPeriod;
  } else {
    return store.wrap(
      { error: `Unknown period '${args.period}' for board '${bid}'`, available_periods: doc.available_periods || Object.keys(periodsMap) },
      doc.provenance as Obj,
    );
  }

  let rows = [...(periodsMap[chosen] || [])];
  if (args.filter_by) {
    const needle = args.filter_by.trim().toLowerCase();
    rows = rows.filter((r) => JSON.stringify(r).toLowerCase().includes(needle));
  }
  const lim = clamp(args.limit, 1, 50, 20);
  const outData: Obj = {
    board: bid,
    title: doc.title,
    period: chosen,
    available_periods: doc.available_periods || Object.keys(periodsMap),
    total_matched: rows.length,
    rows: rows.slice(0, lim),
  };
  if ("summary" in doc) outData.summary = doc.summary;
  if ("tip_height" in doc) outData.tip_height = doc.tip_height;
  if ("week_label" in doc) outData.week_label = doc.week_label;
  const wm = doc.window_metadata as Record<string, unknown> | undefined;
  if (wm && chosen in wm) outData.window_metadata = wm[chosen];

  return store.wrap(outData, doc.provenance as Obj);
}

export async function getReport(
  store: FactStore,
  args: { report_type: string; period?: string; section?: string },
): Promise<Obj> {
  const rtype = (args.report_type || "").trim().toLowerCase();
  const idxDoc = await store.loadFact<Obj>("facts/reports/index.json");
  const rtypes = (idxDoc.report_types as Record<string, Obj>) || {};
  if (!VALID_REPORTS.has(rtype) || !(rtype in rtypes)) {
    return store.wrap(
      { error: `Unknown report_type: ${args.report_type}`, valid_report_types: [...VALID_REPORTS].sort() },
      { definition: "Invalid report_type requested.", dashboard_url: "https://bitcoindatalabs.org/mcp/" },
    );
  }

  if (rtype === "deep_dives") {
    const dd = await store.loadFact<Obj>("facts/reports/deep_dives.json");
    let analyses = (dd.analyses as Obj[]) || [];
    const req = (args.period || "latest").trim().toLowerCase();
    if (req && req !== "latest") {
      analyses = analyses.filter((a) => `${a.slug} ${a.title} ${a.summary}`.toLowerCase().includes(req));
    }
    return store.wrap({ report_type: "deep_dives", count: analyses.length, analyses }, dd.provenance as Obj);
  }

  const entries = (rtypes[rtype].periods as Obj[]) || [];
  const req = (args.period || "latest").trim().toLowerCase();
  const chosen = req === "latest" ? entries[0] : entries.find((e) => String(e.period || "").toLowerCase() === req);
  if (!chosen) {
    return store.wrap(
      {
        error: `Period '${args.period}' not found for report_type='${rtype}'`,
        available_periods: entries.slice(0, 25).map((e) => ({
          period: e.period,
          label: e.label,
          headline: e.headline,
          pdf_url: e.pdf_url,
        })),
      },
      { definition: `Available archive periods for ${rtype}.`, dashboard_url: "https://bitcoindatalabs.org/" },
    );
  }

  const doc = await store.loadFact<Obj>(String(chosen.path));
  const sec = (args.section || "summary").trim().toLowerCase();
  let data: Obj;
  if (sec === "all") {
    data = Object.fromEntries(Object.entries(doc).filter(([k]) => k !== "provenance"));
  } else if (rtype === "twib") {
    data = {
      report_type: "twib",
      period: doc.period,
      start_date: doc.start_date,
      end_date: doc.end_date,
      stats: doc.stats,
      previous_stats: doc.previous_stats,
      headline: doc.headline,
      bullets: doc.bullets,
      tldr: doc.tldr,
      meeting: doc.meeting,
      shoutouts: doc.shoutouts,
      merged_highlights: ((doc.merged_highlights as Obj[]) || []).slice(0, 10),
      discussions: ((doc.discussions as Obj[]) || []).slice(0, 5),
      recent_periods: entries.slice(0, 10).map((e) => e.period),
    };
  } else if (rtype === "core_monthly") {
    const shipped = (doc.shipped as Obj) || {};
    data = {
      report_type: "core_monthly",
      period: doc.period,
      label: doc.label,
      data_through: doc.data_through,
      pdf_url: doc.pdf_url,
      headline: doc.headline,
      kpis: doc.kpis,
      scorecard: doc.scorecard,
      shipped: sec === "shipped" ? shipped : { merged_count: shipped.merged_count, domains: shipped.domains },
      people: doc.people,
      roadmap: doc.roadmap,
      recent_periods: entries.slice(0, 10).map((e) => e.period),
    };
  } else {
    data = Object.fromEntries(Object.entries(doc).filter(([k]) => k !== "provenance"));
    data.recent_periods = entries.slice(0, 10).map((e) => e.period);
  }

  return store.wrap(data, doc.provenance as Obj);
}

export async function searchDiscussions(
  store: FactStore,
  args: { query?: string; source?: string; author?: string; bip?: string; date_from?: string; limit?: number },
): Promise<Obj> {
  const doc = await store.loadFact<Obj>("facts/lookups/discussions.json");
  const lim = clamp(args.limit, 1, 30, 15);
  const src = (args.source || "all").trim().toLowerCase();
  const q = args.query?.trim().toLowerCase() || null;
  const auth = args.author?.trim().toLowerCase() || null;
  const bipQ = args.bip?.trim().toLowerCase().replace("bip-", "").replace("bip ", "") || null;

  const meetingsOut: Obj[] = [];
  if (src === "all" || src === "meetings" || src === "irc") {
    for (const m of (doc.meetings as Obj[]) || []) {
      if (args.date_from && String(m.date || "") < args.date_from.trim()) continue;
      const parts = ((m.key_participants as string[]) || []).join(" ").toLowerCase();
      if (auth && !parts.includes(auth)) continue;
      const hay = [
        String(m.date || ""),
        parts,
        ((m.topics_discussed as string[]) || []).join(" "),
        ((m.decisions_made as string[]) || []).join(" "),
        ((m.action_items as string[]) || []).join(" "),
      ].join(" ").toLowerCase();
      if (q && !hay.includes(q)) continue;
      if (bipQ && !hay.includes(`bip ${bipQ}`) && !hay.includes(`bip-${bipQ}`) && !hay.includes(`bip${bipQ}`)) continue;
      meetingsOut.push(m);
    }
  }

  const pw = (doc.pulse_windows as Record<string, Obj>) || {};
  const pulse90 = pw["90d"] || {};
  const pulse30 = pw["30d"] || {};
  const threadsOut: Obj[] = [];
  if (src === "all" || src === "delving" || src === "mailing_list" || src === "pulse") {
    for (const ht of (pulse90.hot_threads as Obj[]) || []) {
      if ((src === "delving" || src === "mailing_list") && !String(ht.source || "").toLowerCase().includes(src)) continue;
      if (auth && !String(ht.author || "").toLowerCase().includes(auth)) continue;
      const hay = `${ht.subject} ${ht.author} ${JSON.stringify(ht.bips)} ${ht.source}`.toLowerCase();
      if (q && !hay.includes(q)) continue;
      if (bipQ && !hay.includes(bipQ)) continue;
      threadsOut.push(ht);
    }
  }

  return store.wrap(
    {
      total_meetings_archived: doc.meeting_count,
      matched_meetings_count: meetingsOut.length,
      meetings: meetingsOut.slice(0, lim),
      pulse_30d_summary: {
        total_messages: pulse30.total_messages,
        total_threads: pulse30.total_threads,
        unique_voices: pulse30.unique_voices,
        top_bips: ((pulse30.top_bips as unknown[]) || []).slice(0, 10),
        themes: ((pulse30.themes as unknown[]) || []).slice(0, 8),
      },
      matched_hot_threads: threadsOut.slice(0, lim),
    },
    doc.provenance as Obj,
  );
}

export async function lookupContributor(store: FactStore, args: { name: string }): Promise<Obj> {
  const q = (args.name || "").trim().toLowerCase();
  if (!q) {
    return store.wrap({ error: "Provide a contributor name or GitHub handle." }, { definition: "Contributor lookup." });
  }
  const idx = await store.loadFact<Obj>("facts/lookups/contributors_index.json");
  const rows = (idx.rows as [string, string, string, string, number, number][]) || [];
  const matches: [number, number, string, string][] = [];
  for (const [uid, disp, gh, sh, ac, revs] of rows) {
    const dl = disp.toLowerCase();
    const gl = gh.toLowerCase();
    const exact = dl === q || gl === q;
    if (exact || dl.includes(q) || gl.includes(q)) {
      matches.push([exact ? 0 : 1, -(ac + revs), uid, sh]);
    }
  }
  matches.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const top = matches.slice(0, 5);

  const shardCache = new Map<string, Map<string, Obj>>();
  const profiles: Obj[] = [];
  for (const [, , uid, sh] of top) {
    if (!shardCache.has(sh)) {
      const sd = await store.loadFact<Obj>(`facts/lookups/contributors/${sh}.json`);
      const m = new Map<string, Obj>();
      for (const item of (sd.items as Obj[]) || []) m.set(String(item.id), item);
      shardCache.set(sh, m);
    }
    const prof = shardCache.get(sh)?.get(uid);
    if (prof) profiles.push(prof);
  }

  return store.wrap(
    { query: args.name, matched_count: matches.length, profiles },
    {
      data_through: idx.data_through,
      definition: "Public Bitcoin Core contributor metrics resolved across git commits, GitHub PRs, reviews, BIPs, and disclosed grants. Per-person geographic locations and email addresses are intentionally excluded.",
      dashboard_url: "https://network.bitcoindatalabs.org/directory.html",
      fact_url: "https://mcp.bitcoindatalabs.org/facts/lookups/contributors_index.json",
    },
  );
}

export async function lookupLnNodes(
  store: FactStore,
  args: { queries: string[]; include_shared_channels?: boolean },
): Promise<Obj> {
  const qList = (args.queries || []).map((x) => String(x).trim()).filter(Boolean).slice(0, 5);
  const includeShared = args.include_shared_channels !== false;
  if (qList.length === 0) {
    return store.wrap({ error: "Provide 1 to 5 Lightning node aliases, entity names, or pubkey prefixes." }, { definition: "LN node lookup." });
  }

  const [entDoc, idxDoc] = await Promise.all([
    store.loadFact<Obj>("facts/lookups/ln_entities.json"),
    store.loadFact<Obj>("facts/lookups/ln_nodes_index.json"),
  ]);
  const entities = (entDoc.entities as Obj[]) || [];
  const idxRows = (idxDoc.rows as [string, string, string, number, number, number, string][]) || [];

  const shardCache = new Map<string, Map<string, Obj>>();
  async function loadFullNode(pk16: string, sh: string): Promise<Obj | undefined> {
    if (!shardCache.has(sh)) {
      const sd = await store.loadFact<Obj>(`facts/lookups/ln_nodes/${sh}.json`);
      const m = new Map<string, Obj>();
      for (const item of (sd.items as Obj[]) || []) m.set(String(item.pub_key).slice(0, 16), item);
      shardCache.set(sh, m);
    }
    return shardCache.get(sh)?.get(pk16);
  }

  const resolvedGroups: Obj[] = [];
  for (const q of qList) {
    const ql = q.toLowerCase();
    const entMatches = entities.filter((e) => String(e.entity || "").toLowerCase().includes(ql));
    const candRows = idxRows
      .filter(([pk16, alias, ent]) => alias.toLowerCase().includes(ql) || ent.toLowerCase().includes(ql) || pk16.toLowerCase().startsWith(ql))
      .sort((a, b) => a[3] - b[3] || b[4] - a[4]);
    const topCands = candRows.slice(0, 5);

    const detailedNodes: Obj[] = [];
    for (const row of topCands.slice(0, 3)) {
      const full = await loadFullNode(row[0], row[6]);
      if (full) {
        const clean = Object.fromEntries(Object.entries(full).filter(([k]) => k !== "peer_links"));
        detailedNodes.push(clean);
      }
    }

    resolvedGroups.push({
      query: q,
      matched_entities: entMatches.slice(0, 3),
      total_node_candidates: candRows.length,
      top_candidates_summary: topCands.map((r) => ({
        pub_key_prefix: r[0],
        alias: r[1],
        entity: r[2] || null,
        pleb_rank: r[3] < 999999 ? r[3] : null,
        capacity_btc: r[4],
        channels: r[5],
      })),
      detailed_nodes: detailedNodes,
    });
  }

  const sharedChannels: Obj[] = [];
  if (includeShared && qList.length >= 2) {
    const groupNodes: [string, Obj[]][] = [];
    for (const grp of resolvedGroups) {
      const pkMap = new Map<string, Obj>();
      const ents = (grp.matched_entities as Obj[]) || [];
      for (const em of ents.slice(0, 1)) {
        for (const mn of (em.nodes as Obj[]) || []) {
          const pk = String(mn.pub_key);
          const fn = await loadFullNode(pk.slice(0, 16), pk.slice(2, 4).toLowerCase());
          if (fn) pkMap.set(pk, fn);
        }
      }
      for (const dn of (grp.detailed_nodes as Obj[]) || []) {
        const pk = String(dn.pub_key);
        const fn = await loadFullNode(pk.slice(0, 16), pk.slice(2, 4).toLowerCase());
        if (fn) pkMap.set(pk, fn);
      }
      groupNodes.push([String(grp.query), [...pkMap.values()]]);
    }

    for (let i = 0; i < groupNodes.length; i++) {
      for (let j = i + 1; j < groupNodes.length; j++) {
        const [q1, nodes1] = groupNodes[i];
        const [q2, nodes2] = groupNodes[j];
        const pairs: Obj[] = [];
        let totSats = 0;
        let totCh = 0;
        for (const n1 of nodes1) {
          const plinks = (n1.peer_links as Record<string, [number, number]>) || {};
          for (const n2 of nodes2) {
            if (n1.pub_key === n2.pub_key) continue;
            const link = plinks[String(n2.pub_key).slice(0, 16)];
            if (link) {
              totSats += link[0];
              totCh += link[1];
              pairs.push({
                node1_alias: n1.alias,
                node1_pub_key: n1.pub_key,
                node2_alias: n2.alias,
                node2_pub_key: n2.pub_key,
                channels: link[1],
                capacity_btc: Math.round((link[0] / 1e8) * 10000) / 10000,
              });
            }
          }
        }
        sharedChannels.push({
          between: [q1, q2],
          shared_channel_count: totCh,
          shared_capacity_btc: Math.round((totSats / 1e8) * 10000) / 10000,
          node_pairs: pairs.slice(0, 10),
        });
      }
    }
  }

  return store.wrap(
    {
      results: resolvedGroups,
      shared_channels: includeShared && qList.length >= 2 ? sharedChannels : null,
    },
    {
      data_through: idxDoc.data_through,
      definition: "Active public Lightning Network nodes and multi-node entities. Aliases are self-declared and spoofable — always confirm by pub_key. Per-node client family is reported ONLY when operator-disclosed; aggregate client shares are in search_research(study='ln-client-diversity').",
      dashboard_url: qList.length > 1 ? "https://lightning.bitcoindatalabs.org/node-comparison.html" : "https://lightning.bitcoindatalabs.org/node-explorer.html",
      fact_url: "https://mcp.bitcoindatalabs.org/facts/lookups/ln_entities.json",
      caveats: [
        "Lightning aliases are free-text and spoofable; always cite pub_key or curated entity grouping.",
        "Multi-node operators (e.g., Bitfinex, ACINQ, LNBIG, Kraken) appear under matched_entities with summed capacity.",
      ],
    },
  );
}

export async function lookupMiningPool(
  store: FactStore,
  args: { name?: string; include_unknown_clusters?: boolean },
): Promise<Obj> {
  const doc = await store.loadFact<Obj>("facts/lookups/mining_pools_index.json");
  let pools = (doc.pools as Obj[]) || [];
  if (args.name) {
    const needle = args.name.trim().toLowerCase();
    pools = pools.filter((p) => String(p.name || "").toLowerCase().includes(needle) || String(p.slug || "").toLowerCase().includes(needle));
  }
  const out: Obj = { tip_height: doc.tip_height, matched_count: pools.length, pools: pools.slice(0, 20) };
  if (args.include_unknown_clusters || !args.name) {
    out.unknown_clusters_summary = doc.unknown_clusters_summary;
  }
  return store.wrap(out, doc.provenance as Obj);
}

export async function lookupEcosystemProject(
  store: FactStore,
  args: { query?: string; layer?: string; security_tier?: string; limit?: number },
): Promise<Obj> {
  const lim = clamp(args.limit, 1, 30, 20);
  const [projDoc, repoIdx] = await Promise.all([
    store.loadFact<Obj>("facts/lookups/eco_projects.json"),
    store.loadFact<Obj>("facts/lookups/eco_repos_index.json"),
  ]);
  const q = args.query?.trim().toLowerCase() || null;
  const lay = args.layer?.trim().toLowerCase() || null;
  const tier = args.security_tier?.trim().toLowerCase() || null;

  const matchedProjects = ((projDoc.projects as Obj[]) || []).filter((p) => {
    if (lay && !String(p.layer || "").toLowerCase().includes(lay)) return false;
    if (q) {
      const hay = `${p.project} ${p.description} ${p.github} ${((p.repositories as string[]) || []).join(" ")}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  const idxRows = (repoIdx.rows as [string, string, string, number, number, string, string][]) || [];
  const matchedIdx = idxRows
    .filter(([rn, pn, rlay, , , rtier]) => {
      if (lay && !rlay.toLowerCase().includes(lay)) return false;
      if (tier && rtier.toLowerCase() !== tier) return false;
      if (q && !`${rn} ${pn} ${rlay}`.toLowerCase().includes(q)) return false;
      return true;
    })
    .sort((a, b) => b[4] - a[4] || b[3] - a[3] || a[0].toLowerCase().localeCompare(b[0].toLowerCase()));

  const shardCache = new Map<string, Map<string, Obj>>();
  const detailedRepos: Obj[] = [];
  for (const row of matchedIdx.slice(0, lim)) {
    const [rn, , , , , , sh] = row;
    if (!shardCache.has(sh)) {
      const sd = await store.loadFact<Obj>(`facts/lookups/eco_repos/${sh}.json`);
      const m = new Map<string, Obj>();
      for (const item of (sd.items as Obj[]) || []) m.set(String(item.repo), item);
      shardCache.set(sh, m);
    }
    const full = shardCache.get(sh)?.get(rn);
    if (full) detailedRepos.push(full);
  }

  return store.wrap(
    {
      summary: projDoc.summary,
      matched_project_count: matchedProjects.length,
      projects: matchedProjects.slice(0, lim),
      matched_repo_count: matchedIdx.length,
      repositories: detailedRepos,
    },
    projDoc.provenance as Obj,
  );
}

export async function getL2Audit(store: FactStore, args: { network?: string; section?: string }): Promise<Obj> {
  const net = (args.network || "liquid").trim().toLowerCase();
  if (net !== "liquid") {
    return store.wrap(
      { error: `L2 network '${args.network}' not yet audited.`, available_networks: ["liquid"] },
      { definition: "L2 Watch audit catalog.", dashboard_url: "https://bitcoindatalabs.org/l2-watch/" },
    );
  }
  const doc = await store.loadFact<Obj>("facts/lookups/l2_liquid.json");
  const sec = (args.section || "summary").trim().toLowerCase();
  let data: Obj;
  if (sec === "halts") {
    data = {
      network: "liquid",
      pegout_halts_total: doc.pegout_halts_total,
      longest_pegout_halts: doc.longest_pegout_halts,
      recent_pegout_halts: doc.recent_pegout_halts,
      verification_boundaries: doc.verification_boundaries,
    };
  } else if (sec === "incidents") {
    data = {
      network: "liquid",
      incidents: doc.incidents,
      block_gaps: doc.block_gaps,
      verification_boundaries: doc.verification_boundaries,
    };
  } else if (sec === "scorecard") {
    data = {
      network: "liquid",
      latest_reserves: doc.latest_reserves,
      scorecard: doc.scorecard,
      custody_model: doc.custody_model,
      verification_boundaries: doc.verification_boundaries,
    };
  } else {
    const sc = (doc.scorecard as Obj) || {};
    const keys = [
      "reserve_sats", "supply_sats", "backing_ratio", "min_backing_ratio",
      "days_below_full_backing", "pegout_delay_p50_s", "pegout_delay_p95_s",
      "longest_redemption_halt_s", "longest_block_gap_s", "emergency_path_spends",
    ];
    data = {
      network: "liquid",
      latest_reserves: doc.latest_reserves,
      custody_model: doc.custody_model,
      pegout_halts_total: doc.pegout_halts_total,
      top_5_longest_halts: ((doc.longest_pegout_halts as Obj[]) || []).slice(0, 5),
      block_gaps_count: ((doc.block_gaps as unknown[]) || []).length,
      incidents_count: ((doc.incidents as unknown[]) || []).length,
      key_scorecard: Object.fromEntries(keys.map((k) => [k, sc[k]])),
      verification_boundaries: doc.verification_boundaries,
    };
  }
  return store.wrap(data, doc.provenance as Obj);
}

export async function getBipStatus(
  store: FactStore,
  args: { query?: string; status?: string; limit?: number },
): Promise<Obj> {
  const doc = await store.loadFact<Obj>("facts/lookups/bips.json");
  const lim = clamp(args.limit, 1, 100, 25);
  const q = args.query?.trim().toLowerCase() || null;
  const st = args.status?.trim().toLowerCase() || null;
  const matched = ((doc.bips as Obj[]) || []).filter((b) => {
    if (st && !String(b.status || "").toLowerCase().includes(st)) return false;
    if (q) {
      const hay = `${b.bip_id} bip-${b.bip_id} bip ${b.bip_id} ${b.title} ${b.theme} ${b.authors}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
  return store.wrap(
    {
      total_bips: doc.total_bips,
      matched_count: matched.length,
      status_breakdown: doc.status_breakdown,
      bips: matched.slice(0, lim),
    },
    doc.provenance as Obj,
  );
}

export async function lookupFunding(
  store: FactStore,
  args: { query?: string; sponsor?: string; limit?: number },
): Promise<Obj> {
  const doc = await store.loadFact<Obj>("facts/lookups/funding.json");
  const lim = clamp(args.limit, 1, 60, 25);
  const needle = (args.sponsor || args.query || "").trim().toLowerCase() || null;

  let sponsors = (doc.sponsors as Obj[]) || [];
  let coreFocus = (doc.core_sponsor_focus as Obj[]) || [];
  let devs = (doc.sponsored_developers as Obj[]) || [];
  if (needle) {
    sponsors = sponsors.filter((s) => `${s.name} ${s.id} ${s.type} ${s.description}`.toLowerCase().includes(needle));
    coreFocus = coreFocus.filter((c) => `${c.name} ${c.id} ${JSON.stringify(c.top_devs)}`.toLowerCase().includes(needle));
    devs = devs.filter((d) => `${d.canonical_name} ${d.github} ${JSON.stringify(d.grants)}`.toLowerCase().includes(needle));
  }

  return store.wrap(
    {
      last_updated: doc.last_updated,
      total_sponsors: doc.total_sponsors,
      total_sponsored_developers: doc.total_sponsored_developers,
      sponsors: sponsors.slice(0, lim),
      core_sponsor_focus: coreFocus.slice(0, lim),
      sponsored_developers: devs.slice(0, lim),
      maintainer_sankey_1yr: needle ? null : doc.maintainer_sankey_1yr,
    },
    doc.provenance as Obj,
  );
}

export async function searchResearch(
  store: FactStore,
  args: { query?: string; study?: string; section?: string },
): Promise<Obj> {
  const papersDoc = await store.loadFact<Obj>("facts/research/papers.json");
  if (args.study) {
    const sid = args.study.trim().toLowerCase();
    if (!VALID_STUDIES.has(sid)) {
      return store.wrap(
        { error: `Unknown study: ${args.study}`, valid_studies: [...VALID_STUDIES].sort() },
        papersDoc.provenance as Obj,
      );
    }
    const stDoc = await store.loadFact<Obj>(`facts/research/studies/${sid}.json`);
    const sec = (args.section || "summary").trim().toLowerCase();
    const sections = (stDoc.sections as Record<string, unknown>) || {};
    let out: Obj;
    if (sec === "summary") {
      out = {
        study: sid,
        paper: stDoc.paper,
        title: stDoc.title,
        summary: stDoc.summary,
        available_sections: ["summary", ...Object.keys(sections).sort()],
      };
    } else if (sec in sections) {
      out = { study: sid, paper: stDoc.paper, section: sec, [sec]: sections[sec] };
    } else {
      out = { error: `Unknown section '${args.section}' for study '${sid}'`, available_sections: ["summary", ...Object.keys(sections).sort()] };
    }
    return store.wrap(out, stDoc.provenance as Obj);
  }

  let papers = (papersDoc.papers as Obj[]) || [];
  if (args.query) {
    const q = args.query.trim().toLowerCase();
    papers = papers.filter((p) => `${p.id} ${p.arxiv} ${p.title} ${p.finding}`.toLowerCase().includes(q));
  }
  return store.wrap(
    { count: papers.length, available_studies: [...VALID_STUDIES].sort(), papers },
    papersDoc.provenance as Obj,
  );
}
