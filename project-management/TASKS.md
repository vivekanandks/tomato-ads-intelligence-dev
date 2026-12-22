# Task List — Tomato Ads Intelligence

## M0: Data Inspection & Documentation (21 Dec)

### Completed
- [x] Read project handoff (893 lines)
- [x] Inspect all dataset files (7 CSVs + metric_spec + questions + README)
- [x] Verify row counts for all files
- [x] Verify join validity (all FKs resolve)
- [x] Detect duplicate order_ids (1,200 duplicates, 1,195 exact)
- [x] Detect missing customer_id (400 orders)
- [x] Detect city aliases (13 variants in orders vs 9 canonical)
- [x] Map campaign start dates by city (staggered rollout confirmed)
- [x] Create AGENTS.md
- [x] Create README.md
- [x] Create docs/PROJECT_BRIEF.md
- [x] Create docs/ARCHITECTURE.md
- [x] Create docs/DATA_DICTIONARY.md
- [x] Create docs/METRIC_DEFINITIONS.md
- [x] Create docs/ANALYTICAL_METHODOLOGY.md
- [x] Create docs/DECISIONS.md (D-001 through D-010)
- [x] Create project-management/PROJECT_LEDGER.md
- [x] Create project-management/MILESTONE_TRACKER.md
- [x] Create project-management/TASKS.md
- [x] Create project-management/BLOCKERS.md

### Remaining
- [x] Initialize git repository
- [x] Make first commit with all documentation

## M1: Data Models & Tests (22 Dec)

### Completed
- [x] Build staging models: stg_orders (city normalization, dedup, timestamp parsing)
- [x] Build staging models: stg_ad_clicks, stg_ad_impressions, stg_campaigns, stg_restaurants, stg_sessions, stg_calendar
- [x] Pipeline runner: scripts/run_pipeline.py executes all models, writes DuckDB + reconciliation report
- [x] Add uniqueness tests (order_id, click_id, campaign_id, restaurant_id)
- [x] Add not-null tests (order_id, restaurant_id, order_ts, status, items_value_inr)
- [x] Add relationship tests (FK validity)
- [x] Add business-rule tests (status ∈ {delivered, cancelled, payment_failed}; items_value_inr ≥ 0)
- [x] Add data-quality tests (dedup, city mapping, missing customer_id, festival consistency)
- [x] Add reconciliation tests (source vs staging row counts, GMV/ad spend reconciliation)
- [x] Complete data dictionary (already drafted in docs/DATA_DICTIONARY.md)
- [x] Record metric decision register (already drafted in docs/METRIC_DEFINITIONS.md)
- [x] Record D-011 staging pipeline decision in docs/DECISIONS.md

### Remaining
- [x] Build intermediate models: int_orders, int_clicks, int_attribution, int_dates
- [x] Add intermediate model tests (structural, attribution, date dimension)
- [x] Build mart models: fct_orders, fct_ad_clicks, fct_ad_impressions, fct_sessions, dim_cities, dim_restaurants, dim_campaigns, dim_calendar
- [x] Build mart_daily_metrics and mart_incrementality
- [x] Add mart/fact/dimension/attribution tests (`tests/test_marts.py` — 152 total tests passing)

## M2: 15 Business Questions (22 Dec)

- [x] Q1: Total GMV over six months
- [x] Q2: Restaurants that ran Boost at least once
- [x] Q3: Overall CTR of Boost
- [x] Q4: Share of Boost clicks that led to an order
- [x] Q5: Total ad spend
- [x] Q6: ROAS of Boost (sales measures at 3x)
- [x] Q7: City with highest CTR
- [x] Q8: Cuisine with best click-to-order conversion
- [x] Q9: AOV difference at Boost restaurants after launch
- [x] Q10: Week with lowest GMV in Kolkata and fall amount
- [x] Q11: Share of cancelled orders and payment-failed orders
- [x] Q12: Restaurant that spent most on Boost and amount
- [x] Q13: Share of ad spend from top 10% of advertisers
- [x] Q14: All-India GMV change week 21 vs week 20
- [x] Q15: Distinct customers who clicked then ordered from that restaurant
- [x] Validate all answers against definitions and data
- [x] Create answer table with question + SQL + answer

## M3: Incrementality (23 Dec)

- [x] Define estimand (ATT on orders/GMV, post-treatment horizon)
- [x] Define treatment unit (restaurant), adoption cohorts (campaign start dates)
- [x] Implement DiD estimator (TWFE as diagnostic, then cohort-aware CS-DiD)
- [x] Check parallel trends (event study, pre-treatment leads, joint Wald test)
- [x] Cluster standard errors at restaurant & city levels (plus wild cluster bootstrap)
- [x] Report 95% confidence intervals
- [x] Sensitivity checks: comparison group, time window, active-only, rollout waves
- [x] Placebo tests (6-week shifted cohorts in pre-actual weeks)
- [x] Compare attributed ROAS vs incremental ROAS side by side
- [x] Document assumptions, limitations, uncertainty

## M4: Week-21 Root Cause (24 Dec)

- [x] Reproduce week-21 GMV dip from raw data
- [x] Confirm affected city and comparison period
- [x] Rule out data-quality/ingestion/join issues
- [x] Decompose GMV = Traffic × Conversion × AOV
- [x] Drill into city, restaurant, campaign, day, weather, festivals, rollout
- [x] Compare week 21 with baseline periods
- [x] Quantify planted cause impact
- [x] Distinguish descriptive vs causal attribution
- [x] State further data needed for causality

## M5: Dashboards + AI Analyst (25 Dec)

- [x] Build ads-team dashboard (spend, attributed GMV/ROAS, incremental GMV/iROAS, trends, campaign/city, budget, incrementality summary, week-21)
- [x] Build restaurant-facing dashboard (own spend, impressions, clicks, orders, GMV, CTR, conversion, ROAS, no cross-restaurant data)
- [x] Create semantic/metrics.yml (canonical metric definitions)
- [x] Implement FastAPI POST /api/ask (exact contract preserved)
- [x] Implement read-only enforcement (DuckDB read-only, SQL allowlist)
- [x] Implement ambiguity detection → clarification
- [x] Implement refusal for write operations

## M6: AI Analyst Evaluation (25 Dec)

- [x] Create 20 test questions (straightforward, grouped, date-range, ambiguous, clarification, incrementality, refusal, null)
- [x] Evaluate numerical correctness, SQL correctness, metric adherence, filter/grain, clarification, refusal, chart suitability
- [x] Report transparent accuracy measure with defined scoring rules (30/30 = 100%, original 20/20 + 10 regression & Phase 3 coverage checks)
- [x] Document one failure case (question, wrong answer, why failed, detection, correct answer, preventive control)
- [x] Add dedicated AI Analyst & platform regression tests (`tests/test_ai_analyst_regressions.py`, `tests/test_phase1_bootstrap.py`–`tests/test_phase5_submission.py` — 223/223 total pytest passing) and validate self-sufficient Docker image in both DB-present and DB-missing scenarios

## M7: Deployment + Executive PDF (26 Dec)

- [ ] Deploy dashboard + AI Analyst (public, no login — config ready in `Dockerfile`/`Procfile`/`docs/DEPLOYMENT.md`; requires external Render account)
- [x] Run end-to-end tests
- [x] Create two-page executive readout PDF
- [ ] Verify all live links in incognito/private browser (after Render deploy)

## M8: Final Verification + Submission (27 Dec)

- [ ] Final link verification
- [ ] Submit before 11:59 PM IST
- [ ] Ensure live link remains up until 31 January 2027
