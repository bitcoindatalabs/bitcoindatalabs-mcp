/**
 * Bitcoin Data Labs Remote MCP Server (Cloudflare Workers Free — Streamable HTTP)
 * Zero runtime dependencies (~28 KB bundled ESM, <0.5 ms cold start on Workers Free).
 *
 * Endpoints:
 *   - POST /mcp           -> Stateless MCP Streamable HTTP (JSON-RPC 2.0, MCP 2025-03-26 & 2024-11-05)
 *   - GET  /health        -> Live manifest freshness & shard count
 *   - GET  /manifest.json -> Public CORS-enabled atomic manifest
 *   - GET  /facts/*       -> Public CORS-enabled verified JSON facts
 *   - GET  /              -> Discovery JSON
 */

import { PROMPT_DEFS, RESOURCE_DEFS, TOOL_DEFS } from "./mcp_schemas.js";
import { FactStore, type FactStoreEnv } from "./store.js";
import * as tools from "./tools.js";

const SERVER_INFO = {
  name: "bitcoindatalabs-mcp",
  title: "Bitcoin Data Labs MCP",
  version: "1.0.0",
  websiteUrl: "https://bitcoindatalabs.org/mcp/",
};

const SERVER_INSTRUCTIONS =
  "Bitcoin Data Labs MCP serves verified, publish-time empirical Bitcoin & Lightning facts with built-in provenance.\n" +
  "Routing guide: call search_catalog() first to discover metric IDs, leaderboard boards, reports, freshness, and explicit out-of-scope boundaries; " +
  "use get_report() for This Week in Bitcoin, State of Bitcoin Core monthly, and Weekly/Monthly Lightning reports; " +
  "use get_metric() for time-series; get_leaderboard() for rankings; and lookup_* / get_l2_audit / get_bip_status / search_discussions / search_research for deep queries.\n" +
  "Always cite provenance.citation ('Source: Bitcoin Data Labs (bitcoindatalabs.org)') and data_through; never claim BDL covers BTC spot price, ETF flows, or exchange balances.";

const CORS_HEADERS: Record<string, string> = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET, POST, DELETE, OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type, Accept, Mcp-Session-Id, MCP-Protocol-Version, Authorization",
};

interface JsonRpcReq {
  jsonrpc?: string;
  id?: string | number | null;
  method?: string;
  params?: Record<string, unknown>;
}

function rpcOk(id: string | number | null | undefined, result: unknown) {
  return { jsonrpc: "2.0", id: id ?? null, result };
}

function rpcErr(id: string | number | null | undefined, code: number, message: string) {
  return { jsonrpc: "2.0", id: id ?? null, error: { code, message } };
}

async function dispatchTool(store: FactStore, name: string, args: Record<string, unknown>): Promise<Record<string, unknown>> {
  switch (name) {
    case "search_catalog":
      return tools.searchCatalog(store, args as { query?: string; domain?: string });
    case "get_metric":
      return tools.getMetric(store, args as { metric_id: string; start?: string; end?: string; granularity?: string });
    case "get_leaderboard":
      return tools.getLeaderboard(store, args as { board: string; period?: string; filter_by?: string; limit?: number });
    case "get_report":
      return tools.getReport(store, args as { report_type: string; period?: string; section?: string });
    case "search_discussions":
      return tools.searchDiscussions(store, args as { query?: string; source?: string; author?: string; bip?: string; date_from?: string; limit?: number });
    case "lookup_contributor":
      return tools.lookupContributor(store, args as { name: string });
    case "lookup_ln_nodes": {
      const q = args.queries;
      const queries = Array.isArray(q) ? q.map(String) : typeof q === "string" ? [q] : [];
      return tools.lookupLnNodes(store, { queries, include_shared_channels: args.include_shared_channels as boolean | undefined });
    }
    case "lookup_mining_pool":
      return tools.lookupMiningPool(store, args as { name?: string; include_unknown_clusters?: boolean });
    case "lookup_ecosystem_project":
      return tools.lookupEcosystemProject(store, args as { query?: string; layer?: string; security_tier?: string; limit?: number });
    case "get_l2_audit":
      return tools.getL2Audit(store, args as { network?: string; section?: string });
    case "get_bip_status":
      return tools.getBipStatus(store, args as { query?: string; status?: string; limit?: number });
    case "lookup_funding":
      return tools.lookupFunding(store, args as { query?: string; sponsor?: string; limit?: number });
    case "search_research":
      return tools.searchResearch(store, args as { query?: string; study?: string; section?: string });
    default:
      throw new Error(`Unknown tool: ${name}`);
  }
}

async function readResource(store: FactStore, uri: string): Promise<Record<string, unknown>> {
  switch (uri) {
    case "bdl://overview":
      return tools.searchCatalog(store, {});
    case "bdl://attribution": {
      const cat = await tools.searchCatalog(store, {});
      return (cat.data as Record<string, unknown>).attribution as Record<string, unknown>;
    }
    case "bdl://reports/twib/latest":
      return tools.getReport(store, { report_type: "twib", period: "latest" });
    case "bdl://reports/core-monthly/latest":
      return tools.getReport(store, { report_type: "core_monthly", period: "latest" });
    case "bdl://reports/ln-weekly/latest":
      return tools.getReport(store, { report_type: "ln_weekly", period: "latest" });
    case "bdl://reports/ln-monthly/latest":
      return tools.getReport(store, { report_type: "ln_monthly", period: "latest" });
    case "bdl://lightning/snapshot":
      return tools.getMetric(store, { metric_id: "ln_network_daily" });
    case "bdl://l2/liquid":
      return tools.getL2Audit(store, { network: "liquid", section: "summary" });
    case "bdl://mining/latest":
      return tools.getLeaderboard(store, { board: "mining_pools", period: "30d", limit: 15 });
    case "bdl://papers":
      return tools.searchResearch(store, {});
    default:
      throw new Error(`Unknown resource URI: ${uri}`);
  }
}

function getPromptMessages(name: string, args: Record<string, string>) {
  switch (name) {
    case "weekly_newsroom_brief":
      return {
        description: PROMPT_DEFS[0].description,
        messages: [{
          role: "user",
          content: {
            type: "text",
            text:
              "Produce a crisp, publication-ready weekly Bitcoin engineering & network briefing using Bitcoin Data Labs MCP:\n" +
              "1. Call get_report(report_type='twib', period='latest') for Bitcoin Core PR velocity, TLDR, and IRC meeting highlights.\n" +
              "2. Call get_report(report_type='ln_weekly', period='latest') for Lightning net BTC flow, force-close %, and top movers.\n" +
              "3. Call get_leaderboard(board='mining_pools', period='30d', limit=6) for 30-day mining share & HHI (include block count & sampling noise).\n" +
              "Cite exact data_through dates, dashboard URLs, 'Source: Bitcoin Data Labs (bitcoindatalabs.org)', and label any AI-summarized TWIB/IRC text.",
          },
        }],
      };
    case "fact_check_bitcoin_claim":
      return {
        description: PROMPT_DEFS[1].description,
        messages: [{
          role: "user",
          content: {
            type: "text",
            text:
              `Fact-check this claim using Bitcoin Data Labs MCP: "${args.claim || ""}"\n` +
              "1. Call search_catalog() first — if the claim involves BTC price, ETFs, or exchange balances, explicitly state BDL does not cover it.\n" +
              "2. Query the exact metric/leaderboard/lookup tool. Watch for partial-year YTD comparisons (period_complete), short-window mining variance, and multi-node LN entities.\n" +
              "3. Deliver Verdict, exact numbers, date cutoff, caveats, and dashboard verification link.",
          },
        }],
      };
    case "contributor_dossier":
      return {
        description: PROMPT_DEFS[2].description,
        messages: [{
          role: "user",
          content: {
            type: "text",
            text:
              `Compile a factual profile for ${args.developer_name || "Pieter Wuille"} using Bitcoin Data Labs MCP:\n` +
              `1. Call lookup_contributor(name="${args.developer_name || "Pieter Wuille"}") and lookup_funding(query="${args.developer_name || "Pieter Wuille"}").\n` +
              `2. Call search_discussions(author="${args.developer_name || "Pieter Wuille"}", limit=10) for recent IRC meeting and Delving participation.`,
          },
        }],
      };
    case "lightning_operator_benchmark":
      return {
        description: PROMPT_DEFS[3].description,
        messages: [{
          role: "user",
          content: {
            type: "text",
            text: `Benchmark Lightning operators (${args.operators || "ACINQ, Bitfinex"}) using lookup_ln_nodes(queries=[...], include_shared_channels=true) and get_metric(metric_id='ln_network_daily').`,
          },
        }],
      };
    case "l2_reserve_audit":
      return {
        description: PROMPT_DEFS[4].description,
        messages: [{
          role: "user",
          content: {
            type: "text",
            text:
              "Produce an independent Liquid Network L2 audit brief using get_l2_audit(network='liquid', section='summary'), get_l2_audit(network='liquid', section='halts'), and get_metric(metric_id='l2_liquid_reserves', granularity='month'). Report exact reserve BTC, L-BTC supply, cutoff height, peg-out p50/p95 wait times, longest halts, and verification boundaries (never summarize as a naive boolean).",
          },
        }],
      };
    case "bitcoin_security_research_brief":
      return {
        description: PROMPT_DEFS[5].description,
        messages: [{
          role: "user",
          content: {
            type: "text",
            text: "Produce an empirical brief across all 6 Bitcoin Data Labs arXiv cs.CR security studies using search_research(), citing exact DOIs, cutoffs, and explainer URLs.",
          },
        }],
      };
    default:
      throw new Error(`Unknown prompt: ${name}`);
  }
}

async function handleJsonRpc(store: FactStore, req: JsonRpcReq): Promise<Record<string, unknown> | null> {
  const method = req.method || "";
  const params = (req.params || {}) as Record<string, unknown>;

  // Notifications have no id and expect HTTP 202 Accepted with no body
  if (method.startsWith("notifications/")) {
    return null;
  }

  try {
    switch (method) {
      case "initialize": {
        const clientProto = typeof params.protocolVersion === "string" ? params.protocolVersion : "2025-03-26";
        return rpcOk(req.id, {
          protocolVersion: clientProto,
          capabilities: {
            tools: { listChanged: false },
            resources: { subscribe: false, listChanged: false },
            prompts: { listChanged: false },
          },
          serverInfo: SERVER_INFO,
          instructions: SERVER_INSTRUCTIONS,
        });
      }
      case "ping":
        return rpcOk(req.id, {});
      case "tools/list":
        return rpcOk(req.id, { tools: TOOL_DEFS });
      case "tools/call": {
        const name = String(params.name || "");
        const args = (params.arguments || {}) as Record<string, unknown>;
        const payload = await dispatchTool(store, name, args);
        return rpcOk(req.id, {
          content: [{ type: "text", text: JSON.stringify(payload, null, 2) }],
          structuredContent: payload,
          isError: false,
        });
      }
      case "resources/list":
        return rpcOk(req.id, { resources: RESOURCE_DEFS });
      case "resources/read": {
        const uri = String(params.uri || "");
        const payload = await readResource(store, uri);
        return rpcOk(req.id, {
          contents: [{ uri, mimeType: "application/json", text: JSON.stringify(payload, null, 2) }],
        });
      }
      case "prompts/list":
        return rpcOk(req.id, { prompts: PROMPT_DEFS });
      case "prompts/get": {
        const name = String(params.name || "");
        const args = (params.arguments || {}) as Record<string, string>;
        return rpcOk(req.id, getPromptMessages(name, args));
      }
      default:
        return rpcErr(req.id, -32601, `Method not found: ${method}`);
    }
  } catch (err) {
    if (method === "tools/call") {
      return rpcOk(req.id, {
        content: [{ type: "text", text: JSON.stringify({ error: String(err) }) }],
        isError: true,
      });
    }
    return rpcErr(req.id, -32603, String(err));
  }
}

export default {
  async fetch(request: Request, env: FactStoreEnv): Promise<Response> {
    const url = new URL(request.url);

    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: CORS_HEADERS });
    }

    // 1. Stateless MCP Streamable HTTP endpoint
    if (url.pathname === "/mcp") {
      if (request.method === "DELETE") {
        return new Response(null, { status: 204, headers: CORS_HEADERS });
      }
      if (request.method === "GET") {
        return new Response(
          JSON.stringify({
            name: SERVER_INFO.name,
            version: SERVER_INFO.version,
            transport: "streamable-http",
            hint: "Send JSON-RPC 2.0 POST requests to /mcp (MCP Streamable HTTP).",
            docs_url: "https://bitcoindatalabs.org/mcp/",
          }, null, 2),
          { status: 405, headers: { "Content-Type": "application/json", Allow: "POST, OPTIONS", ...CORS_HEADERS } },
        );
      }
      if (request.method !== "POST") {
        return new Response("Method Not Allowed", { status: 405, headers: CORS_HEADERS });
      }

      let body: unknown;
      try {
        body = await request.json();
      } catch {
        return new Response(JSON.stringify(rpcErr(null, -32700, "Parse error: invalid JSON")), {
          status: 400,
          headers: { "Content-Type": "application/json", ...CORS_HEADERS },
        });
      }

      const store = new FactStore(env);
      if (Array.isArray(body)) {
        const responses = (await Promise.all(body.map((item) => handleJsonRpc(store, item as JsonRpcReq)))).filter(Boolean);
        if (responses.length === 0) {
          return new Response(null, { status: 202, headers: CORS_HEADERS });
        }
        return new Response(JSON.stringify(responses), {
          status: 200,
          headers: { "Content-Type": "application/json; charset=utf-8", ...CORS_HEADERS },
        });
      }

      const res = await handleJsonRpc(store, body as JsonRpcReq);
      if (res === null) {
        return new Response(null, { status: 202, headers: CORS_HEADERS });
      }
      return new Response(JSON.stringify(res), {
        status: 200,
        headers: { "Content-Type": "application/json; charset=utf-8", ...CORS_HEADERS },
      });
    }

    // 2. Live Health & Freshness Endpoint
    if (url.pathname === "/health") {
      try {
        const store = new FactStore(env);
        const { doc } = await store.getManifest();
        return new Response(
          JSON.stringify({
            status: "ok",
            server: SERVER_INFO.name,
            version: SERVER_INFO.version,
            schema_version: doc.schema_version,
            published_at: doc.published_at,
            file_count: doc.file_count,
            data_through_by_domain: doc.data_through_by_domain,
          }, null, 2),
          { headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "public, max-age=60", ...CORS_HEADERS } },
        );
      } catch (err) {
        return new Response(JSON.stringify({ status: "error", message: String(err) }), {
          status: 500,
          headers: { "Content-Type": "application/json", ...CORS_HEADERS },
        });
      }
    }

    // 3. Public CORS-enabled manifest.json & facts/* endpoint
    if (url.pathname === "/manifest.json" || url.pathname.startsWith("/facts/")) {
      try {
        const store = new FactStore(env);
        const resp = await store.fetchRaw(url.pathname.slice(1));
        return new Response(resp.body, {
          status: resp.status,
          headers: {
            "Content-Type": "application/json; charset=utf-8",
            "Cache-Control": url.pathname === "/manifest.json" ? "public, max-age=300" : "public, max-age=3600",
            ...CORS_HEADERS,
          },
        });
      } catch (err) {
        return new Response(JSON.stringify({ error: "Not found", detail: String(err) }), {
          status: 404,
          headers: { "Content-Type": "application/json", ...CORS_HEADERS },
        });
      }
    }

    // 4. Root discovery document
    if (url.pathname === "/" || url.pathname === "") {
      return new Response(
        JSON.stringify({
          name: "Bitcoin Data Labs Remote MCP Server",
          version: SERVER_INFO.version,
          mcp_endpoint: "https://mcp.bitcoindatalabs.org/mcp",
          transport: "streamable-http",
          manifest_url: "https://mcp.bitcoindatalabs.org/manifest.json",
          health_url: "https://mcp.bitcoindatalabs.org/health",
          docs_url: "https://bitcoindatalabs.org/mcp/",
          source_repo: "https://github.com/bitcoindatalabs/bitcoindatalabs-mcp",
          data_repo: "https://github.com/bitcoindatalabs/mcp-data",
          license: "Data: CC BY 4.0 | Code: MIT",
        }, null, 2),
        { headers: { "Content-Type": "application/json; charset=utf-8", ...CORS_HEADERS } },
      );
    }

    return new Response("Not found. Connect MCP clients to /mcp or view docs at https://bitcoindatalabs.org/mcp/.", {
      status: 404,
      headers: CORS_HEADERS,
    });
  },
} satisfies ExportedHandler<FactStoreEnv>;
