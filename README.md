# Tomato Ads Intelligence

End-to-end analytics and causal inference platform investigating whether Tomato's paid restaurant advertising product (**Boost**) creates incremental business value, paired with an interactive Ads & Restaurant dashboard suite, a semantic-grounded read-only text-to-SQL AI Analyst (`POST /api/ask`), and a two-page Executive Readout PDF.

---

## 1. Key Analytical Findings

| Workstream | Finding | Evidence & Artifacts |
|---|---|---|
| **M1 — Data Quality & Marts** | `1,656,881` raw rows across 7 CSVs (`2026-04-06` to `2026-10-04`, 9 cities, `1,080` restaurants). Removed `1,200` duplicate `order_id` copies (`811,935` unique orders), normalized `13 → 9` city aliases, preserved `397` post-dedup `NULL customer_id` orders (`D-007`), and flagged `36` pre-launch clicks (`₹337.97`). | `models/staging/`, `models/intermediate/`, `models/marts/` |
| **M2 — 15 Business Questions** | Total delivered GMV = **₹438,146,397.00**; total Boost spend = **₹7,774,394.02** (`411` advertisers, CPC **₹9.6591**); overall served CTR = **2.2937%** (highest: Ahmedabad **3.3280%**); 24h click-to-order conversion = **5.2401%** (best cuisine: Pizza **5.9632%**); post-launch Boost vs. Non-Boost AOV diff = **−₹0.43** (`₹570.85` vs `₹571.28`). | `analysis/02_business_questions/` |
| **M3 — Causal Incrementality (CS-DiD)** | **Sales' 3.11x attributed ROAS overstates Boost's causal return by 3.17×.** Using Callaway–Sant'Anna staggered DiD (`411` treated vs. `669` never-treated controls, `28,080` restaurant-weeks), ATT = **+₹1,499.25/rest-wk** (`+2.71` orders/wk), total incremental GMV = **₹7,629,698.64**, yielding **Causal iROAS = 0.98x** (`0.9814x`; 95% CI `[0.70x, 1.26x]` restaurant-clustered, `[0.79x, 1.18x]` city-clustered). Pre-trends (`p = 0.3181`) and `-6w` placebo (`p = 0.1459`) pass. | `analysis/03_incrementality/` |
| **M4 — Week-21 Root Cause** | All-India GMV rose `+0.59%` (`+₹100,744`) in Week 21, masking **Kolkata's −₹391,147 (−20.74% WoW) drop** (`₹1,886,167 → ₹1,495,020`). Exact LMDI decomposition shows delivery success rate drove **86.7%** (`−₹339,282`) of the decline, isolated to an **Android `v7.4.0` × UPI payment-failure regression** (`24–29 Aug 2026`: `606/940 = 64.47%` fail rate vs. `1.29%` W20 baseline; **~₹348,880.20** direct lost GMV), resolved `30 Aug 2026` on `v7.4.1`. | `analysis/04_root_cause/` |
| **M5/M6 — Dashboards & AI Analyst** | Unified FastAPI service providing Ads-team & single-restaurant isolated dashboards, `semantic/metrics.yml`, strict SQL read-only allowlist guard (`app/api/sql_guard.py`), and `POST /api/ask` (**30/30 = 100%** evaluation pass, including original 20/20 benchmark + 10 regression checks). | `app/api/`, `semantic/metrics.yml`, `analysis/05_ai_analyst_eval/` |
| **M7 — Executive Readout** | Two-page evidence-backed Executive Readout PDF served directly at `GET /executive-readout.pdf` and stored in `docs/Tomato_Ads_Executive_Readout.pdf`. | `docs/Tomato_Ads_Executive_Readout.pdf` |

---

## 2. System Architecture

```mermaid
flowchart LR
    A["CloudFront Dataset ZIP\n(7 Raw CSVs, ~1.65M rows)"] --> B["scripts/bootstrap_db.py\n(SHA-256 + ZIP/CSV Check)"]
    B --> C["scripts/run_pipeline.py\nStaging (7) -> Intermediate (4) -> Marts (10)"]
    C --> D[("tomato_ads.duckdb\n(Read-Only at Runtime)")]
    D --> E["FastAPI Application\napp/api/main.py"]
    F["semantic/metrics.yml\n(Canonical Metric Layer)"] --> G["AI Analyst + SQL Guard\nai_analyst.py / sql_guard.py"]
    D --> G
    H["M3 CS-DiD & M4 LMDI\nPersisted Summaries"] --> G
    H --> E
    G --> E
    E --> I["GET / (Ads & Single-Restaurant UI)\nPOST /api/ask\nGET /health\nGET /executive-readout.pdf"]
```

### Analytical Data Model (14 Approved Read-Only Tables)
- **Dimensions (`4`):** `dim_cities` (`9`), `dim_restaurants` (`1,080`), `dim_campaigns` (`411`), `dim_calendar` (`1,638`)
- **Intermediate (`4`):** `int_dates` (`182`), `int_orders` (`811,935`), `int_clicks` (`804,876`), `int_attribution` (`42,176` — 24h last-click per `D-012`/`D-016`)
- **Facts (`4`):** `fct_orders` (`811,935`), `fct_ad_clicks` (`804,876`), `fct_ad_impressions` (`30,821`), `fct_sessions` (`4,920`)
- **Marts (`2`):** `mart_daily_metrics` (`1,638` city × day rows, zero fan-out), `mart_incrementality` (`1,080` restaurant pre/post summaries)

---

## 3. Reproducible Local Setup

### Prerequisites
- Python 3.11+ (tested on Python 3.12)

### Step-by-Step Setup

```bash
# 1. Create virtual environment and install dependencies
python -m venv .venv
# Linux/macOS: source .venv/bin/activate  |  Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. Bootstrap tomato_ads.duckdb automatically from official dataset URL
#    (verifies SHA-256 & CSVs, runs staging -> intermediate -> marts, removes temp ZIP/CSVs)
python scripts/bootstrap_db.py

#    (Alternative if ./Dataset/*.csv is already extracted locally:)
#    python scripts/run_pipeline.py

# 3. Re-run analytical pipelines & evaluation suite (optional — outputs are tracked in analysis/)
python analysis/02_business_questions/run_business_questions.py
python analysis/03_incrementality/run_incrementality.py
python analysis/04_root_cause/run_root_cause.py
python analysis/05_ai_analyst_eval/run_evaluation.py
python scripts/generate_executive_pdf.py

# 4. Run the full automated test suite
pytest -q

# 5. Launch the FastAPI dashboards + AI Analyst server
uvicorn app.api.main:app --host 0.0.0.0 --port 8000
```

Open:
- **Interactive Dashboards & AI Analyst UI:** `http://localhost:8000/`
- **Two-Page Executive Readout PDF:** `http://localhost:8000/executive-readout.pdf`
- **Verified Health Check:** `http://localhost:8000/health`
- **OpenAPI / Swagger Docs:** `http://localhost:8000/docs`

---

## 4. API Reference & Examples

### AI Analyst Contract (`POST /api/ask`)

- **Request:** `{"question": "<natural-language question>"}`
- **Response:** `{"answer": "<text>", "value": <number | null>, "sql": "<read-only SQL>"}` (plus optional `rows` / `metric_type` metadata for UI chart/table rendering without altering contract fields).

```bash
# 1. Direct metric (CPC)
curl -s -X POST http://localhost:8000/api/ask \
  -H "Content-Type: application/json" \
  -d '{"question": "What is the overall CPC of Boost?"}'

# 2. Multi-row dimensional breakdown (CTR by city — zero fan-out, D-002)
curl -s -X POST http://localhost:8000/api/ask \
  -H "Content-Type: application/json" \
  -d '{"question": "Show CTR by city"}'

# 3. Causal Incremental ROAS (Callaway-Sant'Anna DiD — strictly separated from attributed ROAS per D-010)
curl -s -X POST http://localhost:8000/api/ask \
  -H "Content-Type: application/json" \
  -d '{"question": "What is the causal incremental ROAS of Boost?"}'

# 4. Week-21 Kolkata root-cause verification SQL
curl -s -X POST http://localhost:8000/api/ask \
  -H "Content-Type: application/json" \
  -d '{"question": "Why did Kolkata GMV drop in week 21?"}'

# 5. Ambiguous ROAS -> clarifying question (value: null, sql: "")
curl -s -X POST http://localhost:8000/api/ask \
  -H "Content-Type: application/json" \
  -d '{"question": "What is the ROAS?"}'

# 6. Destructive SQL -> read-only refusal (value: null, sql: "")
curl -s -X POST http://localhost:8000/api/ask \
  -H "Content-Type: application/json" \
  -d '{"question": "DROP TABLE fct_orders;"}'
```

### Dashboard & Health Endpoints

- `GET /health` — Verifies `tomato_ads.duckdb` exists, opens in `read_only=True` mode, and contains all 14 populated analytical tables (returns HTTP `200` when valid, HTTP `503` with missing/empty table diagnostics otherwise).
- `GET /api/dashboard/ads` — Ads-team KPIs, 9-city performance, 26-week performance trends, 411-campaign budget utilization (`36.32%`), Attributed vs. Causal iROAS comparison with 95% CIs, and Week-21 Kolkata incident decomposition.
- `GET /api/restaurants` — Directory identifiers (`restaurant_id`, `name`, `city`, `cuisine`, `has_boost_campaign`) for populating the single-restaurant selector without exposing peer performance metrics.
- `GET /api/dashboard/restaurant?restaurant_id=RCHE093` — Single-restaurant isolated metrics (`ad_spend`, `impressions`, `clicks`, `orders`, `gmv`, `ctr`, `conversion_rate`, `attributed_roas`) and 26-week trajectory.
  > **Access Control Note:** Because assessment deliverables must be accessible without login, single-restaurant scoping uses demonstration-level query filtering (`WHERE restaurant_id = ?`) rather than authenticated multi-tenant session control.
- `GET /executive-readout.pdf` — Serves `docs/Tomato_Ads_Executive_Readout.pdf` inline.

---

## 6. Bonus Analytics Pages

Two independent, navigable analytical pages are integrated into the existing FastAPI application (no new application, database, or deployment; public access without login):

- **Budget Optimizer** (`GET /budget-optimizer`, `POST /api/optimizer/run`, `GET /api/optimizer/summary`): a scenario-based constrained budget allocation simulator that recommends how to reallocate Boost budget across the 411 campaigns to maximize estimated incremental GMV rather than attributed ROAS. Because the dataset provides only portfolio-level causal incrementality (CS-DiD iROAS ~0.98x, 95% CI [0.70x, 1.26x]) and no campaign-level causal estimates, campaign-level attributed returns are deflated to a causal scale using the portfolio ratio and explicitly labelled as an approximation. Feasibility is enforced: `minimum_feasible_budget = sum(lower_bounds)` and `maximum_feasible_budget = sum(upper_bounds)` are computed per campaign and requests outside that window are rejected (no silently partial allocation); feasible budgets are reconciled exactly to the requested total. "Current allocation" is the scheduled flight budget proxy (`daily_budget_inr x campaign_duration_days`), distinct from actual historical spend. Includes KPIs, optimization controls (total budget, max increase/decrease, min allocation, objective, city filter), current-vs-recommended charts, allocation table, scenario comparison, sensitivity analysis, and assumptions/limitations.
- **Forecast & Uncertainty** (`GET /forecast-uncertainty`, `POST /api/forecast/run`, `GET /api/forecast/summary`, `GET /api/forecast/model-comparison`): weekly forecasting of delivered GMV, orders, or ad spend with 80% and 95% prediction intervals. Built on the validated `mart_daily_metrics` mart (26 weekly observations, 6 Apr – 4 Oct 2026). Because the series is too short for reliable seasonal estimation, Naive/Drift/SES/Holt are compared by rolling-origin cross-validation and the best is selected; prediction intervals come from a sequential centred residual-bootstrap that propagates simulated observations through model state so uncertainty accumulates across the horizon. The point forecast is reported separately and is not guaranteed to lie inside the empirical percentile intervals (guaranteed ordering: lo95 <= lo80 <= hi80 <= hi95); intervals describe uncertainty rather than guaranteeing coverage. Forecasts are descriptive extrapolations, not causal estimates.

Both pages are reachable from the primary navigation sidebar under "Decision Intelligence" and share the existing dashboard design system.

---

## 5. Self-Sufficient Docker & Render Deployment

The `Dockerfile` is completely self-sufficient and does **not** rely on host volume mounts or custom Render build commands:
1. During `docker build`, `scripts/bootstrap_db.py` downloads the official dataset archive (`https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832535136-tomato_ads_v1.zip`), verifies SHA-256 and all 7 CSVs, executes `scripts/run_pipeline.py` to build `/app/tomato_ads.duckdb`, verifies all 14 analytical tables, and deletes the temporary ZIP and raw CSVs in the same image layer.
2. At container startup, `scripts/bootstrap_db.py` verifies `/app/tomato_ads.duckdb` in read-only mode (skipping rebuild if already valid, or bootstrapping automatically if `TOMATO_DB_PATH` points to an uninitialized path) before launching `uvicorn`.

```bash
# Build self-sufficient image and run without any host mounts
docker build -t tomato-ads-intelligence:local .
docker run -d --name tomato-ads-local -p 8000:8000 tomato-ads-intelligence:local
curl http://localhost:8000/health
```

For step-by-step cloud deployment instructions on **Render**, see [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

---

## 7. Repository Documentation Map

- [AGENTS.md](AGENTS.md) — Operating principles and exact `/api/ask` contract
- [docs/PROJECT_BRIEF.md](docs/PROJECT_BRIEF.md) — Assessment requirements and scoring rubric
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — System design and model lineage
- [docs/DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md) — Source, intermediate, and mart schemas
- [docs/METRIC_DEFINITIONS.md](docs/METRIC_DEFINITIONS.md) — Canonical definitions & ambiguity register
- [docs/ANALYTICAL_METHODOLOGY.md](docs/ANALYTICAL_METHODOLOGY.md) — CS-DiD & LMDI statistical methodology
- [docs/DECISIONS.md](docs/DECISIONS.md) — Recorded architectural and analytical decisions (`D-001`–`D-022`)
- [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) — Docker and Render deployment guide
- [project-management/PROJECT_LEDGER.md](project-management/PROJECT_LEDGER.md) — Complete engineering ledger
