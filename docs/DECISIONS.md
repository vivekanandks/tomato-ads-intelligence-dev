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

## Pending Decisions

| # | Decision Needed | Impact | Status |
|---|---|---|---|
| PD-01 | DiD estimator: Callaway–Sant'Anna vs. Sun–Abraham vs. TWFE | Incrementality estimate validity | Pending data structure confirmation |
| PD-02 | Attribution window sensitivity (1h/6h/24h/48h) | Conversion rate, Q4, Q6, Q15 | Pending |
| PD-03 | CTR with viewable_impressions denominator | Q3, Q7 robustness | Pending |
| PD-04 | Deployment platform selection | AI Analyst/dashboard availability | Pending |
