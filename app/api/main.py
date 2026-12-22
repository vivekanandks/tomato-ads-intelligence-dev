"""FastAPI application for Tomato Ads Intelligence (M5).

Serves:
  - POST /api/ask            -> {"answer": "...", "value": <num|null>, "sql": "..."}
  - GET  /health             -> health check
  - GET  /api/metrics        -> semantic YAML metric definitions
  - GET  /api/dashboard/ads  -> Ads-team dashboard JSON
  - GET  /api/dashboard/restaurant -> Restaurant-facing dashboard JSON (filterable)
  - GET  /                   -> Interactive HTML Ads & Restaurant Dashboards + AI Analyst UI
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import duckdb
from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from app.api.ai_analyst import ask_analyst, load_semantic_layer


REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DB_PATH = REPO_ROOT / "tomato_ads.duckdb"
M3_SUMMARY_PATH = REPO_ROOT / "analysis" / "03_incrementality" / "incrementality_summary.json"
M4_SUMMARY_PATH = REPO_ROOT / "analysis" / "04_root_cause" / "root_cause_summary.json"

app = FastAPI(
    title="Tomato Ads Intelligence API",
    version="1.0.0",
    description="Read-only AI Analyst and Ads/Restaurant dashboards for Tomato Boost.",
)


class AskRequest(BaseModel):
    question: str


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "database": "read_only"}


@app.post("/api/ask")
def api_ask(req: AskRequest) -> dict[str, Any]:
    """Exact required hook: POST /api/ask -> {"answer", "value", "sql"}."""
    return ask_analyst(req.question)


@app.get("/api/metrics")
def api_metrics() -> dict[str, Any]:
    return load_semantic_layer()


@app.get("/api/dashboard/ads")
def dashboard_ads() -> dict[str, Any]:
    con = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        kpis = con.execute("""
            SELECT
                (SELECT SUM(impressions) FROM fct_ad_impressions) AS impressions,
                (SELECT COUNT(*) FROM fct_ad_clicks) AS clicks,
                ROUND((SELECT SUM(cost_inr) FROM fct_ad_clicks), 2) AS ad_spend,
                (SELECT COUNT(DISTINCT order_id) FROM int_attribution) AS attributed_orders,
                ROUND((SELECT SUM(order_delivered_gmv) FROM int_attribution), 2) AS attributed_gmv,
                (SELECT COUNT(DISTINCT restaurant_id) FROM dim_campaigns) AS active_restaurants
        """).fetchone()
        impressions, clicks, ad_spend, attr_orders, attr_gmv, active_rest = kpis
        by_city = con.execute("""
            WITH o AS (SELECT city_standardized AS city, ROUND(SUM(delivered_gmv), 2) AS gmv FROM fct_orders WHERE status='delivered' GROUP BY 1),
                 c AS (SELECT restaurant_city AS city, COUNT(*) AS clicks, ROUND(SUM(cost_inr), 2) AS spend FROM fct_ad_clicks GROUP BY 1),
                 i AS (SELECT restaurant_city AS city, SUM(impressions) AS impressions FROM fct_ad_impressions GROUP BY 1),
                 a AS (SELECT o.city_standardized AS city, COUNT(DISTINCT attr.order_id) AS attr_orders, ROUND(SUM(attr.order_delivered_gmv), 2) AS attr_gmv
                       FROM int_attribution attr JOIN fct_orders o ON attr.order_id = o.order_id GROUP BY 1)
            SELECT o.city, o.gmv, i.impressions, c.clicks, c.spend,
                   ROUND(CAST(c.clicks AS DOUBLE) / i.impressions, 5) AS ctr,
                   a.attr_orders, a.attr_gmv,
                   ROUND(a.attr_gmv / c.spend, 3) AS attributed_roas
            FROM o JOIN c ON o.city=c.city JOIN i ON o.city=i.city JOIN a ON o.city=a.city
            ORDER BY c.spend DESC
        """).fetchdf().to_dict(orient="records")
        top_restaurants = con.execute("""
            SELECT c.restaurant_id, r.name, r.city, r.cuisine,
                   COUNT(*) AS clicks, ROUND(SUM(c.cost_inr), 2) AS spend
            FROM fct_ad_clicks c JOIN dim_restaurants r ON c.restaurant_id = r.restaurant_id
            GROUP BY 1, 2, 3, 4 ORDER BY spend DESC LIMIT 10
        """).fetchdf().to_dict(orient="records")
    finally:
        con.close()

    m3 = json.loads(M3_SUMMARY_PATH.read_text(encoding="utf-8")) if M3_SUMMARY_PATH.exists() else {}
    return {
        "kpis": {
            "impressions": int(impressions),
            "clicks": int(clicks),
            "ctr": round(clicks / impressions, 6),
            "ad_spend": float(ad_spend),
            "attributed_orders": int(attr_orders),
            "attributed_gmv": float(attr_gmv),
            "attributed_roas": round(attr_gmv / ad_spend, 4),
            "incremental_gmv": round(float(m3.get("incremental_gmv", 0)), 2),
            "incremental_orders": round(float(m3.get("incremental_orders", 0)), 0),
            "incremental_roas": round(float(m3.get("incremental_roas", 0)), 4),
            "incremental_roas_ci_95": [
                round(float(m3.get("incremental_roas_ci_low", 0)), 4),
                round(float(m3.get("incremental_roas_ci_high", 0)), 4),
            ],
            "active_restaurants": int(active_rest),
        },
        "by_city": by_city,
        "top_restaurants": top_restaurants,
    }


@app.get("/api/dashboard/restaurant")
def dashboard_restaurant(
    city: str | None = Query(default=None),
    boost_only: bool = Query(default=False),
) -> dict[str, Any]:
    con = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        filters = []
        if city:
            safe_city = city.replace("'", "''")
            filters.append(f"m.city = '{safe_city}'")
        if boost_only:
            filters.append("m.is_treated = TRUE")
        where = f"WHERE {' AND '.join(filters)}" if filters else ""
        rows = con.execute(f"""
            SELECT m.restaurant_id, r.name, m.city, r.cuisine, m.is_treated,
                   m.total_orders,
                   ROUND(COALESCE(m.pre_gmv, 0) + COALESCE(m.post_gmv, 0), 2) AS total_gmv,
                   ROUND(COALESCE(m.pre_spend, 0) + COALESCE(m.post_spend, 0), 2) AS ad_spend,
                   COALESCE(m.attributed_orders, 0) AS attributed_orders,
                   ROUND(COALESCE(m.attributed_gmv, 0), 2) AS attributed_gmv,
                   ROUND(m.campaign_attributed_roas, 3) AS attributed_roas
            FROM mart_incrementality m
            JOIN dim_restaurants r ON m.restaurant_id = r.restaurant_id
            {where}
            ORDER BY total_gmv DESC
            LIMIT 50
        """).fetchdf().to_dict(orient="records")
        summary = con.execute(f"""
            SELECT
                m.is_treated,
                COUNT(*) AS restaurants,
                ROUND(SUM(COALESCE(m.pre_gmv, 0) + COALESCE(m.post_gmv, 0)), 2) AS total_gmv,
                SUM(m.total_orders) AS total_orders,
                ROUND(SUM(COALESCE(m.pre_gmv, 0) + COALESCE(m.post_gmv, 0)) / NULLIF(SUM(m.pre_delivered_orders + m.post_delivered_orders), 0), 2) AS aov
            FROM mart_incrementality m
            {where}
            GROUP BY 1 ORDER BY 1 DESC
        """).fetchdf().to_dict(orient="records")
    finally:
        con.close()
    return {"summary": summary, "restaurants": rows}


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>Tomato Ads Intelligence</title>
  <style>
    body { font-family: system-ui, -apple-system, sans-serif; margin: 0; background: #f6f7fb; color: #1f2937; }
    header { background: #111827; color: #fff; padding: 18px 28px; display: flex; justify-content: space-between; align-items: center; }
    main { max-width: 1180px; margin: 24px auto; padding: 0 20px; }
    .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 14px; margin-bottom: 20px; }
    .card { background: #fff; border-radius: 10px; padding: 16px; box-shadow: 0 1px 3px rgba(0,0,0,0.08); }
    .label { font-size: 12px; color: #6b7280; text-transform: uppercase; letter-spacing: .04em; }
    .val { font-size: 24px; font-weight: 700; margin-top: 6px; }
    .warn { color: #b45309; } .good { color: #047857; }
    table { width: 100%; border-collapse: collapse; font-size: 13px; }
    th, td { text-align: left; padding: 8px 10px; border-bottom: 1px solid #e5e7eb; }
    th { background: #f9fafb; }
    .ask { display: flex; gap: 8px; margin: 12px 0; }
    input[type=text] { flex: 1; padding: 10px; border: 1px solid #d1d5db; border-radius: 8px; }
    button { background: #e11d48; color: #fff; border: 0; border-radius: 8px; padding: 10px 16px; font-weight: 600; cursor: pointer; }
    pre { background: #111827; color: #e5e7eb; padding: 12px; border-radius: 8px; overflow-x: auto; font-size: 12px; }
  </style>
</head>
<body>
  <header>
    <div><strong>Tomato Ads Intelligence</strong> — Boost Incrementality Platform</div>
    <div style="font-size:13px;opacity:.8">Read-only DuckDB • Callaway–Sant'Anna DiD • POST /api/ask</div>
  </header>
  <main>
    <div class="grid" id="kpis"></div>
    <div class="card" style="margin-bottom:20px;">
      <h3 style="margin-top:0">AI Analyst (Read-Only Text-to-SQL)</h3>
      <div class="ask">
        <input id="q" type="text" placeholder="Ask e.g. What is the incremental ROAS? or Why did Kolkata drop in week 21?" />
        <button onclick="ask()">Ask</button>
      </div>
      <div id="ans" style="font-size:14px;margin-top:8px;"></div>
      <pre id="sqlbox" style="display:none;"></pre>
    </div>
    <div class="card" style="margin-bottom:20px;">
      <h3 style="margin-top:0">Ads Team — Performance by City</h3>
      <table id="cityTbl"></table>
    </div>
    <div class="card">
      <h3 style="margin-top:0">Restaurant Dashboard — Boost vs Non-Boost Summary</h3>
      <table id="restTbl"></table>
    </div>
  </main>
  <script>
    async function load() {
      const ads = await (await fetch('/api/dashboard/ads')).json();
      const k = ads.kpis;
      document.getElementById('kpis').innerHTML = [
        ['Ad Spend', '₹' + k.ad_spend.toLocaleString()],
        ['CTR (Served)', (k.ctr*100).toFixed(2) + '%'],
        ['Attributed ROAS (Sales)', k.attributed_roas.toFixed(2) + 'x', 'warn'],
        ['Causal Incremental ROAS', k.incremental_roas.toFixed(2) + 'x (CI ' + k.incremental_roas_ci_95[0].toFixed(2) + '–' + k.incremental_roas_ci_95[1].toFixed(2) + 'x)', 'good'],
        ['Incremental GMV', '₹' + Math.round(k.incremental_gmv).toLocaleString()],
        ['Incremental Orders', Math.round(k.incremental_orders).toLocaleString()]
      ].map(([l,v,c]) => `<div class="card"><div class="label">${l}</div><div class="val ${c||''}">${v}</div></div>`).join('');
      document.getElementById('cityTbl').innerHTML =
        '<tr><th>City</th><th>GMV</th><th>Impressions</th><th>Clicks</th><th>CTR</th><th>Spend</th><th>Attributed ROAS</th></tr>' +
        ads.by_city.map(r => `<tr><td>${r.city}</td><td>₹${r.gmv.toLocaleString()}</td><td>${r.impressions.toLocaleString()}</td><td>${r.clicks.toLocaleString()}</td><td>${(r.ctr*100).toFixed(2)}%</td><td>₹${r.spend.toLocaleString()}</td><td>${r.attributed_roas.toFixed(2)}x</td></tr>`).join('');
      const rest = await (await fetch('/api/dashboard/restaurant')).json();
      document.getElementById('restTbl').innerHTML =
        '<tr><th>Segment</th><th>Restaurants</th><th>Total Orders</th><th>Total GMV</th><th>AOV</th></tr>' +
        rest.summary.map(r => `<tr><td>${r.is_treated ? 'Boost (Treated)' : 'Non-Boost (Control)'}</td><td>${r.restaurants}</td><td>${r.total_orders.toLocaleString()}</td><td>₹${r.total_gmv.toLocaleString()}</td><td>₹${r.aov.toFixed(2)}</td></tr>`).join('');
    }
    async function ask() {
      const q = document.getElementById('q').value;
      const res = await (await fetch('/api/ask', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({question:q})})).json();
      document.getElementById('ans').innerHTML = '<strong>Answer:</strong> ' + res.answer;
      const sb = document.getElementById('sqlbox');
      if (res.sql) { sb.style.display = 'block'; sb.textContent = res.sql; } else { sb.style.display = 'none'; }
    }
    load();
  </script>
</body>
</html>"""
