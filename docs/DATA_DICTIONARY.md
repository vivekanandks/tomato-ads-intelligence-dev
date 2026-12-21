# Data Dictionary — Tomato Ads Intelligence

Source: `Dataset/README.md`, `Dataset/metric_spec.csv`, direct inspection of
all 7 CSV files. Grain = one row per observation at the stated level.

## Source Tables

### orders.csv
**Grain:** one row per order attempt. **Rows:** 813,135.

| Column | Type | Definition | Nullable | Key |
|---|---|---|---|---|
| order_id | string | Unique order identifier | No | PK |
| restaurant_id | string | Restaurant that received the order (city-code prefix, e.g., RBEN001) | No | FK → restaurants |
| customer_id | string | Customer who placed the order | Yes (400 missing) | — |
| city | string | Order city (13 variants; see city normalization) | No | — |
| order_ts | datetime | Order timestamp (IST) | No | — |
| platform | string | ios / android / web | No | — |
| app_version | string | App version (7.3.2, 7.3.4, 7.3.5, web) | No | — |
| payment_method | string | COD / wallet / card / UPI | No | — |
| items_value_inr | decimal | Value of items in INR | No | — |
| delivery_fee_inr | decimal | Delivery fee in INR | No | — |
| discount_inr | decimal | Discount applied in INR | No | — |
| status | string | delivered / cancelled / payment_failed | No | — |

**Notes:** City names use aliases (Bombay=Mumbai, New Delhi=Delhi,
Calcutta=Kolkata, Bangalore=Bengaluru). 1,200 duplicate order_ids found
(1,195 exact duplicates, 5 non-exact). These must be deduplicated in staging.

### ad_clicks.csv
**Grain:** one row per Boost click. **Rows:** 804,876.

| Column | Type | Definition | Nullable | Key |
|---|---|---|---|---|
| click_id | string | Unique click identifier | No | PK |
| restaurant_id | string | Restaurant whose ad was clicked | No | FK → restaurants |
| customer_id | string | Customer who clicked | No | — |
| click_ts | datetime | Click timestamp (IST) | No | — |
| campaign_id | string | Campaign associated with the click | No | FK → campaigns |
| cost_inr | decimal | What restaurant paid for the click (INR) | No | — |
| platform | string | android / ios | No | — |

**Notes:** Clicks begin 2026-05-29 (before Boost city launch dates), indicating
some pre-launch activity or data artifact. All campaign_ids and restaurant_ids
join validly.

### ad_impressions.csv
**Grain:** campaign × day. **Rows:** 30,821.

| Column | Type | Definition | Nullable | Key |
|---|---|---|---|---|
| campaign_id | string | Campaign | No | FK → campaigns |
| date | date | Impression date | No | part of PK |
| impressions | integer | Impressions served | No | — |
| viewable_impressions | integer | Viewable impressions | No | — |

**Notes:** Grain is campaign_id + date. Date range 2026-06-05 to 2026-10-04.

### campaigns.csv
**Grain:** one row per Boost campaign. **Rows:** 411.

| Column | Type | Definition | Nullable | Key |
|---|---|---|---|---|
| campaign_id | string | Unique campaign identifier | No | PK |
| restaurant_id | string | Restaurant owning the campaign | No | FK → restaurants |
| start_date | date | Campaign start date | No | — |
| end_date | date | Campaign end date | No | — |
| cpc_bid_inr | decimal | Cost-per-click bid in INR | No | — |
| daily_budget_inr | decimal | Daily budget in INR | No | — |
| objective | string | orders / visibility | No | — |

**Notes:** Campaign start dates are staggered by city, consistent with
staggered rollout. Group 1 cities (Bengaluru, Hyderabad, Pune, Chennai) have
campaigns starting late June; Group 2 cities (Ahmedabad, Delhi, Jaipur,
Kolkata, Mumbai) have campaigns starting late August/early September.

### restaurants.csv
**Grain:** one row per restaurant. **Rows:** 1,080.

| Column | Type | Definition | Nullable | Key |
|---|---|---|---|---|
| restaurant_id | string | Unique restaurant identifier | No | PK |
| name | string | Restaurant display name | No | — |
| city | string | Restaurant city (9 canonical cities) | No | — |
| cuisine | string | Cuisine type (8 values) | No | — |
| rating | decimal | Restaurant rating | No | — |
| avg_item_price | decimal | Average item price in INR | No | — |
| onboarded_at | date | Restaurant onboarding date | No | — |

**Notes:** 9 cities: Jaipur, Ahmedabad, Chennai, Pune, Kolkata, Mumbai,
Bengaluru, Hyderabad, Delhi. 8 cuisines: Pizza, Desserts, Healthy, Street
Food, North Indian, South Indian, Chinese, Biryani.

### sessions.csv
**Grain:** city × day × platform × app version. **Rows:** 4,920.

| Column | Type | Definition | Nullable | Key |
|---|---|---|---|---|
| city | string | City | No | part of PK |
| date | date | Session date | No | part of PK |
| platform | string | android / ios / web | No | part of PK |
| app_version | string | App version | No | part of PK |
| sessions | integer | App sessions (traffic count) | No | — |

**Notes:** Traffic proxy for GMV decomposition. Date range matches orders:
2026-04-06 to 2026-10-04.

### calendar.csv
**Grain:** city × day. **Rows:** 1,638.

| Column | Type | Definition | Nullable | Key |
|---|---|---|---|---|
| date | date | Calendar date | No | part of PK |
| city | string | City | No | part of PK |
| rain_mm | decimal | Rainfall in mm | No | — |
| is_festival | boolean | Festival day flag | No | — |
| festival_name | string | Festival name (empty if not festival) | Yes | — |

**Notes:** 20 festival rows across all cities. Used for week-21 root cause
investigation (weather/festival effects).

## Derived / Analytical Tables

| Table | Grain | Definition |
|---|---|---|
| dim_dates | date | Date dimension with week number, is_weekend, pre/post treatment flag |
| fct_orders | order | Cleaned orders with normalized city, GMV = items_value + delivery_fee − discount |
| fct_ad_clicks | click | Cleaned clicks with attributed spend |
| fct_ad_impressions | campaign × day | Cleaned impressions |
| mart_daily_metrics | city × date | Daily GMV, spend, orders, CTR, conversion rate, ROAS |
| mart_incrementality | restaurant × period | DiD incremental orders, GMV, iROAS with CIs |

## City Normalization Map

| orders.csv value | Canonical city |
|---|---|
| Mumbai | Mumbai |
| Bombay | Mumbai |
| Delhi | Delhi |
| New Delhi | Delhi |
| Kolkata | Kolkata |
| Calcutta | Kolkata |
| Bengaluru | Bengaluru |
| Bangalore | Bengaluru |
| Ahmedabad | Ahmedabad |
| Pune | Pune |
| Chennai | Chennai |
| Hyderabad | Hyderabad |
| Jaipur | Jaipur |

## Known Data Quality Issues

1. **Duplicate order_ids:** 1,200 order IDs appear more than once (1,195 exact
   duplicates, 5 non-exact). Must deduplicate in staging before aggregation.
2. **Missing customer_id:** 400 orders (0.05%) have missing customer_id.
   Affects customer-level attribution analysis (Q15).
3. **City aliases:** orders.csv uses 13 city name variants; must normalize to
   9 canonical cities before cross-table joins.
4. **Pre-launch clicks:** ad_clicks begin 2026-05-29, before the earliest city
   launch (1 June 2026). Requires investigation — may be data artifact or
   early-test campaigns.

## Relationships

- orders.restaurant_id → restaurants.restaurant_id (validated: 0 invalid)
- ad_clicks.restaurant_id → restaurants.restaurant_id (validated: 0 invalid)
- ad_clicks.campaign_id → campaigns.campaign_id (validated: 0 invalid)
- ad_impressions.campaign_id → campaigns.campaign_id (validated: 0 invalid)
- campaigns.restaurant_id → restaurants.restaurant_id (implied, to be validated)
- sessions.city + date → calendar.city + date (for weather/festival joins)
