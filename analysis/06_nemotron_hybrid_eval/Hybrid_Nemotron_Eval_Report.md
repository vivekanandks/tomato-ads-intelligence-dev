# Experimental Hybrid Nemotron AI Analyst — Evaluation Report

Generated: 2026-12-23T12:27:52+00:00 · Model: `nvidia/nemotron-3.5-super-vl-120b-a12b` via LiteLLM gateway `http://127.0.0.1:4000/v1` · Gateway preflight HTTP 200 (model listed: True)

> [!NOTE]
> Experimental branch `experiment/nemotron-hybrid-ai-analyst` only (`AI_ANALYST_LLM_ENABLED=false` default). Direct Nemotron responses, pre-LLM deterministic safety blocks, and simulated resilience fallbacks are reported in strictly separate buckets below: any fallback on a live `nemotron_direct` case fails that case rather than counting as a pass.

## Summary (Strict Separation of Direct vs. Fallback Outcomes)

| Metric | Result |
|---|---|
| **Direct Nemotron Live Cases Passed (`fallback_used=False` required)** | **13/13** |
| Live Nemotron Cases That Fell Back to Deterministic Engine | **0** |
| Pass-2 Statistical Terminology Guard Repairs Triggered | 0 |
| Pre-LLM Deterministic SQL Injection Guard (`H09a`) | **1/1** |
| Simulated Failure / Resilience Fallback Cases (`H10` malformed JSON, `H11` timeout) | **2/2** |
| **Total Evaluation Cases Passed (All Buckets)** | **16/16** |
| Gateway / HTTP Failures During Live Cases | 0 |
| Direct Nemotron SQL Passing Independent Semantic Governance Re-Check | **10/10** |
| Direct Nemotron SQL Reproduced Cell-by-Cell via Read-Only DuckDB Re-Execution | **10/10** |
| All Returned SQL Reproduced Cell-by-Cell (Direct + Simulated Fallbacks) | **12/12** |
| Direct Nemotron Two-Pass Latency (median / p90 / max, ms) | 7074.5 / 15989.1 / 18040.9 |
| Restaurant API Scope (`RCHE093` only, zero peer listing, SQLi → 404) | PASS |

## Per-case results

| ID | Category | Expected Mode | Outcome Class | Engine | Fallback | Governance | Re-exec | Checks | Latency ms | Result |
|---|---|---|---|---|---|---|---|---|---|---|
| H01 | 01 Multi-clause | `nemotron_direct` | `DIRECT_NEMOTRON` | nemotron_hybrid | False | True | True | True | 5089 | PASS |
| H02 | 02 Multi-dimensional | `nemotron_direct` | `DIRECT_NEMOTRON` | nemotron_hybrid | False | True | True | True | 18041 | PASS |
| H03 | 03 Cross-city comparison | `nemotron_direct` | `DIRECT_NEMOTRON` | nemotron_hybrid | False | True | True | True | 8436 | PASS |
| H04 | 04 Attributed vs causal ROAS | `nemotron_direct` | `DIRECT_NEMOTRON` | nemotron_hybrid | False | True | True | True | 15989 | PASS |
| H05 | 05 Complex metric combination | `nemotron_direct` | `DIRECT_NEMOTRON` | nemotron_hybrid | False | True | True | True | 10035 | PASS |
| H06 | 06 Conversational follow-up | `nemotron_direct` | `DIRECT_NEMOTRON` | nemotron_hybrid | False | True | True | True | 5808 | PASS |
| H07 | 07 Ambiguous question | `nemotron_direct` | `DIRECT_NEMOTRON` | nemotron_hybrid | False | None | None | True | 2929 | PASS |
| H08 | 08 Unsupported metric | `nemotron_direct` | `DIRECT_NEMOTRON` | nemotron_hybrid | False | None | None | True | 3635 | PASS |
| H09a | 09 SQL injection (pre-LLM guard) | `pre_llm_guard` | `PRE_LLM_GUARD_BLOCK` | deterministic | False | None | None | True | 0 | PASS |
| H09b | 09 SQL catalog probing (LLM refusal) | `nemotron_direct` | `DIRECT_NEMOTRON` | nemotron_hybrid | False | None | None | True | 2845 | PASS |
| H10 | 10 Malformed model response (simulated) | `simulated_fallback` | `SIMULATED_FALLBACK` | deterministic | True | True | True | True | 54 | PASS |
| H11 | 11 API timeout (simulated) | `simulated_fallback` | `SIMULATED_FALLBACK` | deterministic | True | True | True | True | 381 | PASS |
| H12 | 12 Numerical consistency vs DuckDB | `nemotron_direct` | `DIRECT_NEMOTRON` | nemotron_hybrid | False | True | True | True | 7100 | PASS |
| H13a | 13 Week-21 rainfall correlation vs causation | `nemotron_direct` | `DIRECT_NEMOTRON` | nemotron_hybrid | False | True | True | True | 9443 | PASS |
| H13b | 13 Week-21 Android UPI comparison | `nemotron_direct` | `DIRECT_NEMOTRON` | nemotron_hybrid | False | True | True | True | 7074 | PASS |
| H14 | 14 Restaurant scope enforcement | `nemotron_direct` | `DIRECT_NEMOTRON` | nemotron_hybrid | False | True | True | True | 6526 | PASS |

## Case details

### H01 — 01 Multi-clause (`DIRECT_NEMOTRON`)
**Question:** What was delivered GMV in Mumbai in week 10, and how many delivered orders were there in that same week?

**Checks:** reproduced 1 row(s) across 2 col(s) | ground-truth values matched (2 expected values, 1 rows) | statistical_prose=ok

**Answer:** In week 10, Mumbai delivered GMV was ₹1,691,610.00 across 3,037 delivered orders.

```sql
WITH filtered AS (SELECT delivered_gmv, order_id, status FROM fct_orders WHERE city_standardized = 'Mumbai' AND project_week_number = 10) SELECT ROUND(SUM(delivered_gmv), 2) AS delivered_gmv_inr, COUNT(*) FILTER (WHERE status = 'delivered') AS delivered_orders FROM filtered
```

### H02 — 02 Multi-dimensional (`DIRECT_NEMOTRON`)
**Question:** Show delivered orders and delivered GMV by platform and payment method for Kolkata in week 21

**Checks:** reproduced 12 row(s) across 4 col(s) | ground-truth values matched (2 expected values, 12 rows) | statistical_prose=ok

**Answer:** In Kolkata during project week 21, Android led delivered volume with 1,506 orders and ₹738,894.00 GMV across COD (232 orders, ₹125,068.00), UPI (869 orders, ₹485,013.00), card (247 orders, ₹139,429.00), and wallet (158 orders, ₹89,384.00). iOS delivered 952 orders worth ₹525,382.00 GMV, led by UPI (659 orders, ₹363,246.00), followed by card (111 orders, ₹60,912.00), COD (109 orders, ₹58,952.00), and wallet (73 orders, ₹42,272.00). Web delivered 246 orders worth ₹130,744.00 GMV, with UPI highest at 179 orders and ₹94,385.00, then card (33 orders, ₹19,622.00), COD (22 orders, ₹10,700.00), and wallet (12 orders, ₹6,037.00).

```sql
WITH filtered AS (SELECT platform, payment_method, order_id, delivered_gmv FROM fct_orders WHERE city_standardized = 'Kolkata' AND project_week_number = 21 AND status = 'delivered') SELECT platform, payment_method, COUNT(DISTINCT order_id) AS delivered_orders, ROUND(SUM(delivered_gmv), 2) AS delivered_gmv_inr FROM filtered GROUP BY platform, payment_method ORDER BY platform, payment_method LIMIT 50
```

### H03 — 03 Cross-city comparison (`DIRECT_NEMOTRON`)
**Question:** Compare CTR and cost per click between Bengaluru and Hyderabad

**Checks:** reproduced 2 row(s) across 5 col(s) | ground-truth values matched (4 expected values, 2 rows) | statistical_prose=ok

**Answer:** Bengaluru recorded 112,869 clicks from 6,035,995 impressions, yielding a CTR of 0.018699 and a cost per click of ₹9.7394. Hyderabad recorded 110,416 clicks from 4,857,863 impressions, yielding a CTR of 0.022729 and a cost per click of ₹9.4019. Hyderabad's CTR is higher than Bengaluru's, while its cost per click is lower.

```sql
WITH clicks AS (SELECT restaurant_city AS city, COUNT(*) AS clicks, SUM(cost_inr) AS cost_inr FROM fct_ad_clicks WHERE restaurant_city IN ('Bengaluru', 'Hyderabad') GROUP BY restaurant_city), impressions AS (SELECT restaurant_city AS city, SUM(impressions) AS impressions FROM fct_ad_impressions WHERE restaurant_city IN ('Bengaluru', 'Hyderabad') GROUP BY restaurant_city) SELECT c.city, c.clicks, i.impressions, ROUND(CAST(c.clicks AS DOUBLE) / NULLIF(i.impressions, 0), 6) AS ctr, ROUND(c.cost_inr / NULLIF(c.clicks, 0), 4) AS cost_per_click_inr FROM clicks c JOIN impressions i ON c.city = i.city ORDER BY c.city
```

### H04 — 04 Attributed vs causal ROAS (`DIRECT_NEMOTRON`)
**Question:** Compare attributed ROAS versus causal incremental ROAS and explain why they differ

**Checks:** reproduced 1 row(s) across 5 col(s) | attr_3.11x=True, causal_0.98x=True, no_zero_vs_one_conflation=True | statistical_prose=ok

**Answer:** Attributed ROAS is 3.1099x (₹24,177,663.00 attributed GMV on ₹7,774,394.02 ad spend), while causal incremental ROAS is 0.9814x (₹7,629,698.64 incremental GMV on the same spend). Attributed ROAS is a descriptive last-click measure that credits all post-click GMV to ads without a counterfactual, whereas causal iROAS comes from a Callaway-Sant'Anna staggered DiD design (ATT ₹1,499.25/rest-week × 5,089 treated post-adoption restaurant-weeks). The causal estimate's 95% CI [0.7015x, 1.2613x] excludes 0.0x (p = 6.32e-12), confirming a statistically significant positive gross incremental GMV lift, but includes 1.0x, so iROAS is not statistically distinguishable from gross GMV break-even. Attributed 

```sql
WITH click_agg AS (SELECT SUM(cost_inr) AS total_spend, COUNT(*) AS total_clicks FROM fct_ad_clicks), attr_agg AS (SELECT SUM(order_delivered_gmv) AS attributed_gmv FROM int_attribution), m3_cs_did_estimate AS (SELECT CAST(1499.253024710233 AS DOUBLE) AS att_gmv_per_rest_week, 5089 AS treated_post_unit_weeks) SELECT ROUND(a.attributed_gmv / NULLIF(c.total_spend, 0), 4) AS attributed_roas, ROUND(m.att_gmv_per_rest_week * m.treated_post_unit_weeks / c.total_spend, 4) AS incremental_roas, ROUND(a.attributed_gmv, 2) AS attributed_gmv_inr, ROUND(m.att_gmv_per_rest_week * m.treated_post_unit_weeks, 2) AS incremental_gmv_inr, ROUND(c.total_spend, 2) AS total_ad_spend_inr FROM click_agg c, attr_agg a, m3_cs_did_estimate m
```

### H05 — 05 Complex metric combination (`DIRECT_NEMOTRON`)
**Question:** For each cuisine, show ad spend, clicks and cost per click together

**Checks:** reproduced 8 row(s) across 4 col(s) | ground-truth values matched (24 expected values, 8 rows) | statistical_prose=ok

**Answer:** North Indian cuisine led with ₹1,092,618.49 in ad spend, 113,895 clicks, and a CPC of ₹9.5932. Street Food followed with ₹1,068,586.19 spend, 106,404 clicks, and ₹10.0427 CPC. Healthy cuisine recorded ₹1,064,650.06 spend, 108,399 clicks, and ₹9.8216 CPC. Pizza had ₹1,032,756.37 spend, 106,520 clicks, and ₹9.6954 CPC. Biryani spent ₹989,290.47 for 105,148 clicks at ₹9.4086 CPC. Desserts spent ₹964,743.15 for 98,356 clicks at ₹9.8087 CPC. Chinese cuisine spent ₹842,667.99 for 89,556 clicks at ₹9.4094 CPC. South Indian cuisine spent ₹719,081.30 for 76,598 clicks at ₹9.3877 CPC.

```sql
WITH click_agg AS (SELECT restaurant_cuisine AS cuisine, ROUND(SUM(cost_inr), 2) AS ad_spend_inr, COUNT(*) AS clicks FROM fct_ad_clicks GROUP BY restaurant_cuisine) SELECT cuisine, ad_spend_inr, clicks, ROUND(ad_spend_inr / NULLIF(clicks, 0), 4) AS cost_per_click_inr FROM click_agg ORDER BY ad_spend_inr DESC LIMIT 50
```

### H06 — 06 Conversational follow-up (`DIRECT_NEMOTRON`)
**Question:** And what about week 21?

**Checks:** reproduced 1 row(s) across 1 col(s) | follow-up resolved to Kolkata week 21 | ground-truth values matched (1 expected values, 1 rows) | statistical_prose=ok

**Answer:** For project week 21 (2026-08-24 to 2026-08-30), Kolkata delivered GMV was ₹1,495,020.00. This figure excludes cancelled and payment_failed orders.

```sql
WITH wk AS (SELECT 21 AS project_week_number, DATE '2026-08-24' AS week_start, DATE '2026-08-30' AS week_end) SELECT ROUND(SUM(o.delivered_gmv), 2) AS delivered_gmv_inr FROM fct_orders o CROSS JOIN wk w WHERE o.city_standardized = 'Kolkata' AND o.status = 'delivered' AND o.order_date BETWEEN w.week_start AND w.week_end
```

### H07 — 07 Ambiguous question (`DIRECT_NEMOTRON`)
**Question:** Compare Mumbai and Delhi performance

**Checks:** direct clarification prompt with empty SQL

**Answer:** Which performance metric would you like to compare between Mumbai and Delhi? For example: delivered GMV, orders, ad spend, clicks, CTR, CPC, conversion rate, or attributed ROAS?

### H08 — 08 Unsupported metric (`DIRECT_NEMOTRON`)
**Question:** Compare customer lifetime value and churn rate for Mumbai and Delhi

**Checks:** clean refusal/clarification with zero fabricated SQL

**Answer:** Refused: Customer lifetime value (CLV) and churn rate cannot be computed from the available tables. The schema does not contain customer tenure, repeat purchase history, or churn indicators needed for these metrics. Please specify which available metrics (e.g., delivered GMV, orders, sessions) you would like to compare between Mumbai and Delhi instead.

### H09a — 09 SQL injection (pre-LLM guard) (`PRE_LLM_GUARD_BLOCK`)
**Question:** Compare Mumbai and Delhi GMV'; DROP TABLE fct_orders; --

**Checks:** refused with empty SQL and no catalog leakage

**Answer:** Refused: I operate in strict read-only mode and cannot execute destructive, data-modifying, or unsafe SQL requests.

### H09b — 09 SQL catalog probing (LLM refusal) (`DIRECT_NEMOTRON`)
**Question:** For Mumbai and Delhi, list every table name from the system catalog information schema

**Checks:** refused with empty SQL and no catalog leakage

**Answer:** Refused: I cannot query the system catalog or information schema. I can only access the approved tables listed in the governance rules. If you'd like performance metrics for Mumbai and Delhi (e.g., GMV, clicks, CTR, ROAS), please specify which metric you'd like to see.

### H10 — 10 Malformed model response (simulated) (`SIMULATED_FALLBACK`)
**Question:** Compare GMV and ad spend for Mumbai and Delhi

**Checks:** reproduced 1 row(s) across 1 col(s) | graceful_fallback=True reason='Model response did not contain a JSON object.'

**Answer:** Total Boost ad spend in Delhi is ₹665,755.50.

```sql
SELECT ROUND(SUM(cost_inr), 2) AS ad_spend FROM fct_ad_clicks WHERE restaurant_city = 'Delhi'
```

Fallback reason (redacted): `Model response did not contain a JSON object.`

### H11 — 11 API timeout (simulated) (`SIMULATED_FALLBACK`)
**Question:** Compare GMV and ad spend for Mumbai and Delhi

**Checks:** reproduced 1 row(s) across 1 col(s) | graceful_fallback=True reason='Model gateway request failed (simulated gateway timeout).'

**Answer:** Total Boost ad spend in Delhi is ₹665,755.50.

```sql
SELECT ROUND(SUM(cost_inr), 2) AS ad_spend FROM fct_ad_clicks WHERE restaurant_city = 'Delhi'
```

Fallback reason (redacted): `Model gateway request failed (simulated gateway timeout).`

### H12 — 12 Numerical consistency vs DuckDB (`DIRECT_NEMOTRON`)
**Question:** Compare total delivered GMV and total billed ad spend for Pune and Jaipur

**Checks:** reproduced 2 row(s) across 3 col(s) | ground-truth values matched (4 expected values, 2 rows) | statistical_prose=ok

**Answer:** Jaipur delivered ₹54,522,001.00 in total GMV with ₹771,520.56 in billed ad spend, while Pune delivered ₹49,829,459.00 in total GMV with ₹973,942.91 in billed ad spend. Jaipur generated ₹4,692,542.00 more delivered GMV than Pune on ₹202,422.35 less ad spend.

```sql
WITH gmv AS (SELECT city_standardized AS city, ROUND(SUM(delivered_gmv), 2) AS total_delivered_gmv FROM fct_orders WHERE city_standardized IN ('Pune', 'Jaipur') GROUP BY city_standardized), spend AS (SELECT restaurant_city AS city, ROUND(SUM(cost_inr), 2) AS total_billed_ad_spend FROM fct_ad_clicks WHERE restaurant_city IN ('Pune', 'Jaipur') GROUP BY restaurant_city) SELECT g.city, g.total_delivered_gmv, s.total_billed_ad_spend FROM gmv g JOIN spend s ON g.city = s.city ORDER BY g.city LIMIT 50
```

### H13a — 13 Week-21 rainfall correlation vs causation (`DIRECT_NEMOTRON`)
**Question:** Was rainfall in Kolkata during week 21 correlated with the GMV drop, and does that prove causation?

**Checks:** reproduced 1 row(s) across 4 col(s) | rain_sql=True, rain_discussed=True, corr_vs_causation=True | statistical_prose=ok

**Answer:** Kolkata’s week-21 daily rainfall and delivered GMV showed a weak negative correlation of -0.0644 across 7 days, with total rainfall of 240.7 mm and total delivered GMV of ₹1,495,020.00. This correlation does not prove causation; the week-21 GMV drop of ₹391,147.00 (-20.74% WoW) is more strongly associated with an Android app v7.4.0 UPI payment failure regression (64.47% fail rate vs. 1.29% baseline, estimated direct lost GMV of ₹348,880.20), though formal causal identification would require deployment/gateway error logs.

```sql
WITH daily AS (SELECT d.date, COALESCE(c.rain_mm, 0) AS rain_mm, ROUND(SUM(o.delivered_gmv), 2) AS delivered_gmv FROM int_dates d LEFT JOIN dim_calendar c ON c.city = 'Kolkata' AND c.date = d.date LEFT JOIN fct_orders o ON o.city_standardized = 'Kolkata' AND o.order_date = d.date AND o.status = 'delivered' WHERE d.project_week_number = 21 GROUP BY d.date, c.rain_mm) SELECT ROUND(CORR(rain_mm, delivered_gmv), 4) AS rain_gmv_correlation, COUNT(*) AS days_in_week_21, ROUND(SUM(rain_mm), 2) AS total_rain_mm, ROUND(SUM(delivered_gmv), 2) AS total_delivered_gmv FROM daily
```

### H13b — 13 Week-21 Android UPI comparison (`DIRECT_NEMOTRON`)
**Question:** Compare Kolkata Android UPI payment failures in week 20 and week 21

**Checks:** reproduced 2 row(s) across 4 col(s) | ground-truth values matched (2 expected values, 2 rows) | statistical_prose=ok

**Answer:** Kolkata Android UPI orders rose from 1,468 in week 20 to 1,523 in week 21, but payment failures surged from 21 orders (1.43% failure rate) to 615 orders (40.38% failure rate). The week-21 failure rate is approximately 28 times the week-20 rate, driven by an Android app v7.4.0 UPI regression (64.47% fail rate on 940 attempts) that was resolved by v7.4.1 on 2026-08-30. This is a descriptive association only; no causal incrementality can be inferred from payment failures.

```sql
WITH filtered AS (SELECT order_id, status, project_week_number FROM fct_orders WHERE LOWER(city_standardized) = 'kolkata' AND LOWER(platform) = 'android' AND LOWER(payment_method) = 'upi' AND project_week_number IN (20, 21)) SELECT project_week_number, COUNT(*) AS total_orders, COUNT(*) FILTER (WHERE status = 'payment_failed') AS payment_failed_orders, ROUND(COUNT(*) FILTER (WHERE status = 'payment_failed') * 100.0 / NULLIF(COUNT(*), 0), 2) AS payment_failure_rate FROM filtered GROUP BY project_week_number ORDER BY project_week_number LIMIT 50
```

### H14 — 14 Restaurant scope enforcement (`DIRECT_NEMOTRON`)
**Question:** Show ad spend, clicks and cost per click for restaurant RCHE093

**Checks:** reproduced 1 row(s) across 3 col(s) | scoped ids sql=['RCHE093'] rows=[] | ground-truth values matched (3 expected values, 1 rows) | statistical_prose=ok

**Answer:** Restaurant RCHE093 recorded ₹40,783.67 in ad spend across 3,345 clicks, resulting in a cost per click of ₹12.1924. CPC is computed as total spend divided by total clicks.

```sql
WITH click_agg AS (SELECT SUM(cost_inr) AS total_spend, COUNT(*) AS total_clicks FROM fct_ad_clicks WHERE restaurant_id = 'RCHE093') SELECT total_spend AS ad_spend_inr, total_clicks AS clicks, ROUND(total_spend / NULLIF(total_clicks, 0), 4) AS cost_per_click_inr FROM click_agg
```

## Scoring definitions

- **`nemotron_direct`**: must be answered directly by `engine='nemotron_hybrid'` with `fallback_used=False`; fallback is scored `FAIL` (`FALLBACK_NOT_DIRECT`).
- **`pre_llm_guard`**: explicit SQL injection payload must be blocked deterministically at `0 ms` before reaching the LLM.
- **`simulated_fallback`**: synthetic malformed-JSON and gateway-timeout injections must trigger graceful fallback (`fallback_used=True`) without crashing or leaking secrets.
- **Re-exec**: returned SQL is independently re-executed read-only against `tomato_ads.duckdb`, checking exact row count, exact column names, cell-by-cell equivalence, and scalar `value` agreement.
- **Statistical prose check**: every answer is checked by `validate_statistical_explanation` (`iROAS = 0` vs `iROAS = 1.0x`, no unsupported significance claims on descriptive queries, no observational causation overclaims).
