# Tomato Ads Intelligence

End-to-end analytics product investigating whether Tomato's paid restaurant
advertising product **Boost** creates incremental business value.

## Project Context

- **Role:** Data Analyst (Gen AI) — Scale, Round 2
- **Prepared:** 21 December 2026
- **Submission deadline:** Sunday, 27 December 2026, 11:59 PM IST
- **Mode:** Individual / solo project
- **Total scoring:** 100 points + 30 bonus

## Repository Contents

| Path | Purpose |
|---|---|
| `AGENTS.md` | Operating contract for all collaborators |
| `project-management/PROJECT_LEDGER.md` | Central progress record |
| `project-management/TASKS.md` | Task breakdown and status |
| `docs/PROJECT_BRIEF.md` | Assessment brief and mandatory requirements |
| `docs/ARCHITECTURE.md` | System architecture and stack decisions |
| `docs/DATA_DICTIONARY.md` | Schema, grains, keys, relationships |
| `docs/METRIC_DEFINITIONS.md` | ROAS, CTR, conversion rate, incremental ROAS definitions |
| `docs/ANALYTICAL_METHODOLOGY.md` | Statistical approach, estimands, diagnostics |
| `docs/DECISIONS.md` | Recorded metric and architectural decisions |
| `models/` | dbt-style analytical models (staging, intermediate, marts) |
| `semantic/metrics.yml` | YAML semantic layer for AI Analyst |
| `analysis/` | Statistical analysis scripts (audit, business questions, incrementality, root cause) |
| `app/` | FastAPI API (`POST /api/ask`) and Streamlit dashboards |
| `tests/` | Pytest, SQL/data tests, AI Analyst evaluation |

## Key Deliverables

1. Reproducible data engineering and tested analytical models
2. Correct answers to all 15 supplied business questions
3. Defensible causal estimate of advertising incrementality (staggered rollout DiD)
4. Root-cause investigation of week-21 GMV decline
5. Ads-team dashboard and restaurant-facing dashboard
6. Deployed read-only text-to-SQL AI Analyst (`POST /api/ask`)
7. Two-page executive readout PDF

## Data Source

The dataset is downloaded from:
https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832535136-tomato_ads_v1.zip

The raw dataset is in `Dataset/` and contains ~1.65M rows across 7 CSV files:
orders, ad_clicks, ad_impressions, campaigns, restaurants, sessions, calendar.

**Do not commit the raw dataset** unless its terms permit it. Use documented
download/setup instructions instead.

## Quick Start

See `project-management/PROJECT_LEDGER.md` for current status and next steps.
See `AGENTS.md` for collaboration rules.
