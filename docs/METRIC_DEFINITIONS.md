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
- **Formula:** SUM(items_value_inr + delivery_fee_inr − discount_inr) WHERE status = 'delivered'
- **Grain:** order
- **Type:** descriptive
- **Denominator:** n/a

### Ad Spend
- **Formula:** SUM(cost_inr) from ad_clicks
- **Grain:** click
- **Type:** descriptive
- **Denominator:** n/a

### CTR
- **Formula:** COUNT(clicks) / SUM(impressions)
- **Grain:** campaign × day for impressions; click-level for clicks
- **Type:** descriptive
- **Denominator:** impressions served
- **Note:** Sensitivity test with viewable_impressions as denominator.

### Conversion Rate
- **Formula:** COUNT(attributed delivered orders) / COUNT(clicks)
- **Attribution:** same customer_id + same restaurant_id, order_ts within 24h after click_ts
- **Grain:** click → order
- **Type:** descriptive
- **Denominator:** clicks

### Attributed ROAS
- **Formula:** SUM(attributed GMV) / SUM(ad spend)
- **Attributed GMV:** GMV from orders attributed to ads (per conversion rate definition)
- **Type:** descriptive (attributed)
- **Note:** Sales reports ~3x. Must reproduce and validate.

### Incremental ROAS
- **Formula:** estimated incremental GMV / ad spend
- **Incremental GMV:** GMV lift from DiD estimate (treatment vs. control, staggered rollout)
- **Type:** causal
- **Note:** Strictly separate from attributed ROAS. Never label attributed as incremental.

### CTR by City
- **Formula:** city-level clicks / city-level impressions
- **Type:** descriptive

### Conversion Rate by Cuisine
- **Formula:** cuisine-level attributed orders / cuisine-level clicks
- **Type:** descriptive

### Cancellation Rate
- **Formula:** COUNT(cancelled orders) / COUNT(all orders)
- **Type:** descriptive

### Payment Failure Rate
- **Formula:** COUNT(payment_failed orders) / COUNT(all orders)
- **Type:** descriptive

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
