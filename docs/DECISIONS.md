# Decisions Log — Tomato Ads Intelligence

All metric, architectural, and analytical decisions are recorded here with
rationale. This file is updated whenever a decision is made or reversed.

## Decision D-001: GMV Definition
**Decision:** GMV = items_value_inr + delivery_fee_inr − discount_inr for delivered orders only.
**Rationale:** Delivery fee is platform revenue; discount reduces customer-paid value. Only delivered orders represent completed transactions.
**Source:** metric_spec.md ambiguity #1.
**Date:** 21 Dec 2026
**Status:** Adopted

## Decision D-002: CTR Denominator
**Decision:** CTR = clicks / impressions (total served), not viewable_impressions.
**Rationale:** Spec says "impressions" not "viewable_impressions". Sensitivity analysis will test viewable denominator.
**Source:** metric_spec.md ambiguity #3.
**Date:** 21 Dec 2026
**Status:** Adopted

## Decision D-003: Conversion Rate Definition
**Decision:** Conversion rate = attributed delivered orders / clicks, with 24-hour attribution window, same customer_id + same restaurant_id.
**Rationale:** Spec does not define attribution window. 24h is industry-standard for food delivery.
**Source:** metric_spec.md ambiguities #4, #6.
**Date:** 21 Dec 2026
**Status:** Adopted

## Decision D-004: Attributed ROAS Definition
**Decision:** Attributed ROAS = attributed GMV / ad spend, where attributed GMV comes from orders attributed per D-003.
**Rationale:** "Revenue from orders driven by ads" means attributed orders only, distinct from incremental ROAS.
**Source:** metric_spec.md ambiguity #5.
**Date:** 21 Dec 2026
**Status:** Adopted

## Decision D-005: City Normalization
**Decision:** Normalize orders.csv city aliases to 9 canonical cities: Bombay→Mumbai, New Delhi→Delhi, Calcutta→Kolkata, Bangalore→Bengaluru.
**Rationale:** orders.csv uses 13 city variants; other tables use 9 canonical. Cross-table joins require normalization.
**Source:** Data audit finding.
**Date:** 21 Dec 2026
**Status:** Adopted

## Decision D-006: Duplicate Order Handling
**Decision:** Deduplicate orders by order_id, keeping one row. 1,195 exact duplicates removed; 5 non-exact duplicates require manual review.
**Rationale:** Duplicate order_ids would inflate GMV and order counts. Exact duplicates are safe to dedupe.
**Source:** Data audit finding (1,200 duplicate order_ids).
**Date:** 21 Dec 2026
**Status:** Adopted

## Decision D-007: Missing Customer_ID
**Decision:** 400 orders with missing customer_id are excluded from customer-level attribution (Q15) but included in aggregate metrics.
**Rationale:** Cannot attribute orders without customer_id. Excluding only from customer-specific analysis preserves aggregate accuracy.
**Source:** Data audit finding.
**Date:** 21 Dec 2026
**Status:** Adopted

## Decision D-008: Week Definition
**Decision:** Week 1 = 2026-04-06 to 2026-04-12 (dataset start, Monday). Week N = consecutive 7-day windows. Week 21 ≈ 2026-08-24 to 2026-08-30.
**Rationale:** Spec says "Week: a calendar week" but doesn't define week 1. Dataset starts on a Monday; using dataset start is reproducible.
**Source:** metric_spec.md ambiguity #9.
**Date:** 21 Dec 2026
**Status:** Adopted

## Decision D-009: Treatment Unit for DiD
**Decision:** Treatment unit = restaurant. City-level staggered rollout defines when restaurants become eligible; individual restaurant adoption = campaign start_date.
**Rationale:** README says "Restaurants chose whether to buy it" — self-selection at restaurant level within cities.
**Source:** Dataset README.
**Date:** 21 Dec 2026
**Status:** Adopted

## Decision D-010: Attributed vs. Incremental Separation
**Decision:** Attributed ROAS and incremental ROAS are strictly separated in all SQL, Python, dashboards, and AI Analyst semantic YAML.
**Rationale:** Handoff explicitly requires: "Keep attributed ROAS and incremental ROAS separate everywhere. Never label attributed sales as incremental sales."
**Source:** Handoff Section 3.2.
**Date:** 21 Dec 2026
**Status:** Adopted

## Decision D-011: Staging Pipeline Design
**Decision:** Staging models implemented as DuckDB SQL (`models/staging/stg_*.sql`) executed by `scripts/run_pipeline.py`. Orders deduplicated by `order_id` keeping one row (1,195 exact + 5 near-duplicates resolved deterministically preferring non-null customer_id). City aliases normalized via `city_standardized` field while preserving original `city`. Missing `customer_id` retained (not imputed). `festival_name` preserved as-is (structural missingness on non-festival days). Near-duplicate order IDs logged in `stg_orders_duplicate_audit` for traceability.
**Rationale:** Follows dbt-style staging pattern from ARCHITECTURE.md. Honors all data-quality investigation findings (analysis/r/outputs/). Deterministic dedup ordering ensures reproducibility. Audit trail preserves transparency for the 5 near-duplicate IDs requiring review.
**Source:** Data quality investigation report (analysis/r/outputs/Data_Quality_Investigation_Report.md).
**Date:** 22 Dec 2026
**Status:** Adopted

## Decision D-012: Attribution Policy (int_attribution)
**Decision:** Last-click attribution within a configurable window. Each order is attributed to at most one click — the most recent qualifying click (by click_ts) within the attribution window that matches on customer_id, restaurant_id, and temporal ordering. One click may attribute to multiple orders. Attribution window default is 24 hours (per D-003), defined once in a `config` CTE for sensitivity analysis (1h, 6h, 24h, 48h).
**Rationale:** Last-click is a simple, deterministic, industry-standard operational default. The metric spec (D-003) defines the matching criteria (same customer_id + same restaurant_id + 24h window) and delivered-only GMV but does not specify the multi-match policy. Last-click avoids arbitrary first-click selection and is reproducible.
**Source:** METRIC_DEFINITIONS.md (ambiguity #4, #6), D-003.
**Date:** 22 Dec 2026
**Status:** Proposed (pending approval — see PD-05)

## Decision D-013: Intermediate Model Design
**Decision:** Four intermediate models (`int_dates`, `int_orders`, `int_clicks`, `int_attribution`) implemented as DuckDB SQL under `models/intermediate/`, executed by `scripts/run_pipeline.py` in dependency order (int_dates → int_orders → int_clicks → int_attribution). Each model preserves its source grain with no unexplained row loss. int_clicks joins to campaigns/restaurants via 1:1 FKs (no fan-out). int_attribution output grain is one row per attributed click→order pair.
**Rationale:** Follows dbt-style intermediate layer from ARCHITECTURE.md. Dependency-ordered execution ensures referential integrity between models. Reconciliation tests validate row counts at each tier.
**Source:** ARCHITECTURE.md intermediate model specifications.
**Date:** 22 Dec 2026
**Status:** Adopted

## Decision D-014: Project Week Numbering
**Decision:** Project-specific week numbering implemented in int_dates: Week 1 = 2026-04-06 to 2026-04-12 (dataset start, Monday), Week N = consecutive 7-day windows. Week 20 = 2026-08-17 to 2026-08-23; Week 21 = 2026-08-24 to 2026-08-30. Not ISO week numbering.
**Rationale:** Matches D-008 and METRIC_DEFINITIONS.md (ambiguity #9). Dataset starts on a Monday; using dataset start as Week 1 is reproducible. Validated against Week 20 and Week 21 boundaries in tests.
**Source:** D-008, METRIC_DEFINITIONS.md ambiguity #9.
**Date:** 22 Dec 2026
**Status:** Adopted

## Decision D-015: M1.3 Mart Layer Design & Click Boundary Fix
**Decision:** Ten mart models implemented under `models/marts/`: four dimensions (`dim_cities`, `dim_restaurants`, `dim_campaigns`, `dim_calendar`), four facts (`fct_orders`, `fct_ad_clicks`, `fct_ad_impressions`, `fct_sessions`), and two analytical marts (`mart_daily_metrics`, `mart_incrementality`). Key rules:
- `fct_ad_clicks` flags `is_pre_launch` (`click_date < boost_launch_date`, 36 clicks, ₹337.97), `is_before_campaign_start` (`click_date < campaign_start_date`, 368 clicks total), and `is_campaign_attributable` (comparing `DATE` not raw `TIMESTAMP` against `campaign_end_date` so 10,896 clicks on `campaign_end_date` are classified properly; 804,508 in-flight clicks).
- `mart_daily_metrics` aggregates each fact (orders, sessions, clicks, impressions, attribution) separately to `(city, date)` before left-joining onto `dim_calendar` to prevent join fan-out. Includes both `attributed_orders`/`attributed_gmv` (all clicks) and `campaign_attributed_orders`/`campaign_attributed_gmv` (in-flight clicks only).
- `mart_incrementality` is a **descriptive** restaurant-level pre/post table (411 treated, 669 control; verified 1:1 campaign-to-restaurant) supporting M3 DiD estimation. Contains raw differences only — no causal claims or CIs until M3 (PD-01 pending).
- `dim_calendar` (city × day, 1,638 rows) is used in place of the earlier planned `dim_dates` name; calendar-date grain (182 rows) remains available in `int_dates`.
**Rationale:** Fixes the draft `mart_incrementality` ambiguous column BinderException and the `fct_ad_clicks` timestamp-vs-date boundary bug. Ensures zero fan-out and full source-to-mart reconciliation.
**Source:** M1.3 handover requirements, automated profiling, `tests/test_marts.py`.
**Date:** 22 Dec 2026
**Status:** Adopted

## Decision D-016: Resolution of PD-01 (CS-DiD Estimator) & PD-05 (Last-Click Attribution Policy)
**Decision:**
- **PD-01 resolved:** Adopt **Callaway–Sant'Anna (2021) group-time ATT(`g, t`)** with never-treated controls (`669` restaurants) on a balanced restaurant × project_week panel (`1,080 × 26 = 28,080` rows), universal base period `g − 1`, restaurant-clustered influence-function SEs (primary) plus city-clustered / wild-cluster bootstrap SEs (9 clusters caveat `UQ-02`). TWFE is retained as a diagnostic only.
- **PD-05 resolved:** Adopt **last-click attribution (24h window, `D-012`)** as the operational canonical policy for descriptive attributed metrics (reproducing Sales' `3.11x` attributed ROAS in Q06), strictly separated from causal incremental ROAS (`0.98x`, 95% CI `[0.70x, 1.26x]`, `D-010`).
**Rationale:** 6 staggered cohorts across 2 rollout waves make conventional TWFE vulnerable to negative weighting. Pre-trends pass cleanly (GMV Wald `p = 0.3181`; Orders Wald `p = 0.3618`) and placebo test passes (`p = 0.1459`).
**Source:** `analysis/03_incrementality/run_incrementality.py`, `analysis/03_incrementality/M3_Incrementality_Report.md`.
**Date:** 22 Dec 2026
**Status:** Adopted

## Decision D-017: Deployment Platform (`PD-04` Resolved)
**Decision:** Containerized FastAPI application (`Dockerfile`, `Procfile`) serving unified Ads/Restaurant dashboards, health check, semantic layer, and `POST /api/ask` AI Analyst on **Render** (free/low-cost web service, HTTPS, no login required).
**Rationale:** Zero extra runtime dependencies beyond the existing FastAPI/DuckDB stack; single container simplifies deployment and keeps `tomato_ads.duckdb` strictly read-only.
**Source:** `docs/DEPLOYMENT.md`, `Dockerfile`.
**Date:** 22 Dec 2026
**Status:** Adopted

## Decision D-018: AI Analyst SQL/Answer Consistency & City-Level CTR Breakdown
**Decision:**
- **Issue A (City-level CTR):** Added dedicated city-level CTR breakdown intent (`by city`, `city-wise`, `city-level`, `per city`, `across all cities`, etc.) that aggregates `fct_ad_clicks` and `fct_ad_impressions` independently before joining (zero fan-out, D-002 total served impressions), returning all 9 canonical cities in `answer` and `rows` with `value=None` (multi-row breakdown), while preserving highest-CTR-city (`0.03328`) and overall CTR (`0.022937`).
- **Issue B (Causal iROAS SQL provenance):** Replaced the mismatched attributed-ROAS reference SQL on causal incrementality queries with transparent, executable read-only CTE SQL combining the persisted M3 Callaway–Sant'Anna ATT (`analysis/03_incrementality/incrementality_summary.json`, explicit `provenance` column, `CAST(... AS DOUBLE)` to avoid DuckDB `DECIMAL(18)` overflow) with live `mart_incrementality` cohort counts (`411` treated / `669` control) and live `fct_ad_clicks` total ad spend (`₹7,774,394.02`) to compute `0.9814x`, restaurant-clustered 95% CI `[0.7015x, 1.2613x]`, and city-clustered 95% CI `[0.7851x, 1.1777x]`. Attributed GMV is never substituted for incremental GMV (`D-010`).
- **Issue C (Kolkata root-cause SQL):** Expanded the Week-21 Kolkata root-cause intent (including hyphenated `Week-21` / `decline` phrasings) and SQL to independently compute Week-20 UPI baseline (`1.29%`), WoW GMV change (`−₹391,147.00`, `−20.74%`), Android `7.4.0` × UPI attempts (`940`), failures (`606`), failure rate (`64.47%`), date bounds (`2026-08-24`–`2026-08-29`), excess failures (`593.9`), direct lost GMV (`₹348,880.20`), and comparison segments across both UPI versions/platforms (`Android 7.4.1` on `2026-08-30` at `1.92%`, `Android 7.3.5`, `iOS 7.3.4`, `web`) and non-UPI payment methods on `Android 7.4.0` (`COD`, `card`, `wallet`).
**Rationale:** Ensures every AI Analyst response is backed by read-only SQL that genuinely executes and matches `value` and `answer` without altering established M2–M4 analytical methodology.
**Source:** `app/api/ai_analyst.py`, `semantic/metrics.yml`, `tests/test_ai_analyst_regressions.py`, `analysis/05_ai_analyst_eval/run_evaluation.py`.
**Date:** 23 Dec 2026
**Status:** Adopted

## Decision D-019: Self-Sufficient Docker Bootstrap, Single-Restaurant Dashboard Isolation, & Extended AI Analyst Coverage
**Decision:**
- **Self-sufficient Docker bootstrap (`scripts/bootstrap_db.py`, `Dockerfile`):** Because `.gitignore`/`.dockerignore` exclude raw CSVs and `.duckdb` binaries, `scripts/bootstrap_db.py` verifies or builds `tomato_ads.duckdb` from the official CloudFront archive (verifying SHA-256 `64647657...520e`, ZIP integrity, and all 7 CSVs, executing `scripts/run_pipeline.py` atomically, verifying all 14 analytical tables, and deleting temporary ZIP/CSVs). Invoked both at `docker build` (`BOOTSTRAP_AT_BUILD=true`, cached layer) and container `CMD` startup (skipping rebuild if already valid; failing non-zero with `[BOOTSTRAP ERROR]` on error). `GET /health` actively verifies database readability and all 14 required tables (`HTTP 200` vs `HTTP 503`).
- **Single-restaurant dashboard isolation (`GET /api/restaurants`, `GET /api/dashboard/restaurant`):** Replaced the multi-restaurant listing in the restaurant-facing view with a directory-only selector (`GET /api/restaurants`, identifiers only) and parameterized single-restaurant metric queries (`WHERE restaurant_id = ?`) returning ad spend, impressions, clicks, orders, GMV, CTR, conversion rate, attributed ROAS, and 26-week trend for one restaurant only. Documented explicitly as demonstration-level filtering for login-free submission review, not authenticated multi-tenant production access control.
- **Extended AI Analyst & dashboard rubric closure:** Added Q9 Boost pre/post-launch & Boost vs. Non-Boost AOV (`-10.47` / `-0.43` INR), CPC (`9.6591` INR), dimensional breakdowns (`city`, `cuisine`, `platform`, `payment_method`, `week`, `month`), time/segment filters, semantic grain refusals (e.g. `CTR by payment method`), inline SVG chart + table rendering in `GET /` (preserving the exact `POST /api/ask` contract), Ads-dashboard weekly trends, campaign budget utilization (`36.32%`), Attributed vs. Causal iROAS CI panel, Week-21 incident summary, `GET /executive-readout.pdf`, and `pytest.ini`.
**Rationale:** Closes all deployment, restaurant-isolation, AI Analyst coverage, visual charting, and submission-readiness rubric items without altering M1–M4 calculations or adding external dependencies.
**Source:** `scripts/bootstrap_db.py`, `Dockerfile`, `app/api/main.py`, `app/api/ai_analyst.py`, `pytest.ini`, `tests/test_phase1_bootstrap.py`–`tests/test_phase5_submission.py`.
**Date:** 23 Dec 2026
**Status:** Adopted

## Decision D-020: Experimental Governed Hybrid Nemotron AI Analyst & Dashboard Metric Reconciliation (experimental branch only)
**Branch:** `experiment/nemotron-hybrid-ai-analyst` (not merged into `feature/complete-platform-m2-m8` or `master`).
**Decision:**
- **Hybrid routing behind a feature flag:** `AI_ANALYST_LLM_ENABLED` (default `false`). When disabled, `ask_analyst` is byte-for-byte the deterministic engine and never contacts a model. When enabled, destructive/injection/competitor/out-of-range prompts and canonical single-intent questions stay deterministic; only multi-clause, multi-metric, multi-city, restaurant-ID, follow-up, and interpretation questions (`should_use_nemotron`) go to `nvidia/nemotron-3.5-super-vl-120b-a12b` through the existing LiteLLM gateway (`AI_ANALYST_LLM_BASE_URL`, default `http://127.0.0.1:4000/v1`).
- **Two-pass governed flow & statistical prose validation (`app/api/nemotron_reasoner.py`):** Pass 1 returns a JSON plan (`query`/`clarify`/`refuse`). Every SQL statement must pass `validate_semantic_sql` before read-only DuckDB execution. Pass 2 writes the explanation using only the executed rows plus M3/M4 summaries read from the persisted JSON artifacts, and passes through deterministic `validate_statistical_explanation` (distinguishing `H0: iROAS = 0.0x` zero incremental effect — rejected by `[0.7015x, 1.2613x]`, `p = 6.32e-12` — from `H0: iROAS = 1.0x` gross GMV break-even — not rejected; blocking unsupported statistical-significance claims on descriptive queries; and blocking correlation-as-causation overclaims, with deterministic statistical repair if violated). `value` is always taken from DuckDB results, never from model text. Gateway errors, malformed JSON, and governance rejections fall back to the deterministic engine (`fallback_used=true`, with a redacted reason).
- **Semantic SQL governance (`app/api/sql_guard.py`):** The existing read-only checks stay in place. On top of them: a 14-table/column allowlist (enforced per isolated `SELECT` scope across `FROM`, `JOIN`, comma-joins, quoted identifiers, schema-qualified names, nested CTEs, and subqueries), recursive-CTE and system-catalog blocks, and a DuckDB read-only `EXPLAIN` binder check. Semantic rules enforced: ratio-of-sums (no `AVG`/`MEDIAN`/`QUANTILE`/`SUM` over pre-computed ratio columns, nested expressions, or CTE ratio aliases); zero multi-fact fan-out (`D-015` across direct joins, comma-joins, unaggregated pass-through CTEs, and derived subqueries); `D-001` delivered GMV (including nested expressions and pass-through CTEs); `D-002` total-served CTR denominator (including CTE-preaggregated `viewable_impressions`); and `D-010` causal-vs-attributed separation (blocking attributed/raw-lift columns directly or via tainted CTEs/aliases, and requiring a literal-stripped `m3_cs_did_estimate` provenance CTE).
- **Credentials:** Read only from the process environment (`AI_ANALYST_LLM_API_KEY` or `NVIDIA_GATEWAY_API_KEY` = LiteLLM gateway master key). Application code never reads `$HOME\.config\nvidia\agent.env`. The upstream `NVIDIA_API_KEY` stays inside LiteLLM. All errors and answers pass through `redact_secrets`. `GET /api/analyst/status` exposes only `llm_enabled`, `model`, `gateway_key_present`, and `mode`.
- **Session-only conversational follow-up experience & history governance:** `POST /api/ask` accepts an optional `history` field (backward compatible), treated as untrusted (max 4 turns, max 350 chars/field, injection turns dropped, wrapped as `<untrusted_conversation_history>`). The self-contained FastAPI frontend maintains visible multi-turn conversations strictly in in-memory JS (`conversationExchanges`, cleared on **Clear conversation** or page reload; zero `localStorage`/`sessionStorage`/cookies/backend session storage), provides a separate `#followUpInput` below the thread without overwriting `#q`, retains per-turn SQL/engine/caveats/fallback badges, prevents duplicate in-flight submissions with a loading indicator, and preserves prior exchanges on error.
- **Causal iROAS CI reconciliation (no number changed):** `0.70–1.26x` is the **primary** restaurant-clustered influence-function 95% CI (N = 1,080, D-009/D-016). `0.79–1.18x` is the **sensitivity** city-clustered 95% CI (G = 9, wild-bootstrap verified, UQ-02). Both come from `incrementality_summary.json` and are now labelled explicitly in the KPI card, the ROAS panel, and the `/api/dashboard/ads` fields `primary_ci_*` / `sensitivity_ci_*`.
- **Ad spend reconciliation (no number changed):** The KPI shows **Total Billed Ad Spend**: ₹7,774,394.02 across 804,876 clicks. Budget utilization uses **In-Flight Campaign Spend**: ₹7,770,833.48 across 804,508 clicks with `is_campaign_attributable`. The ₹3,560.54 difference is 332 post-city-launch, pre-campaign-start clicks (₹3,222.57) plus 36 pre-city-launch clicks (₹337.97, UQ-05). The bridge is computed live from `fct_ad_clicks` and returned as `budget_utilization.overall.spend_reconciliation`.
- **UI wording:** The card is renamed to "AI Analyst — Read-Only Semantic Analytics". Answers carry an engine badge (Deterministic or Nemotron-Assisted, plus a fallback badge when relevant) and a collapsible SQL/methodology provenance block. The restaurant selector keeps its demonstration-level (not authenticated) disclosure.
**Rationale:** The goal is more expressive question handling without giving up correctness, reproducibility, or security. The model can propose SQL but cannot bypass governance or supply numbers.
**Source:** `app/api/nemotron_reasoner.py`, `app/api/sql_guard.py`, `app/api/ai_analyst.py`, `app/api/main.py`, `tests/test_nemotron_hybrid.py`, `analysis/06_nemotron_hybrid_eval/*`, `.env.example`.
**Date:** 23 Dec 2026
**Status:** Experimental (pending review; not adopted on the main feature branch)

## Decision D-021: Budget Optimizer (bonus analytics page)
**Decision:** Implement a scenario-based constrained budget allocation simulator (page: `/budget-optimizer`, API: `/api/optimizer/run`, `/api/optimizer/summary`).
- Campaign-level causal/incremental estimates are **not available** in this dataset; incrementality is estimated only at the portfolio level via Callaway–Sant'Anna DiD (iROAS ~0.98x, 95% CI [0.70x, 1.26x], `analysis/03_incrementality/incrementality_summary.json`). Campaign-level returns are therefore taken from **attributed** (descriptive 24h last-click) GMV and spend, deflated to a causal scale using the portfolio causal/attributed ROAS ratio (~0.32x), and explicitly labelled as an approximation, never as campaign-level causal.
- Because a single spend/return observation per campaign cannot support reliable marginal-response estimation, the optimizer is a **scenario-based allocation model** (not a proven optimum). The default objective uses an illustrative square-root diminishing-returns response curve (alpha = 0.5): est. incremental GMV = G_i × delta × (b / spend_ref_i)^0.5. Other objectives: attributed-ROAS-weighted (descriptive), equal split, causal break-even (iROAS >= 1.0x).
- Constraints: total budget, per-campaign max increase / max decrease, absolute minimum allocation; allocation reconciled exactly to the budget via water-filling (deterministic, numpy-only; no scipy dependency).
- Feasibility: `minimum_feasible_budget = sum(lower_bounds)` and `maximum_feasible_budget = sum(upper_bounds)` are computed per campaign from
  `[max(min_alloc, current x (1 - max_dec)), current x (1 + max_inc)]`. A requested budget below the minimum or above the maximum is rejected with a clear validation error (no silently partial allocation). Feasible budgets are allocated and reconciled exactly to the requested total within a 1 INR tolerance, consistently across all four objectives.
- "'Current allocation' is the scheduled flight budget proxy (`daily_budget_inr x campaign_duration_days`), distinct from actual historical spend (~36% utilization); actual spend is never relabelled as allocated budget."
- Uncertainty propagated from the portfolio iROAS 95% CI to an est. incremental GMV band; campaign-level CIs are not statistically identified.
- All DB access read-only DuckDB; no new application, database, or deployment.
**Rationale:** Honors D-010 (attributed vs incremental separation) and the "never fabricate campaign-level causal estimates" constraint while still delivering a decision-support simulator with transparent assumptions and limitations.
**Source:** `app/api/optimizer.py`, `tests/test_optimizer.py`.
**Date:** 23 Dec 2026
**Status:** Adopted

## Decision D-022: Forecast & Uncertainty (bonus analytics page)
**Decision:** Implement a weekly forecasting page (page: `/forecast-uncertainty`, API: `/api/forecast/run`, `/api/forecast/summary`, `/api/forecast/model-comparison`) with quantified uncertainty.
- Historical weekly series built from the validated `mart_daily_metrics × int_dates` mart: 26 weekly observations (6 Apr – 4 Oct 2026) for GMV, delivered orders, and ad spend.
- Because ~26 weeks is too short to estimate seasonality reliably, seasonal ETS / SARIMA are **not used**. Candidate models: Naive (random walk), Drift, Simple Exponential Smoothing (SES), Holt's linear trend — implemented in numpy only (no statsmodels/scipy dependency).
- Model selection by rolling-origin time-series cross-validation on MAE / RMSE / sMAPE; ties broken by interpretability (simpler model preferred). Never automatically the most complex model.
- Prediction intervals (80% and 95%) computed by a sequential centred residual-bootstrap: simulated observations are propagated through model state (level/trend/last-value) so uncertainty accumulates across the horizon; intervals are empirical percentiles, explicitly distinguished from confidence intervals. The point forecast is reported separately and is **not guaranteed** to lie inside the empirical percentile intervals (skewed residuals or a short estimation sample can place it outside); the guaranteed ordering is lo95 <= lo80 <= hi80 <= hi95. Intervals describe uncertainty rather than guaranteeing coverage.
- All DB access read-only DuckDB; no new application, database, or deployment.
**Rationale:** Selects the model on out-of-sample predictive performance, documents the small-sample limitation, and provides defensible, clearly-labelled uncertainty.
**Source:** `app/api/forecast.py`, `tests/test_forecast.py`.
**Date:** 23 Dec 2026
**Status:** Adopted

## Pending Decisions

| # | Decision Needed | Impact | Status |
|---|---|---|---|
| PD-01 | DiD estimator: Callaway–Sant'Anna vs. Sun–Abraham vs. TWFE | Incrementality estimate validity | Resolved → D-016 (Callaway–Sant'Anna) |
| PD-02 | Attribution window sensitivity (1h/6h/24h/48h) | Conversion rate, Q4, Q6, Q15 | Completed (sensitivity table in M2 report) |
| PD-03 | CTR with viewable_impressions denominator | Q3, Q7 robustness | Reported in M2 report |
| PD-04 | Deployment platform selection | AI Analyst/dashboard availability | Resolved → D-017 (Render, Dockerized FastAPI) |
| PD-05 | Attribution multi-match policy: last-click (proposed D-012) vs. first-click vs. other | Attributed orders/GMV/ROAS values; Q4, Q6, Q15 | Resolved → D-016 (Last-click 24h, D-012) |
