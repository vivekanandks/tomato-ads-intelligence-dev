# Metric Definitions — Tomato Ads Intelligence

Source: `Dataset/metric_spec.md` (v0.3, from ads team). The spec explicitly
flags open questions: which revenue, which attribution window, which
impressions, and which orders count. All ambiguities below are documented with
chosen operational definitions and rationale.

## Ambiguity Register

| # | Specification Wording | Ambiguity | Chosen Definition | Rationale | Affected Artifacts |
|---|---|---|---|---|---|
| 1 | "GMV: the value of orders." | Does GMV include delivery fee? Net of discount? | GMV = items_value_inr + delivery_fee_inr − discount_inr for delivered orders only | Delivery fee is revenue to the platform; discount reduces value. Only delivered orders represent completed value. | Dashboards, AI Analyst, Q1, Q10, Q14 |
| 2 | "Ad spend: what restaurants paid for Boost clicks." | Straightforward | Ad spend = SUM(cost_inr) from ad_clicks | Direct from data; no ambiguity. | Q5, Q6, ROAS |
| 3 | "CTR: clicks divided by impressions." | Total impressions or viewable impressions? | CTR = clicks / impressions (total served) | Spec says "impressions" not "viewable_impressions". Sensitivity: test with viewable. | Q3, Q7 |
| 4 | "Conversion rate: orders divided by clicks." | Which orders? All orders or attributed orders only? Attribution window? | Conversion rate = attributed delivered orders / clicks within a 24-hour attribution window | Must link clicks to orders via customer_id + restaurant_id within a time window. Spec doesn't define window; 24h is standard. | Q4, Q8 |
| 5 | "ROAS: revenue from orders driven by ads divided by ad spend. Sales reports this at 3x." | Which revenue? Attributed GMV only? All GMV at advertised restaurants? | Attributed ROAS = attributed GMV / ad spend | "Orders driven by ads" implies attributed orders only. Sales' 3x claim must be reproduced and validated. | Q6 |
| 6 | "Attributed order: an order that came from an ad click." | Attribution window? Same customer? Same restaurant? | Order placed by same customer_id at same restaurant_id within 24 hours after a click | Requires click-to-order join. Window not specified in spec; 24h chosen as standard. | Q4, Q6, Q15 |
| 7 | "Incremental ROAS: revenue Boost created that would not have happened without it, divided by ad spend." | Incremental GMV numerator requires causal estimate (DiD), not just attributed | Incremental ROAS = estimated incremental GMV (from DiD) / ad spend | Distinct from attributed ROAS. Must never conflate the two. | M3, dashboards |
| 8 | "Active campaign: a campaign that is running." | Running on what date? | Campaign where start_date ≤ date ≤ end_date | Straightforward date range check. | Dashboards |
| 9 | "Week: a calendar week." | Week 1 start? ISO week? Custom? | Week 1 = 2026-04-06 to 2026-04-12 (dataset start). Week N = 7-day windows from dataset start. | Dataset starts 2026-04-06 (Monday). Week 21 ≈ 2026-08-24 to 2026-08-30. | Q10, Q14, week-21 analysis |

## Canonical Metric Definitions

### GMV
- **Business definition:** Total completed transaction value paid by customers (including delivery fee, net of discount).
- **Mathematical definition:** $\text{GMV} = \sum_{i \in \text{delivered}} (\text{items\_value\_inr}_i + \text{delivery\_fee\_inr}_i - \text{discount\_inr}_i)$
- **Numerator / Denominator:** n/a (additive total)
- **Source tables:** `fct_orders` (derived from `int_orders` / `stg_orders`)
- **Aggregation rules:** Additive across time, city (`city_standardized`), restaurant, cuisine, and platform after `order_id` deduplication. Delivered orders only (`status = 'delivered'`).
- **Known limitations:** Includes 382 delivered orders (₹214,164.00) with missing `customer_id` (D-007). Excludes cancelled and payment-failed orders.

### Orders (Total & Delivered)
- **Business definition:** Count of unique order attempts (`total_orders`) or completed deliveries (`delivered_orders`).
- **Mathematical definition:** $\text{total\_orders} = \text{COUNT}(\text{DISTINCT order\_id})$; $\text{delivered\_orders} = \text{COUNT}(\text{DISTINCT order\_id} \mid \text{status} = \text{'delivered'})$
- **Numerator / Denominator:** n/a (additive count)
- **Source tables:** `fct_orders`
- **Aggregation rules:** Additive across non-overlapping segments after `order_id` deduplication (1,200 extra duplicate copies removed in staging; logged in `stg_orders_duplicate_audit`).
- **Known limitations:** 5 near-duplicate order IDs resolved deterministically preferring non-null `customer_id` (D-011).

### Average Order Value (AOV)
- **Business definition:** Average GMV per delivered order.
- **Mathematical definition:** $\text{AOV} = \text{GMV} / \text{delivered\_orders}$
- **Numerator / Denominator:** Numerator: `SUM(delivered_gmv)`. Denominator: `COUNT(delivered orders)`.
- **Source tables:** `fct_orders`, `mart_daily_metrics`
- **Aggregation rules:** Ratio of sums — do NOT average daily AOVs unweighted. Return `NULL` when denominator is 0.
- **Known limitations:** Sensitive to discount and delivery-fee shifts.

### Ad Spend
- **Business definition:** Total amount restaurants paid Tomato for Boost ad clicks.
- **Mathematical definition:** $\text{ad\_spend} = \sum_{c} \text{cost\_inr}_c$
- **Numerator / Denominator:** n/a (additive total)
- **Source tables:** `fct_ad_clicks`
- **Aggregation rules:** Additive across time, city (`restaurant_city`), campaign, and restaurant. Split into total `ad_spend` (includes 36 pre-launch clicks = ₹337.97) and `attributable_ad_spend` (`is_campaign_attributable = TRUE`).
- **Known limitations:** Includes 36 pre-launch clicks (before city launch) and 332 post-launch-before-flight clicks (before `campaign_start_date`).

### CTR (Click-Through Rate)
- **Business definition:** Share of served Boost ad impressions that generated a click.
- **Mathematical definition:** $\text{CTR} = \text{clicks} / \text{impressions}$
- **Numerator / Denominator:** Numerator: `COUNT(click_id)` from `fct_ad_clicks`. Denominator: `SUM(impressions)` from `fct_ad_impressions` (total served, per D-002).
- **Source tables:** `fct_ad_clicks`, `fct_ad_impressions`, `mart_daily_metrics`
- **Aggregation rules:** Aggregate clicks and impressions separately to the target grain before dividing (prevent fan-out). Ratio of sums, never average of daily CTRs. Return `NULL` when impressions = 0.
- **Known limitations:** Sensitivity check with `viewable_impressions` denominator pending (PD-03). Pre-launch clicks occur before impressions start (2026-06-05).

### CPC (Cost Per Click)
- **Business definition:** Average cost paid per Boost ad click.
- **Mathematical definition:** $\text{CPC} = \text{ad\_spend} / \text{clicks}$
- **Numerator / Denominator:** Numerator: `SUM(cost_inr)`. Denominator: `COUNT(click_id)`.
- **Source tables:** `fct_ad_clicks`, `mart_daily_metrics`
- **Aggregation rules:** Ratio of sums. Return `NULL` when clicks = 0.
- **Known limitations:** Realized CPC may differ from campaign `cpc_bid_inr`.

### Conversion Rate (Click-to-Order)
- **Business definition:** Share of Boost ad clicks that led to an attributed delivered order within the attribution window.
- **Mathematical definition:** $\text{conversion\_rate} = \text{attributed\_delivered\_orders} / \text{clicks}$
- **Numerator / Denominator:** Numerator: `COUNT(DISTINCT order_id)` from `int_attribution` (24h window, same `customer_id` + `restaurant_id`, `order_ts > click_ts`, delivered only). Denominator: `COUNT(click_id)` from `fct_ad_clicks`.
- **Source tables:** `int_attribution`, `fct_ad_clicks`, `mart_daily_metrics`
- **Aggregation rules:** Ratio of sums. Return `NULL` when clicks = 0. In `mart_daily_metrics`, `attributed_orders` is grouped by `order_date` while `clicks` is grouped by `click_date` — aggregate over full periods for exact click-cohort alignment.
- **Known limitations:** Depends on attribution window (1h: 1,749; 6h: 10,532; 24h: 42,176; 48h: 46,129 orders). Last-click 24h policy adopted as canonical operational default (`D-012`/`D-016`, resolving `PD-05`). Orders with missing `customer_id` cannot be matched (D-007).

### Attributed ROAS
- **Business definition:** Delivered GMV from ad-attributed orders per rupee of ad spend (descriptive, NOT causal).
- **Mathematical definition:** $\text{attributed\_ROAS} = \text{attributed\_GMV} / \text{ad\_spend}$
- **Numerator / Denominator:** Numerator: `SUM(order_delivered_gmv)` from `int_attribution`. Denominator: `SUM(cost_inr)` from `fct_ad_clicks`.
- **Source tables:** `int_attribution`, `fct_ad_clicks`, `mart_daily_metrics`, `mart_incrementality`
- **Aggregation rules:** Ratio of sums. Return `NULL` when spend = 0. `mart_daily_metrics` and `mart_incrementality` also expose `campaign_attributed_gmv` (in-flight clicks only).
- **Known limitations:** Includes organic orders placed by customers who would have ordered anyway. Never label as incremental ROAS (D-010). Sales reports ~3x; must reproduce and compare to causal iROAS in M3.

### Incremental ROAS (iROAS)
- **Business definition:** Causal GMV created by Boost (orders that would not have occurred without Boost) per rupee of ad spend.
- **Mathematical definition:** $\text{iROAS} = \widehat{\text{incremental\_GMV}} / \text{ad\_spend}$
- **Numerator / Denominator:** Numerator: DiD-estimated incremental GMV (ATT aggregated over post-treatment horizon, with 95% CI). Denominator: `SUM(cost_inr)`.
- **Source tables:** `mart_incrementality` (descriptive pre/post inputs only; causal estimator implemented in M3)
- **Aggregation rules:** Strictly separate from `attributed_ROAS` in all SQL, dashboards, and semantic YAML (D-010).
- **Known limitations:** Causal estimator choice (Callaway–Sant'Anna vs Sun–Abraham vs TWFE) is pending (PD-01). Only 9 cities → small number of clusters for standard errors (UQ-02).

### Sessions (Traffic)
- **Business definition:** Count of app/web sessions (traffic proxy for GMV decomposition).
- **Mathematical definition:** $\text{sessions} = \sum \text{sessions}$
- **Numerator / Denominator:** n/a (additive total)
- **Source tables:** `fct_sessions`, `mart_daily_metrics`
- **Aggregation rules:** Additive across city, date, platform, and app version. Aggregated separately to `(city, date)` before joining into `mart_daily_metrics`.
- **Known limitations:** Aggregated table; no user-level or session-to-order linkage.

### Cancellation Rate
- **Business definition:** Share of order attempts cancelled.
- **Mathematical definition:** $\text{cancellation\_rate} = \text{cancelled\_orders} / \text{total\_orders}$
- **Numerator / Denominator:** Numerator: `COUNT(*) FILTER (WHERE status = 'cancelled')`. Denominator: `COUNT(*)`.
- **Source tables:** `fct_orders`, `mart_daily_metrics`
- **Aggregation rules:** Ratio of sums. Return `NULL` when `total_orders = 0`.
- **Known limitations:** Does not capture cancellation reason.

### Payment Failure Rate
- **Business definition:** Share of order attempts that failed payment.
- **Mathematical definition:** $\text{payment\_failure\_rate} = \text{payment\_failed\_orders} / \text{total\_orders}$
- **Numerator / Denominator:** Numerator: `COUNT(*) FILTER (WHERE status = 'payment_failed')`. Denominator: `COUNT(*)`.
- **Source tables:** `fct_orders`, `mart_daily_metrics`
- **Aggregation rules:** Ratio of sums. Return `NULL` when `total_orders = 0`.
- **Known limitations:** Does not distinguish gateway vs user-initiated failure.

### CTR by City / Conversion Rate by Cuisine
- **CTR by City:** City-level `clicks / impressions` (ratio of sums per `restaurant_city`).
- **Conversion Rate by Cuisine:** Cuisine-level `attributed_delivered_orders / clicks` (ratio of sums per `restaurant_cuisine`).

## Attribution Window Decision

**Chosen:** 24 hours, same customer_id + same restaurant_id.

**Rationale:** The metric spec does not define an attribution window. A 24-hour
window is industry-standard for food delivery ads and limits false attribution
from delayed orders. Sensitivity analysis should test 1-hour, 6-hour, and 48-hour
windows to assess robustness.

## ROAS vs. Incremental ROAS Separation

Attributed ROAS and incremental ROAS must be kept strictly separate everywhere:
- SQL: separate CTEs/views
- Dashboards: separate cards with clear labels
- AI Analyst: separate metric entries in semantic YAML
- Documentation: explicit caveats on every reference
