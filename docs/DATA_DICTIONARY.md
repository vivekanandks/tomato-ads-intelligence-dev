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

| Table | Grain | Rows | Definition |
|---|---|---|---|
| dim_cities | city | 9 | Canonical cities with Boost rollout `city_group` and `boost_launch_date` |
| dim_restaurants | restaurant_id | 1,080 | Restaurant dimension (city, cuisine, rating, avg_item_price, onboarded_at) |
| dim_campaigns | campaign_id | 411 | Campaign dimension enriched with restaurant city/cuisine and `campaign_duration_days` |
| dim_calendar | city × date | 1,638 | City-level calendar dimension with rainfall and festival flags (`int_dates` holds 182 date-level rows) |
| fct_orders | order_id | 811,935 | Deduplicated order fact with normalized city, `project_week_number`, `gmv`, `delivered_gmv` |
| fct_ad_clicks | click_id | 804,876 | Click fact with `is_pre_launch`, `is_before_campaign_start`, and `is_campaign_attributable` flags |
| fct_ad_impressions | campaign_id × date | 30,821 | Impression fact at campaign × day grain with campaign/restaurant context |
| fct_sessions | city × date × platform × app_version | 4,920 | Session traffic fact table |
| mart_daily_metrics | city × date | 1,638 | Daily city-level GMV, orders, sessions, AOV, rates, spend, CTR, CPC, and attributed metrics |
| mart_incrementality | restaurant_id | 1,080 | Descriptive restaurant-level pre/post aggregates for M3 DiD (411 treated, 669 control; no causal CI yet) |

Note: Earlier design notes referenced `dim_dates`; M1.3 implements `dim_calendar` at `(city, date)` grain (1,638 rows) while keeping `int_dates` (182 rows) for date-level project week numbering.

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

## Intermediate Models

### int_orders
**Grain:** one row per order (order_id). **Rows:** 811,935 (after dedup).
**Source:** stg_orders (deduplicated orders.csv).

| Column | Type | Definition | Nullable |
|---|---|---|---|
| order_id | string | Unique order identifier | No |
| restaurant_id | string | Restaurant that received the order | No | FK → restaurants |
| customer_id | string | Customer who placed the order | Yes (397 missing after dedup) |
| city | string | Original order city (13 variants preserved) | No |
| city_standardized | string | Canonical city (9 values) | No |
| order_ts | timestamp | Order timestamp (IST) | No |
| order_date | date | Order date derived from order_ts | No |
| platform | string | ios / android / web | No |
| app_version | string | App version | No |
| payment_method | string | COD / wallet / card / UPI | No |
| items_value_inr | double | Value of items in INR | No |
| delivery_fee_inr | double | Delivery fee in INR | No |
| discount_inr | double | Discount applied in INR | No |
| status | string | delivered / cancelled / payment_failed | No |
| gmv | double | items_value + delivery_fee − discount (all statuses) | No |
| delivered_gmv | double | gmv where status = 'delivered', NULL otherwise | Yes |

**Transformations:**
- Deduplicated by order_id (1,200 extra copies removed)
- City aliases normalized to city_standardized; original city preserved
- Missing customer_id retained (not imputed) — 397 after dedup (400 in source − 3 near-dup NULL rows superseded by complete copies)
- GMV computed per D-001; delivered_gmv isolates delivered-order GMV

### int_clicks
**Grain:** one row per click (click_id). **Rows:** 804,876.
**Source:** stg_ad_clicks joined to stg_campaigns and stg_restaurants (1:1 joins, no fan-out).

| Column | Type | Definition | Nullable |
|---|---|---|---|
| click_id | string | Unique click identifier | No |
| restaurant_id | string | Restaurant whose ad was clicked | No | FK → restaurants |
| customer_id | string | Customer who clicked | No |
| click_ts | timestamp | Click timestamp (IST) | No |
| click_date | date | Click date derived from click_ts | No |
| campaign_id | string | Campaign associated with the click | No | FK → campaigns |
| campaign_start_date | date | Campaign start date | Yes |
| campaign_end_date | date | Campaign end date | Yes |
| campaign_objective | string | orders / visibility | Yes |
| cost_inr | double | What restaurant paid for the click (INR) | No |
| platform | string | android / ios | No |
| restaurant_city | string | City of the restaurant (canonical) | Yes |
| restaurant_cuisine | string | Cuisine type of the restaurant | Yes |

**Transformations:**
- Click timestamps parsed as TIMESTAMP
- Pre-launch clicks preserved (clicks begin 2026-05-29, before city launch dates — see UQ-05)
- Joins to campaigns and restaurants are 1:1; no row multiplication

### int_dates
**Grain:** one row per calendar date. **Rows:** 182 (2026-04-06 to 2026-10-04).
**Source:** Generated date range, enriched with festival info from stg_calendar.

| Column | Type | Definition | Nullable |
|---|---|---|---|
| date | date | Calendar date | No |
| year | integer | Calendar year | No |
| month | integer | Calendar month (1-12) | No |
| quarter | integer | Calendar quarter (1-4) | No |
| day | integer | Day of month (1-31) | No |
| weekday_number | integer | 0=Sunday … 6=Saturday (DuckDB convention) | No |
| weekday_name | string | Day name | No |
| week_start | date | Monday of the project week | No |
| week_end | date | Sunday of the project week | No |
| project_week_number | integer | Project reporting week (Week 1 = 2026-04-06 to 2026-04-12) | No |
| is_festival | boolean | TRUE if ANY city marks the date as festival | No |
| festival_names | string | Distinct festival names across cities, ' | '-separated | Yes |

**Week numbering:** Project-specific (not ISO). Week 1 starts on the dataset start date (2026-04-06, Monday). Week N = consecutive 7-day windows. Week 20 = 2026-08-17 to 2026-08-23; Week 21 = 2026-08-24 to 2026-08-30.

**Festival info:** is_festival is TRUE if any city marks the date as a festival; festival_names aggregates distinct names across cities. City/date grain festival data remains in stg_calendar.

### int_attribution
**Grain:** one row per attributed click→order pair (order_id unique — last-click policy). **Rows:** 42,176 (24h window).
**Source:** int_clicks joined to int_orders.

| Column | Type | Definition | Nullable |
|---|---|---|---|
| click_id | string | Attributed click identifier | No | FK → int_clicks |
| order_id | string | Attributed order identifier | No | FK → int_orders (unique) |
| click_ts | timestamp | Click timestamp | No |
| order_ts | timestamp | Order timestamp | No |
| click_cost | double | Cost of the attributed click (INR) | No |
| order_delivered_gmv | double | Delivered GMV of the attributed order (INR) | No |
| customer_id | string | Matched customer identifier | No |
| restaurant_id | string | Matched restaurant identifier | No |
| hours_between | double | Hours between click and order | No |
| click_rank_for_order | integer | Always 1 (last-click policy) | No |

**Attribution rules (all must hold):**
1. Same customer_id (click.customer_id = order.customer_id)
2. Same restaurant_id (click.restaurant_id = order.restaurant_id)
3. Click precedes order (order_ts > click_ts)
4. Order within attribution window after click (default 24h, configurable in config CTE)
5. Only delivered orders qualify for attributed GMV
6. Missing customer_id cannot be matched

**Multi-match policy (operational default, PD-05 pending):**
- Multiple qualifying clicks for one order → last-click wins (most recent click_ts within window)
- One click may qualify for multiple orders (each order attributed independently)

**Attributed ROAS** is computed from this model and kept strictly separate from incremental ROAS (D-010).

