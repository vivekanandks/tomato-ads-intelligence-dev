# Architecture — Tomato Ads Intelligence

## Candidate Stack (from handoff)

| Layer | Choice | Rationale |
|---|---|---|
| Data processing | Python (Polars/Pandas) | Large CSV files (~1.6M rows), reproducible transformations |
| Analytical database | DuckDB | Embedded, zero-config, SQL support, read-only mode for AI Analyst |
| Modelling | SQL / dbt-style | Staging → intermediate → marts, testable |
| Statistical analysis | Python (statsmodels, causal libs) | DiD, event study, parallel trends, CIs |
| API | FastAPI | `POST /api/ask`, async, easy deployment |
| Semantic layer | YAML metric definitions | Canonical metric source, consumed by AI Analyst |
| Dashboard | Streamlit | Fast deployment, public link support, Plotly charts |
| Charts | Plotly | Interactive, Streamlit-native |
| Tests | Pytest + SQL/data tests | Unit, integration, data quality |
| Version control | Git (public GitHub) | Required by assessment |
| Deployment | Free/low-cost host | Streamlit Cloud, Render, Railway, or similar |

## Data Model (Star Schema / dbt-style)

### Staging Models (source-aligned)
- `stg_orders` — orders.csv (normalized city names, parsed timestamps)
- `stg_ad_clicks` — ad_clicks.csv
- `stg_ad_impressions` — ad_impressions.csv
- `stg_campaigns` — campaigns.csv
- `stg_restaurants` — restaurants.csv
- `stg_sessions` — sessions.csv
- `stg_calendar` — calendar.csv

### Intermediate Models
- `int_dates` — date dimension with project-specific week numbers (Week 1 = 2026-04-06 to 2026-04-12), festival info aggregated across cities
- `int_orders` — cleaned orders with city normalization, order value calc, delivered_gmv field
- `int_clicks` — cleaned clicks with join to campaigns/restaurants (1:1 joins, no fan-out)
- `int_attribution` — click-to-order attribution (24h window, same customer_id + same restaurant_id, delivered orders only, last-click policy)

### Mart Models
- `fct_orders` — order fact table (grain: order)
- `fct_ad_clicks` — click fact table (grain: click)
- `fct_ad_impressions` — impression fact table (grain: campaign × day)
- `fct_sessions` — session fact table (grain: city × day × platform × app_version)
- `dim_restaurants` — restaurant dimension
- `dim_campaigns` — campaign dimension
- `dim_dates` — date dimension
- `mart_daily_metrics` — daily GMV, spend, ROAS, CTR by city/restaurant
- `mart_incrementality` — DiD estimates, incremental orders/GMV/iROAS

## Data Tests

- Uniqueness: order_id, click_id, campaign_id, restaurant_id (primary keys)
- Not-null: order_id, restaurant_id, order_ts, status, items_value_inr
- Relationships: clicks.campaign_id → campaigns.campaign_id; clicks.restaurant_id → restaurants.restaurant_id; orders.restaurant_id → restaurants.restaurant_id
- Business rules: status ∈ {delivered, cancelled, payment_failed}; items_value_inr ≥ 0; cost_inr > 0

## AI Analyst Safety

- Read-only DuckDB connection/role (not just prompt instruction)
- SQL parser allowlist: SELECT only, safe CTEs
- Reject: INSERT, UPDATE, DELETE, DROP, ALTER, CREATE, TRUNCATE
- No multiple statements, no comments, no injection tricks
- Parameterised values where possible
- Execution timeouts and result-size limits
- Approved schemas/tables/columns only
- Never execute unvalidated model-generated SQL

## Deployment

- Streamlit dashboard + FastAPI API hosted together or separately
- Public access without login
- Health check endpoint
- Links verified in incognito/private browser before submission
