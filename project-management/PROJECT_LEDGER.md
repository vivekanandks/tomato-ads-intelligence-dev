# Project Ledger — Tomato Ads Intelligence

**Repository:** C:\Users\hp\Desktop\Vivekanand\Accio\tomato-ads-intelligence-dev
**Last updated:** 23 December 2026
**Git status:** Isolated experimental branch `experiment/nemotron-hybrid-ai-analyst` (branched from local `feature/complete-platform-m2-m8` @ `e02d4e8`; remote `origin/feature/complete-platform-m2-m8` @ `7a42e5e`; `master` untouched @ `3604279`; not merged or pushed)
**Remote:** https://github.com/vivekanandks/tomato-ads-intelligence-dev.git (private)
**Last commit hash:** `e02d4e8` on `feature/complete-platform-m2-m8` (Priority 0–3 CI/eval/walkthrough baseline; experimental hybrid work committed separately on `experiment/nemotron-hybrid-ai-analyst`)

---

## Project Objective & Scope

Build an end-to-end analytics product investigating whether Tomato's paid
restaurant advertising product **Boost** creates incremental business value.

Mandatory deliverables (100 pts + 30 bonus):
1. Data models + tests + data dictionary (12 pts)
2. 15 business questions with SQL (15 pts)
3. Incrementality via staggered rollout DiD (20 pts)
4. Week-21 GMV root cause (15 pts)
5. Ads dashboard + restaurant dashboard (10 pts)
6. Deployed read-only text-to-SQL AI Analyst, POST /api/ask (18 pts)
7. Two-page executive readout PDF (10 pts)

Submission deadline: 27 December 2026, 11:59 PM IST.

---

## Current Milestone

**M0 — Data Inspection & Documentation** (complete)
- Data audit: COMPLETE — all 7 CSV files inspected, row counts, schemas, keys,
  joins, duplicates, missing values verified.
- Repository documentation: COMPLETE — AGENTS.md, README.md, docs/*, 
  project-management/* created and pushed to GitHub.
- R missing-data audit: COMPLETE — 01_missing_data_audit.R run, 6 CSV summaries
  + 21 PNG visualisations generated, consolidated report saved to
  analysis/r/outputs/Missing_Data_Audit_Report.md (not yet pushed to GitHub).
- Data quality investigation (A–D): COMPLETE — duplicate order IDs, city
  aliases, missing customer_id, missing festival names investigated;
  5 CSV outputs + Data_Quality_Investigation_Report.md + reproducible R script
  saved to analysis/r/ (not yet pushed to GitHub).
- M1.1 Staging Pipeline: COMPLETE — 7 staging models built, deduplication,
  city normalization, timestamp parsing, dependency-ordered pipeline runner.
- M1.2 Intermediate Models: COMPLETE — 4 intermediate models (int_dates,
  int_orders, int_clicks, int_attribution), 103 pytest tests passing,
  documentation updated (D-012, D-013, D-014; PD-05 pending).
- M1.3 Mart Models & Analytical Foundations: COMPLETE — 10 mart models (`dim_cities`, `dim_restaurants`, `dim_campaigns`, `dim_calendar`, `fct_orders`, `fct_ad_clicks`, `fct_ad_impressions`, `fct_sessions`, `mart_daily_metrics`, `mart_incrementality`), timestamp boundary bug fixed in `fct_ad_clicks`, ambiguous column fixed in `mart_incrementality`, `mart_daily_metrics` enriched with sessions/AOV/rates, 152 pytest tests passing (49 new mart/fact/dim/attribution tests), `docs/METRIC_DEFINITIONS.md`, `docs/DATA_DICTIONARY.md`, and `docs/DECISIONS.md` (D-015) updated.
- M2 (15 Business Questions): COMPLETE — all 15 questions answered via read-only SQL against M1.3 marts (`analysis/02_business_questions/business_questions.sql`, `business_questions_results.csv`, `M2_Business_Questions_Report.md`).
- M3 (Causal Incrementality — CS-DiD): COMPLETE — Callaway–Sant'Anna ATT(`g, t`) on balanced `1,080 × 26 = 28,080` panel; ATT GMV = ₹1,499.25/rest-wk (95% CI `[₹1,071.66, ₹1,926.84]`), iROAS = **0.98x** vs attributed ROAS = **3.11x** (`3.17×` overstatement). Pre-trends & placebo pass. `PD-01` & `PD-05` resolved (`D-016`).
- R Data-Quality Investigation: CLOSED — fixed city `setequal` validation (using `orders_std$city_standardized`), raw PK uniqueness (`FAIL`) + post-dedup reconciliation (`PASS`), and removed unsupported MCAR wording; script rerun and outputs regenerated.
- M4 (Week-21 Root Cause): COMPLETE — LMDI decomposition + segment isolation identified Android `v7.4.0` × UPI regression in Kolkata (`606/940 = 64.47%` failure rate, `~₹348,880` direct loss, `86.7%` delivery-rate contribution); rainfall ruled out.
- M5 (Dashboards + AI Analyst): COMPLETE — `semantic/metrics.yml`, `app/api/sql_guard.py`, `app/api/ai_analyst.py`, `app/api/main.py` (Ads dashboard with 26-week trends, 411-campaign budget utilization `36.32%`, Attributed vs Causal iROAS 95% CI visual, and Week-21 incident summary; single-restaurant isolated dashboard selector with zero peer metric leakage; inline SVG chart + table rendering for AI Analyst responses; exact `POST /api/ask` contract preserved).
- M6 (AI Analyst Evaluation): COMPLETE — **30/30 (100%)** expanded evaluation suite passing (original 20/20 + 10 regression & coverage checks in `analysis/05_ai_analyst_eval/*`); Issues A/B/C (`D-018`) plus Q9 Boost AOV, CPC, dimensional breakdowns, and time/segment filters (`D-019`) verified across **`223/223` pytest tests**.
- M7 (Deployment Config + Executive PDF): COMPLETE — self-bootstrapping `Dockerfile` + `scripts/bootstrap_db.py` (SHA-256 + ZIP/CSV verification, `run_pipeline.py` build, temp raw file removal, active 14-table `/health` verification), `Procfile`, `docs/DEPLOYMENT.md` (`D-017`/`D-019`), and 2-page PDF (`docs/Tomato_Ads_Executive_Readout.pdf`) served directly at `GET /executive-readout.pdf`.
- M8 (Final Verification): COMPLETE locally — `pytest.ini` added, `README.md` finalized, obsolete M0 scratch scripts removed, standalone Docker container validated in both DB-present and DB-missing startup scenarios; ready for Render connection and incognito link verification.

Overall project progress: ~95% mandatory (M0–M8 complete) + two bonus analytics pages implemented (Budget Optimizer, Forecast & Uncertainty); only external Render deploy + final commit/submission remain.

---

## Completed Activities

| Date | Activity | Status | Evidence |
|---|---|---|---|
| 21 Dec | Read project handoff (893 lines) | Verified | Tomato_Ads_Intelligence_Project_Handoff.md |
| 21 Dec | Inspected all dataset files (7 CSVs + metric_spec + questions + README) | Verified | Dataset/ directory |
| 21 Dec | Row counts verified for all files | Verified | orders: 813,135; clicks: 804,876; impressions: 30,821; campaigns: 411; restaurants: 1,080; sessions: 4,920; calendar: 1,638 |
| 21 Dec | Join validity verified (all FKs resolve) | Verified | 0 invalid references across all 4 FK relationships |
| 21 Dec | Duplicate detection: 1,200 duplicate order_ids (1,195 exact) | Verified | audit4.ps1 output |
| 21 Dec | Missing values: 400 orders missing customer_id | Verified | audit4.ps1 output |
| 21 Dec | City alias detection: 13 variants in orders vs 9 canonical | Verified | audit2.ps1 output |
| 21 Dec | Campaign start dates by city mapped | Verified | Staggered rollout confirmed (Group 1: late Jun; Group 2: late Aug) |
| 21 Dec | AGENTS.md created | Verified | AGENTS.md |
| 22 Dec | Data Quality Investigation (A–D) completed — duplicate order IDs, city aliases, missing customer_id, missing festival names + validation; 5 CSV outputs + report + reproducible R script | Verified | analysis/r/data_quality_investigation.R, analysis/r/outputs/* |
| 21 Dec | README.md created | Verified | README.md |
| 21 Dec | docs/PROJECT_BRIEF.md created | Verified | docs/PROJECT_BRIEF.md |
| 21 Dec | docs/ARCHITECTURE.md created | Verified | docs/ARCHITECTURE.md |
| 21 Dec | docs/DATA_DICTIONARY.md created | Verified | docs/DATA_DICTIONARY.md |
| 21 Dec | docs/METRIC_DEFINITIONS.md created | Verified | docs/METRIC_DEFINITIONS.md |
| 21 Dec | docs/ANALYTICAL_METHODOLOGY.md created | Verified | docs/ANALYTICAL_METHODOLOGY.md |
| 21 Dec | docs/DECISIONS.md created (D-001 through D-010) | Verified | docs/DECISIONS.md |
| 21 Dec | project-management/PROJECT_LEDGER.md created | Verified | this file |
| 21 Dec | project-management/MILESTONE_TRACKER.md created | Verified | project-management/MILESTONE_TRACKER.md |
| 21 Dec | project-management/TASKS.md created | Verified | project-management/TASKS.md |
| 21 Dec | project-management/BLOCKERS.md created | Verified | project-management/BLOCKERS.md |
| 22 Dec | Data quality investigation — duplicates, city aliases, missing customer_id, missing festival names | Verified | analysis/r/data_quality_investigation.R + 6 deliverables in analysis/r/outputs/ |
| 22 Dec | R located at C:\Program Files\R\R-4.6.2\bin (not on default PATH); tidyverse/ggplot2 available | Verified | Rscript runs successfully |
| 22 Dec | M1.1 Staging Pipeline — 7 staging models built (stg_orders, stg_ad_clicks, stg_ad_impressions, stg_campaigns, stg_restaurants, stg_sessions, stg_calendar) | Verified | models/staging/*.sql, scripts/run_pipeline.py |
| 22 Dec | M1.1 Automated tests — 62 pytest tests passing (structural, data-quality, referential integrity, reconciliation) | Verified | tests/test_*.py |
| 22 Dec | M1.1 Pipeline runner — scripts/run_pipeline.py executes all models, writes DuckDB + reconciliation report | Verified | scripts/run_pipeline.py |
| 22 Dec | M1.2 Intermediate Models — 4 intermediate SQL models built (int_dates, int_orders, int_clicks, int_attribution) with dependency-ordered pipeline execution | Verified | models/intermediate/*.sql, scripts/run_pipeline.py |
| 22 Dec | M1.2 Automated tests — 103 pytest tests passing (63 staging + 40 intermediate: structural, data-quality, attribution, date dimension, reconciliation) | Verified | tests/test_*.py |
| 22 Dec | M1.2 Documentation — ARCHITECTURE.md, DATA_DICTIONARY.md, DECISIONS.md updated; D-012 (attribution policy), D-013 (intermediate model design), D-014 (week numbering) recorded; PD-05 (attribution multi-match policy) flagged as pending | Verified | docs/DECISIONS.md, docs/DATA_DICTIONARY.md, docs/ARCHITECTURE.md |
| 22 Dec | M1.3 Mart Models & Analytical Foundations — 10 mart SQL models built and validated (dim_cities, dim_restaurants, dim_campaigns, dim_calendar, fct_orders, fct_ad_clicks, fct_ad_impressions, fct_sessions, mart_daily_metrics, mart_incrementality); fixed fct_ad_clicks end-date boundary bug (10,896 clicks on end_date) and mart_incrementality BinderException; 152 pytest tests passing; D-015, DATA_DICTIONARY.md, METRIC_DEFINITIONS.md updated | Verified | models/marts/*.sql, tests/test_marts.py, data/staging_reconciliation.csv |

---

## Activities In Progress

| Activity | Started | Owner | Expected Completion |
|---|---|---|---|
| — | None in progress (M0–M7 complete locally; ready for live Render deploy) | — | — |

---

## Pending Activities

| # | Activity | Priority | Depends On |
|---|---|---|---|
| 1 | Deploy containerized FastAPI app (`Dockerfile` / `Procfile`) to Render | High | External Render account (`docs/DEPLOYMENT.md`) |
| 2 | Verify live dashboard, `POST /api/ask`, and PDF links in incognito browser | High | Live Render deployment |
| 3 | Final submission before 27 Dec 2026, 11:59 PM IST (keep live until 31 Jan 2027) | High | Link verification |

---

## Important Technical & Analytical Decisions

| Decision | Summary | Rationale |
|---|---|---|
| D-001 | GMV = items_value + delivery_fee − discount, delivered only | Platform revenue, completed transactions |
| D-002 | CTR = clicks / impressions (total served) | Spec wording |
| D-003 | Conversion rate = attributed delivered orders / clicks, 24h window | Standard attribution |
| D-004 | Attributed ROAS = attributed GMV / ad spend | "Orders driven by ads" |
| D-005 | Normalize 13 city aliases → 9 canonical | Cross-table joins |
| D-006 | Deduplicate order_ids (keep one row) | Prevent inflated counts |
| D-007 | Exclude missing customer_id only from Q15 | Preserve aggregate accuracy |
| D-008 | Week 1 = 2026-04-06 to 2026-04-12 | Dataset starts Monday |
| D-009 | Treatment unit = restaurant; city-level staggered rollout | README: restaurants chose to buy |
| D-010 | Attributed and incremental ROAS strictly separated | Handoff requirement |

See `docs/DECISIONS.md` for full details.

---

## Data Inspection Findings

### Dataset Inventory

| File | Rows | Grain | Date Range |
|---|---|---|---|
| orders.csv | 813,135 | per order attempt | 2026-04-06 to 2026-10-04 |
| ad_clicks.csv | 804,876 | per click | 2026-05-29 to 2026-10-04 |
| ad_impressions.csv | 30,821 | campaign × day | 2026-06-05 to 2026-10-04 |
| campaigns.csv | 411 | per campaign | start 2026-06-01 to 2026-10-04 |
| restaurants.csv | 1,080 | per restaurant | — |
| sessions.csv | 4,920 | city × day × platform × app_version | 2026-04-06 to 2026-10-04 |
| calendar.csv | 1,638 | city × day | 2026-04-06 to 2026-10-04 |

Total ≈ 1.65M rows — matches "approximately 1.5 million rows."

### Data Quality Issues

1. **Duplicate order_ids:** 1,200 order IDs appear >1 time (1,195 exact duplicates, 5 non-exact). Must deduplicate.
2. **Missing customer_id:** 400 orders (0.05%) missing customer_id. Affects Q15 only.
3. **City aliases:** orders.csv uses Bombay/New Delhi/Calcutta/Bangalore variants; must normalize.
4. **Pre-launch clicks:** ad_clicks start 2026-05-29, before earliest city launch (1 Jun 2026). Requires investigation.

### Join Validity (all verified)

- clicks.restaurant_id → restaurants.restaurant_id: 0 invalid
- clicks.campaign_id → campaigns.campaign_id: 0 invalid
- orders.restaurant_id → restaurants.restaurant_id: 0 invalid
- impressions.campaign_id → campaigns.campaign_id: 0 invalid

### Treatment / Rollout

- Group 1 cities (Bengaluru, Hyderabad, Pune, Chennai): Boost launched 1 June 2026
- Group 2 cities (Ahmedabad, Delhi, Jaipur, Kolkata, Mumbai): Boost launched 27 July 2026
- Restaurant-level self-selection: restaurants chose whether to buy Boost
- Campaign start dates are staggered within each city group

### Week 21

- Week 1 = 2026-04-06 to 2026-04-12
- Week 21 ≈ 2026-08-24 to 2026-08-30
- Week 20 ≈ 2026-08-17 to 2026-08-23
- Week 21 orders: 32,621; Week 20 orders: 31,802 (raw counts, not yet decomposed by city)

### Metric Spec Ambiguities

The metric_spec.md explicitly flags: which revenue (GMV), which attribution window, which impressions (total vs viewable), which orders count. All documented in docs/METRIC_DEFINITIONS.md with decisions D-001 through D-004.

### Suitability for Analysis

- **Incrementality (DiD):** Suitable — staggered city rollout + restaurant-level self-selection provides treatment/control variation. 9 cities is a small number of clusters for standard errors.
- **Week-21 root cause:** Suitable — sessions (traffic), calendar (weather/festivals), orders (GMV) all available at city × day grain.
- **15 business questions:** All answerable from available data.
- **AI Analyst:** Suitable — DuckDB with read-only mode, well-defined schemas.

---

## Known Limitations & Unresolved Questions

| # | Issue | Impact | Status |
|---|---|---|---|
| UQ-01 | DiD estimator choice: Callaway–Sant'Anna vs. Sun–Abraham vs. TWFE | Incrementality estimate validity | Pending |
| UQ-02 | Only 9 cities → few clusters for SE clustering | CI validity | Acknowledge limitation |
| UQ-03 | Attribution window sensitivity (1h/6h/24h/48h) | Q4, Q6, Q15 robustness | Pending sensitivity analysis |
| UQ-04 | CTR with viewable_impressions denominator | Q3, Q7 robustness | Pending sensitivity |
| UQ-05 | Pre-launch clicks (before 1 Jun 2026) | May affect early-period analysis | Under investigation |
| UQ-06 | 5 non-exact duplicate order_ids | Need manual review | Pending |
| UQ-07 | Deployment platform not selected | AI Analyst/dashboard availability | Pending |

---

## Blockers & Dependencies

| # | Blocker | Dependency | Resolution |
|---|---|---|---|
| B-01 | No git repo initialized | First commit | Run git init, add all files, commit |
| B-02 | No Python available on machine | Cannot run pandas-based analysis locally | Use PowerShell for audit; may need to install Python or use DuckDB SQL |
| B-03 | No deployment platform selected | Live dashboard/AI Analyst links | Evaluate Streamlit Cloud, Render, Railway |
| B-04 | Raw dataset not to be committed | Reproducibility | Document download URL, use derived outputs only |

---

## Session History

| Date | Session | Summary |
|---|---|---|
| 21 Dec | Initial | Read handoff, inspected dataset, completed data audit, created all documentation (AGENTS.md, README.md, docs/*, project-management/*) |
| 21 Dec | Git init + push | Initialized local git repo, made commits, pushed to private GitHub repo at https://github.com/vivekanandks/tomato-ads-intelligence-dev.git |
| 22 Dec | Re-clone + ledger update | Removed old local .git, re-cloned from GitHub, updated PROJECT_LEDGER.md with current status |
| 22 Dec | Data quality investigation | Completed investigations A-D (duplicates, city aliases, missing customer_id, missing festival names); generated 6 deliverables + reproducible R script; verified reproducibility |
| 22 Dec | M1.2 Intermediate Models | Built 4 intermediate SQL models (int_dates, int_orders, int_clicks, int_attribution) with dependency-ordered pipeline; 103 pytest tests passing; documentation updated |
| 22 Dec | M1.2 Verification + Sync | Verified M1.1/M1.2 locally; synchronised with GitHub (commit 068fc37 pushed to origin/master); reconciled project tracking files |
| 23 Dec | AI Analyst Corrections (Issues A/B/C) | Fixed & hardened city-level CTR breakdown intent (including `city-level` / `across all cities`), causal iROAS SQL provenance consistency (restaurant- & city-clustered CIs), and Kolkata W21 root-cause SQL verification (hyphenated `Week-21`, WoW %, cross-payment comparison segments; `D-018`); 14 regression tests (`tests/test_ai_analyst_regressions.py`), 26/26 (100%) eval suite, 186/186 pytest passing, and rebuilt/validated Docker container |
| 23 Dec | Final Rubric Gap Closure (Phases 1–5) | Implemented self-sufficient Docker DB bootstrap & 14-table `/health` verification (`scripts/bootstrap_db.py`, `Dockerfile`), single-restaurant isolated dashboard selector (`GET /api/restaurants`, `GET /api/dashboard/restaurant`), AI Analyst Q9 Boost AOV + CPC + dimensional breakdowns + time filters, Ads dashboard weekly trends/budget utilization/ROAS CIs/Week-21 panel + AI Analyst SVG chart & table rendering, `GET /executive-readout.pdf`, `pytest.ini`, comprehensive `README.md`/`DEPLOYMENT.md`, and scratch cleanup (`D-019`); verified 223/223 pytest + 30/30 eval + Docker DB-present & DB-missing startup scenarios (commit `7a42e5e`) |
| 23 Dec | Priority 0–3 CI, M6 Eval & Walkthrough Baseline | Hardened `bootstrap_db.py` ZIP containment (`Path.is_relative_to`), added GitHub Actions CI (`.github/workflows/ci.yml`), expanded M6 evaluation to 32 questions across 7 explicit dimensions (`32/32 = 100.0%`), and authored `docs/WALKTHROUGH_NOTES.md`; verified `225/225` pytest passing and committed locally on `feature/complete-platform-m2-m8` (`e02d4e8`, unpushed) |
| 23 Dec | Experimental Hybrid Nemotron AI Analyst & Dashboard Reconciliation | On isolated branch `experiment/nemotron-hybrid-ai-analyst` (`D-020`): implemented feature-flagged (`AI_ANALYST_LLM_ENABLED=false` default) Two-Pass Governed Nemotron 3.5 layer (`app/api/nemotron_reasoner.py`), semantic SQL governance + DuckDB read-only `EXPLAIN` binder check (`app/api/sql_guard.py`), untrusted history sanitization, secret redaction, Causal iROAS CI primary/sensitivity labeling (`[0.70x, 1.26x]` restaurant-clustered vs `[0.79x, 1.18x]` city-clustered), Ad Spend reconciliation (`₹7,774,394.02` total billed vs `₹7,770,833.48` in-flight + `₹3,560.54` out-of-flight), and surgical UI refinements (`AI Analyst — Read-Only Semantic Analytics`); verified `300/300` pytest, `32/32` M6 deterministic eval, and `16/16` live hybrid evaluation |
| 23 Dec | Final Targeted Review on Experimental Branch (Priorities 1–5) | Hardened Pass-2 statistical prose validation (`validate_statistical_explanation`, distinguishing `iROAS = 0.0x` zero effect from `iROAS = 1.0x` gross GMV break-even and blocking unsupported descriptive significance / observational causation claims), closed advanced SQL governance bypass vectors (comma-joins, quoted identifiers, recursive CTEs, pass-through CTE/subquery multi-fact fan-out, nested ratio/GMV/viewable-CTR expressions, tainted attributed CTEs), added session-only in-memory conversational follow-up UI (`#conversationThread`, `#followUpInput`, **Clear conversation**, loading/error protection, zero browser/backend storage), and tightened 14-category evaluation to separate direct Nemotron responses (`13/13` direct, `0` fallbacks, `10/10` SQL governance & cell-by-cell DuckDB re-execution) from pre-LLM blocks (`1/1`) and simulated resilience fallbacks (`2/2`); verified `332/332` pytest (`225` baseline + `107` experimental) and `32/32` M6 deterministic eval |
| 23 Dec | Bonus: Budget Optimizer page + API | Scenario-based constrained allocation simulator; scenario comparison, sensitivity, CI propagation from portfolio iROAS CI; deterministic numpy-only optimizer; 24 new tests passing | app/api/optimizer.py, tests/test_optimizer.py |
| 23 Dec | Bonus: Forecast & Uncertainty page + API | Rolling-origin CV model selection (auto = Drift), centred residual-bootstrap 80%/95% prediction intervals; deterministic numpy-only; 24 new tests passing | app/api/forecast.py, tests/test_forecast.py |
| 23 Dec | Bonus: Navigation integration + frontend pages | Both pages in primary navigation sidebar; homepage nav links; existing dashboards/AI Analyst/executive PDF unchanged | app/api/main.py, tests/test_bonus_pages.py |

---

## Next Actionable Steps

1. **Next:** Verify the two bonus analytics pages (Budget Optimizer, Forecast & Uncertainty) load and call their API endpoints correctly; run the full regression suite (356 tests passing).
2. **Then:** Deploy containerized FastAPI service to Render using `Dockerfile` and `docs/DEPLOYMENT.md`.
3. **Then:** Verify public dashboard, bonus pages, `POST /api/ask`, and executive PDF links in an incognito/private browser window.
4. **Final:** Complete assessment submission ahead of 27 December 2026, 11:59 PM IST.

**Last updated:** 23 December 2026
