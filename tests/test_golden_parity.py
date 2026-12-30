"""Shared 25-question golden parity & contract test suite for bitcoindatalabs-mcp v1.0.

Tests every one of the 13 persona-driven tools against a built mcp-data manifest
(via BDL_MANIFEST_URL — never raw unexported repos!), asserting:
  - Numeric dashboard parity (Nov 2026 Core PRs == 155, Coldcard == 4,925, etc.)
  - Journalist-grade provenance (top-level provenance, data_through, citation, quotable)
  - Privacy guardrails (0 per-person geo, 0 emails, operator-only LN client labels)
  - Statistical guardrails (period_complete, mining variance & HHI 0-10000, non-boolean Liquid)
  - Soft byte budget enforcement (<20 KB serialized responses)
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from bitcoindatalabs_mcp import manifest_client as mc
from bitcoindatalabs_mcp import tools

LOCAL_MANIFEST = Path("/home/sorukumar/dev/github/mcp-data/manifest.json")

pytestmark = pytest.mark.skipif(
    not LOCAL_MANIFEST.is_file(),
    reason="Requires local built mcp-data/manifest.json",
)


@pytest.fixture(autouse=True)
def _point_at_built_manifest(monkeypatch: pytest.MonkeyPatch) -> None:
    mc.reset_memory_cache()
    monkeypatch.setenv("BDL_MANIFEST_URL", f"file://{LOCAL_MANIFEST}")


def _assert_envelope(resp: dict, max_bytes: int = 20_000) -> dict:
    assert "data" in resp and "provenance" in resp
    assert "_meta" not in resp
    prov = resp["provenance"]
    assert prov.get("source") == "Bitcoin Data Labs"
    assert "bitcoindatalabs.org" in str(prov.get("citation", ""))
    assert "is_stale" in prov
    raw_len = len(json.dumps(resp, ensure_ascii=False).encode("utf-8"))
    assert raw_len <= max_bytes, f"Response too large: {raw_len} bytes"
    return resp["data"]


def test_q01_catalog_and_out_of_scope() -> None:
    data = _assert_envelope(tools.search_catalog())
    assert len(data["metrics"]) >= 16
    assert len(data["leaderboards"]) >= 10
    assert any("spot price" in x.lower() for x in data["out_of_scope"])
    assert "core_dev" in data["data_through_by_domain"]


def test_q02_core_prs_merged_nov2026_parity_and_ytd() -> None:
    data = _assert_envelope(tools.get_metric("core_prs_merged", start="2025-01", end="2026-12", granularity="month"))
    nov = next((r for r in data["series"] if r["period"] == "2026-11"), None)
    assert nov and nov["value"] == 155
    assert data["ytd_comparison"]["current_ytd"] > 1000
    assert "period_complete" in data["ytd_comparison"]
    assert "yoy_same_date_pct" in data["ytd_comparison"]


def test_q03_core_prs_yearly_granularity() -> None:
    data = _assert_envelope(tools.get_metric("core_prs_merged", start="2020", end="2026", granularity="year"))
    assert data["granularity"] == "yearly"
    yrs = {r["period"]: r["value"] for r in data["series"]}
    assert yrs["2025"] == 1129
    assert yrs["2026"] >= 1500


def test_q04_core_bus_factor_and_sponsorship() -> None:
    bf = _assert_envelope(tools.get_metric("core_bus_factor", granularity="year"))
    assert bf["headline"]["bus_factor"] >= 3
    sp = _assert_envelope(tools.get_metric("core_sponsorship_share", granularity="year"))
    assert len(sp["series"]) >= 10


def test_q05_core_geography_aggregates_only_k5() -> None:
    geo = _assert_envelope(tools.get_metric("core_geography_regions"))
    assert len(geo["regions"]) >= 3
    assert all(c["contributors"] >= 5 for c in geo["countries"])


def test_q06_core_releases_and_knots() -> None:
    rel = _assert_envelope(tools.get_metric("core_releases"))
    assert rel["total_releases"] >= 50
    assert len(rel["tracking_issues"]) >= 3
    kn = _assert_envelope(tools.get_metric("core_knots_divergence"))
    assert "hygiene" in kn


def test_q07_leaderboard_biggest_contributor_commits_and_prs() -> None:
    c = _assert_envelope(tools.get_leaderboard("core_contributors_commits", period="all_time", limit=10))
    assert c["rows"][0]["authored_commits"] > 2000
    assert all("bot" not in str(r.get("github") or "").lower() for r in c["rows"])
    p = _assert_envelope(tools.get_leaderboard("core_contributors_prs", period="2026_ytd", limit=10))
    assert len(p["rows"]) == 10
    assert p["rows"][0]["merged_prs"] > 30


def test_q08_leaderboard_top_reviewers_and_maintainers() -> None:
    r = _assert_envelope(tools.get_leaderboard("core_reviewers", period="2026_ytd", limit=10))
    assert r["rows"][0]["review_events"] > 100
    assert all("drahtbot" not in str(x["name"]).lower() for x in r["rows"])
    m = _assert_envelope(tools.get_leaderboard("core_maintainers", period="active", limit=10))
    assert len(m["rows"]) >= 4


def test_q09_report_twib_latest_and_ai_label() -> None:
    resp = tools.get_report("twib", period="latest")
    data = _assert_envelope(resp)
    assert data["stats"]["total_merged"] >= 1
    assert resp["provenance"]["summary_origin"] == "ai_summarized"
    assert resp["provenance"].get("primary_source_url")
    assert len(data["recent_periods"]) >= 5


def test_q10_report_core_monthly_latest_and_invalid_period() -> None:
    data = _assert_envelope(tools.get_report("core_monthly", period="latest"))
    assert data["period"] >= "2026-11"
    assert len(data["kpis"]) >= 4
    err = _assert_envelope(tools.get_report("core_monthly", period="1999-01"))
    assert "available_periods" in err and len(err["available_periods"]) >= 4


def test_q11_report_ln_weekly_and_monthly() -> None:
    w = _assert_envelope(tools.get_report("ln_weekly", period="latest"))
    assert "totals" in w and "close_types" in w and w.get("pdf_url")
    m = _assert_envelope(tools.get_report("ln_monthly", period="latest"))
    assert "totals" in m and "force_closes" in m


def test_q12_report_deep_dives() -> None:
    dd = _assert_envelope(tools.get_report("deep_dives", period="shrincs"))
    assert dd["count"] >= 1
    assert "shrincs" in dd["analyses"][0]["slug"].lower()


def test_q13_search_discussions_meetings_and_pulse() -> None:
    resp = tools.search_discussions(query="mempool", limit=5)
    data = _assert_envelope(resp)
    assert data["total_meetings_archived"] >= 90
    assert data["matched_meetings_count"] >= 1
    assert resp["provenance"]["summary_origin"] == "ai_summarized"


def test_q14_lookup_contributor_privacy_safe() -> None:
    data = _assert_envelope(tools.lookup_contributor("Pieter Wuille"))
    assert data["matched_count"] >= 1
    prof = data["profiles"][0]
    assert prof["github"] == "sipa"
    assert prof["authored_commits"] > 2000
    assert prof["bips_authored"] >= 15
    assert "geo_country_name" not in prof and "email" not in prof


def test_q15_ln_daily_metric_and_weekly_flows() -> None:
    d = _assert_envelope(tools.get_metric("ln_network_daily"))
    assert d["latest"]["active_nodes"] > 10000
    assert d["latest"]["total_capacity_btc"] > 1000
    w = _assert_envelope(tools.get_metric("ln_weekly_flows", granularity="week"))
    assert len(w["series"]) >= 8


def test_q16_lookup_ln_nodes_multi_node_entity_and_shared_channels() -> None:
    data = _assert_envelope(tools.lookup_ln_nodes(["ACINQ", "Bitfinex"], include_shared_channels=True))
    assert len(data["results"]) == 2
    acinq_ent = data["results"][0]["matched_entities"][0]
    bfx_ent = data["results"][1]["matched_entities"][0]
    assert acinq_ent["node_count"] >= 2
    assert bfx_ent["node_count"] >= 2
    assert data["shared_channels"] is not None and len(data["shared_channels"]) == 1
    # Verify operator-only client policy (no client_confidence or version keys!)
    for grp in data["results"]:
        for dn in grp["detailed_nodes"]:
            assert "client_confidence" not in dn
            assert "version" not in dn


def test_q17_ln_leaderboards() -> None:
    pr = _assert_envelope(tools.get_leaderboard("ln_nodes_plebrank", limit=10))
    assert len(pr["rows"]) == 10
    cap = _assert_envelope(tools.get_leaderboard("ln_nodes_capacity", period="entities", limit=10))
    assert cap["rows"][0]["total_capacity_btc"] > 200
    mv = _assert_envelope(tools.get_leaderboard("ln_movers_weekly", period="adders", limit=5))
    assert len(mv["rows"]) >= 1


def test_q18_mining_pools_leaderboard_variance_and_hhi() -> None:
    mp = _assert_envelope(tools.get_leaderboard("mining_pools", period="30d", limit=10))
    wm = mp["window_metadata"]
    assert wm["block_count"] > 3500
    assert "hhi_0_10000" in wm and "unknown_share_pct" in wm and "noise_note" in wm
    assert mp["rows"][0]["noise_95_pp"] is not None


def test_q19_mining_hhi_metric_and_pool_profile() -> None:
    hhi = _assert_envelope(tools.get_metric("mining_hhi", start="2020", end="2026", granularity="year"))
    assert len(hhi["series"]) >= 6
    prof = _assert_envelope(tools.lookup_mining_pool("Foundry", include_unknown_clusters=True))
    assert prof["matched_count"] >= 1
    assert prof["pools"][0]["blocks_all_time"] > 20000
    assert prof["unknown_clusters_summary"] is not None


def test_q20_l2_liquid_audit_no_naive_boolean() -> None:
    liq = _assert_envelope(tools.get_l2_audit("liquid", "summary"))
    assert "is_backed" not in liq and "is_backed" not in liq["latest_reserves"]
    assert liq["latest_reserves"]["reserve_btc"] > 500
    assert liq["pegout_halts_total"] > 100
    assert len(liq["verification_boundaries"]) >= 2
    halts = _assert_envelope(tools.get_l2_audit("liquid", "halts"))
    assert len(halts["longest_pegout_halts"]) >= 5


def test_q21_l2_liquid_metrics() -> None:
    res = _assert_envelope(tools.get_metric("l2_liquid_reserves", granularity="month"))
    assert len(res["series"]) >= 12
    peg = _assert_envelope(tools.get_metric("l2_liquid_pegout_delay", granularity="month"))
    assert len(peg["series"]) >= 12


def test_q22_bips_and_funding() -> None:
    bips = _assert_envelope(tools.get_bip_status(query="340", limit=10))
    assert bips["total_bips"] >= 200 and bips["matched_count"] >= 1
    fund = _assert_envelope(tools.lookup_funding(sponsor="Brink", limit=10))
    assert fund["total_sponsors"] >= 15 and len(fund["sponsors"]) >= 1


def test_q23_ecosystem_project_repos_and_apps() -> None:
    eco = _assert_envelope(tools.lookup_ecosystem_project(query="sparrow", limit=10))
    assert eco["matched_repo_count"] >= 1
    assert eco["summary"]["total_tracked_repos"] >= 1000
    apps = _assert_envelope(tools.get_leaderboard("oss_apps", limit=10))
    assert len(apps["rows"]) == 10
    devs = _assert_envelope(tools.get_leaderboard("eco_developers_top", period="active_12m", limit=10))
    assert len(devs["rows"]) == 10


def test_q24_ecosystem_migrations_and_monthly_activity() -> None:
    mig = _assert_envelope(tools.get_metric("eco_layer_migrations"))
    assert "yearly_layer_totals" in mig and len(mig["top_flows"]) >= 10
    act = _assert_envelope(tools.get_metric("eco_monthly_activity", granularity="month"))
    assert len(act["series"]) >= 12


def test_q25_research_all_6_papers_and_coldcard() -> None:
    papers = _assert_envelope(tools.search_research())
    assert papers["count"] == 6
    pq = _assert_envelope(tools.search_research(study="pq-exposure-migration", section="summary"))
    assert pq["paper"]["arxiv"] == "2612.26891"
    cc = _assert_envelope(tools.search_research(study="coldcard-forensics", section="summary"))
    assert cc["summary"]["addresses_drained_verified"] == 4925
