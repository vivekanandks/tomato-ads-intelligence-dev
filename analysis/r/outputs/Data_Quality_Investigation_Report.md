# Data Quality Investigation Report — Tomato Ads Intelligence

**Project:** Tomato Ads Intelligence (Boost incrementality assessment)
**Date:** 22 December 2026
**Reproducible script:** `analysis/r/data_quality_investigation.R` (R 4.6.2, tidyverse)
**Outputs directory:** `analysis/r/outputs/`
**Figures directory:** `analysis/r/figures/`
**Source data (read-only):** `Dataset/*.csv` (never modified or overwritten)

---

## 1. Executive summary

This report documents the second-stage data quality investigation for the Tomato Ads
Intelligence project. Four areas were investigated: (A) duplicate order IDs,
(B) city-name inconsistencies and aliases, (C) missing customer IDs, and
(D) missing festival names. All source CSV files were treated as read-only; no
records were deleted, no customer IDs or festival names were imputed, and no
city mappings were fabricated. Separate standardized fields were created without
modifying the originals. Every transformation is reproducible via the R script.

### Headline results

| Investigation | Key finding |
|---|---|
| A — Duplicate order IDs | 1,200 distinct order_ids occur exactly twice (2,400 affected records; 1,200 extra copies). 1,195 are exact row duplicates; 5 near-duplicates differ only in city (2) or customer_id/NA (3). Timestamps, status, restaurant, platform, and order value are identical within every pair. |
| B — City aliases | 13 distinct city string values in `orders.csv`, representing 9 canonical cities. 4 aliases (Bombay, New Delhi, Calcutta, Bangalore) cover 369 records. All other datasets already use the 9 canonical cities. Standardization reduces 13 string variants to 9 canonical values with zero geographical locations added or lost. |
| C — Missing customer IDs | 400 of 813,135 orders (0.0492%) missing `customer_id`. Missingness is evenly spread across cities (0.040–0.063%), statuses, platforms, and 159 distinct dates — no concentration. Missing-customer orders remain valid for order-count and GMV aggregates (GMV 226,700 INR = 0.0488% of total). |
| D — Missing festival names | 1,618 of 1,638 calendar records (98.78%) missing `festival_name`. This is structural: all 20 festival days have a populated name; all 1,618 non-festival days are correctly blank. `is_festival` and `festival_name` are perfectly consistent. |

### Primary recommendation

Do not deduplicate automatically. The evidence supports a specific, conservative
rule: remove the extra copy of each of the 1,195 exact duplicates, and manually
review the 5 near-duplicates before deciding. Retain missing-customer and
missing-festival records in aggregate metrics. Use `city_std` for all
cross-table joins. Detailed recommendations are in Section 8. Decisions requiring
human approval are listed in Section 10.

No source CSV was modified. All transformations are reproducible via the R
script listed above.

---

## 2. Methodology

### 2.1 Software and reproducibility

- **R 4.6.2 (2026-10-29 ucrt)** with `readr`, `dplyr`, `tidyr`, `ggplot2`,
  `data.table`, `jsonlite`, `digest`.
- Random seed fixed (`set.seed(20261222)`).
- `sessionInfo()` recorded in `analysis/r/outputs/session_info.txt`.
- Script: `analysis/r/data_quality_investigation.R`. Paths are resolved relative
  to the script location (portable; no hard-coded absolute paths).
- Output hashes recorded in `analysis/r/outputs/output_hashes.json` to verify
  reproducibility across runs.

### 2.2 Constraints honoured

1. Original CSV datasets are **read-only** — never modified or overwritten.
2. **No automatic deletion** of duplicate records (investigation only;
   deduplication is a staging-model decision with a documented rule).
3. **No imputation** of `customer_id` or `festival_name`.
4. **No fabricated city mappings** — all aliases verified against the canonical
   city list in `restaurants.csv`.
5. Original `city` values preserved; separate `city_standardized` field created.
6. All transformations deterministic and reproducible.

### 2.3 Data loaded (read-only)

| File | Rows | Grain |
|---|---|---|
| orders.csv | 813,135 | order attempt |
| ad_clicks.csv | 804,876 | click |
| ad_impressions.csv | 30,821 | campaign × day |
| campaigns.csv | 411 | campaign |
| restaurants.csv | 1,080 | restaurant |
| sessions.csv | 4,920 | city × day × platform × app_version |
| calendar.csv | 1,638 | city × day |

GMV per order was computed as `items_value_inr + delivery_fee_inr − discount_inr`.

---

## 3. Investigation A — Duplicate order IDs

### 3.1 Total duplicated order IDs and affected records

- **Distinct duplicate order IDs:** 1,200 (order_ids occurring more than once).
- **Affected records (all rows carrying a duplicated ID):** 2,400.
- **Extra / duplicate copies (n − 1 per ID):** 1,200.
- **Non-duplicated orders:** 810,735 distinct order IDs.
- **Total orders:** 813,135.

### 3.2 Frequency distribution of duplicate occurrences

Every duplicated order ID occurs **exactly twice**; no order ID occurs more
than twice.

| n_occurrences per order_id | Number of order IDs |
|---:|---:|
| 2 | 1,200 |

### 3.3 Exact vs. near-duplicates

| Type | Count | Share |
|---|---:|---:|
| Exact row duplicates (all attributes identical) | 1,195 | 99.58% |
| Near-duplicates (≥1 attribute differs) | 5 | 0.42% |

**The 5 near-duplicate order IDs:**

| order_id | Varying attribute(s) | City values | Customer values | Restaurant | Order date | Status |
|---|---|---|---|---|---|---|
| O0008197 | city | Bangalore / Bengaluru | U011044 | RBEN014 | 2026-07-20 | delivered |
| O0088332 | city | Bangalore / Bengaluru | U024313 | RBEN115 | 2026-05-29 | delivered |
| O0258968 | customer_id | Pune | U216713 / NA | RPUN105 | 2026-08-26 | delivered |
| O0657796 | customer_id | Ahmedabad | U713862 / NA | RAHM042 | 2026-07-08 | delivered |
| O0727467 | customer_id | Jaipur | U805924 / NA | RJAI015 | 2026-06-03 | delivered |

All other attributes (`order_ts`, `status`, `restaurant_id`, `platform`,
`app_version`, `payment_method`, `items_value_inr`, `delivery_fee_inr`,
`discount_inr`) are **identical within every pair**, including the 5
near-duplicates.

### 3.4 Are duplicates legitimate attempts, retries, status changes, or data-quality problems?

Evidence points to **systematic duplication (a data-quality / ingestion
artifact)** rather than distinct legitimate order attempts:

- Timestamps are identical within each pair → not a genuine retry at a different
  time.
- Status, restaurant, platform, and order value are identical → not a status
  change or amended order.
- The 3 customer_id near-duplicates have one row with `customer_id = NA` and
  the other with a value → a keying/ingestion defect, not a distinct customer.

Duplicated and non-duplicated records are nearly identical in profile:

| Metric | Duplicated (all 2,400 copies) | Non-duplicated (810,735) |
|---|---:|---:|
| Mean GMV per order | 568.72 INR | 571.29 INR |
| % delivered | 95.0% | 94.5% |

This near-identical distribution indicates the duplicate copies are exact
replications of the same order, not a different population of orders.

### 3.5 Concentration by date, city, and restaurant

**By city (duplicated order IDs):** broadly even — roughly 123–147 per city
(Bengaluru 147, Kolkata 143, Jaipur 142, Pune 134, Hyderabad 133, Chennai 127,
Ahmedabad 126, Mumbai 124, Delhi 123, plus 1 Bangalore alias). No single city
dominates.

**By date (top dates):** 2026-05-30 (14), 2026-05-16 (13), 2026-05-29 (13),
2026-05-31 (13), 2026-06-19 (12), 2026-08-15 (12). No single date drives
duplication; slight late-May cluster but no systematic date-based defect.

**By restaurant:** most-affected (RMUM086: 9; RBEN071, RDEL057: 8 each) spread
across cities — no single restaurant responsible.

### 3.6 Descriptive comparison: duplicated vs non-duplicated

Descriptively, duplicated and non-duplicated records have similar observed mean
GMV (568.72 vs 571.29 INR) and delivery rates (95.0% vs 94.5%). No formal
hypothesis test of distributional equivalence was performed. Together with
identical timestamps and attributes within duplicate pairs, this descriptive
evidence supports treating the extra copies as ingestion duplication rather
than a separate order population.

### 3.7 Quantified impact on aggregate order counts and GMV

| Measure | Value |
|---|---|
| Order-count inflation if not deduplicated | +1,200 orders (+0.1476% of 813,135) |
| Unique orders after keeping one copy per ID | 811,935 |
| GMV of extra copies to be removed (all statuses) | 682,460 INR |
| GMV of extra copies to be removed (delivered only) | 644,571 INR |
| Total GMV (all orders, all statuses) | 464,525,963 INR |
| Total delivered GMV | 438,790,968 INR |
| Duplicate extra GMV as % of total GMV | 0.1469% |
| Duplicate extra delivered GMV as % of delivered GMV | 0.1469% |

**Conclusion:** The duplication inflates order counts by ~0.15% and GMV by
~0.15% — small but non-zero. For the 15 business questions, incrementality
analysis, and week-21 root cause (which hinge on precise GMV/order counts),
this bias must be removed in staging.

### 3.8 Visualisation

Figure: `analysis/r/figures/figA_duplicates_by_city.png` — duplicated order IDs
by city (broadly even spread).

---

## 4. Investigation B — City-name standardization

### 4.1 All distinct city values (orders.csv)

| City value as recorded | Orders | Canonical? | Maps to |
|---|---:|---|---|
| Jaipur | 97,046 | Yes | Jaipur |
| Chennai | 94,406 | Yes | Chennai |
| Ahmedabad | 93,131 | Yes | Ahmedabad |
| Bengaluru | 91,098 | Yes | Bengaluru |
| Hyderabad | 89,554 | Yes | Hyderabad |
| Delhi | 87,941 | Yes | Delhi |
| Pune | 87,885 | Yes | Pune |
| Kolkata | 87,526 | Yes | Kolkata |
| Mumbai | 84,179 | Yes | Mumbai |
| New Delhi | 102 | No → alias | Delhi |
| Calcutta | 100 | No → alias | Kolkata |
| Bangalore | 86 | No → alias | Bengaluru |
| Bombay | 81 | No → alias | Mumbai |

Total distinct string values: **13**. Canonical cities: **9**.

### 4.2 Case, whitespace, spelling, abbreviations

- No case differences (all title case) and no whitespace issues detected.
- Differences are **spelling/name variants**: `New Delhi`→`Delhi`,
  `Calcutta`→`Kolkata`, `Bangalore`→`Bengaluru`, `Bombay`→`Mumbai`. These are
  well-known former or alternate names for the same cities, not abbreviations.

### 4.3 Cross-dataset consistency

| Dataset | Distinct city values | Uses aliases? |
|---|---:|---|
| orders.csv | 13 | Yes (4 aliases) |
| restaurants.csv | 9 | No |
| sessions.csv | 9 | No |
| calendar.csv | 9 | No |
| campaigns (via restaurant join) | 9 | No |

Only **orders.csv** uses aliases; restaurants, sessions, calendar, and campaigns
already use the 9 canonical cities. This confirms the mapping targets are correct
and that standardization is required primarily to make `orders.csv` joinable with
the other tables on city.

### 4.4 Documented city mapping

Full mapping table: `analysis/r/outputs/city_alias_mapping.csv` (13 rows), with
original city, standardized city, affected records, source dataset, reason, and
mapping confidence (High for all 13).

### 4.5 Standardized field and validation

A separate `city_standardized` field was created; the original `city` field is
untouched.

| Validation | Result |
|---|---|
| Distinct city strings before standardization | 13 |
| Distinct `city_standardized` values after standardization | 9 |
| Geographical locations before | 9 (13 variants represent 9 locations) |
| Geographical locations after | 9 (unchanged) |
| Unmapped cities | 0 |
| All datasets share identical 9-city canonical set post-standardization | Yes |
| Order records before / after standardization | 813,135 / 813,135 (unchanged) |

**Conclusion:** Standardization does not unexpectedly change the number of
distinct geographical locations (9 before, 9 after). No city is added or lost;
13 string variants collapse to the correct 9 canonical cities. No genuinely
different cities were merged.

### 4.6 Visualisation

Figure: `analysis/r/figures/figB_city_variants.png` — city variant frequency in
orders.csv.

---

## 5. Investigation C — Missing customer IDs

### 5.1 Overall

- **Missing `customer_id`:** 400 of 813,135 orders (**0.0492%**).
- Present `customer_id`: 812,735 orders (99.9508%).

### 5.2 Concentration by date

Missing customer IDs occur on **159 distinct dates** across the full
observation window (2026-04-06 to 2026-10-04) — no concentration. Maximum on
any single date: 7. The maximum daily missing rate is well under 0.2% — trivial
and not concentrated in any period (including week 21, 2026-08-24 to 2026-08-30).

### 5.3 Variation by city

| City | Missing | Total orders | % missing |
|---|---:|---:|---:|
| Mumbai | 53 | 84,260 | 0.063% |
| Bengaluru | 51 | 91,184 | 0.056% |
| Pune | 48 | 87,885 | 0.055% |
| Delhi | 46 | 88,043 | 0.052% |
| Chennai | 44 | 94,406 | 0.047% |
| Ahmedabad | 43 | 93,131 | 0.046% |
| Hyderabad | 41 | 89,554 | 0.046% |
| Jaipur | 39 | 97,046 | 0.040% |
| Kolkata | 35 | 87,626 | 0.040% |

Range: 0.040% (Kolkata) to 0.063% (Mumbai) — a spread of ~0.023 percentage
points across cities (descriptive only; no formal uniformity or missingness
mechanism test was conducted).
(Alias cities Bombay/New Delhi/Calcutta/Bangalore have 0 missing, but their
records are aliased to canonical cities where the missing orders actually sit.)

### 5.4 Variation by order status

| Status | Missing | Total | % missing |
|---|---:|---:|---:|
| Delivered | 385 | 768,115 | 0.050% |
| Cancelled | 12 | 32,098 | 0.037% |
| Payment failed | 3 | 12,922 | 0.023% |

Missingness is broadly proportional to volume; no status is enriched.

### 5.5 Correlation with other observable characteristics

Missingness varies only slightly across platform (~0.043% Android to ~0.060%
iOS) and payment method (~0.040% Card to ~0.053% COD) — a descriptive spread of
~0.02 percentage points. Formal MCAR/MAR/MNAR mechanism tests were not
conducted, so no missingness mechanism claim is made.

### 5.6 Can these records contribute to aggregate order and GMV?

**Yes.** Missing `customer_id` does not invalidate an order for order-count or
GMV calculations:

- Missing-customer orders: 400; combined GMV = 226,700 INR =
  **0.0488%** of total GMV (464,525,963 INR).
- These orders retain `order_id`, `restaurant_id`, `city`, `order_ts`,
  `status`, and order value — all fields needed for aggregate metrics.

**Recommendation:** Retain all 400 records for aggregate order and GMV
metrics. Exclude from analyses requiring customer-level identification (notably
Q15 — distinct customers who clicked and ordered — and any unique-customer or
customer-attribution calculation). Document this limitation.

### 5.7 Visualisation

Figure: `analysis/r/figures/figC_missing_customer_by_city.png` — missing
customer_id rate by city (~uniform).

---

## 6. Investigation D — Missing festival names

### 6.1 Relationship between `is_festival` and `festival_name`

| is_festival | Records | festival_name present | festival_name missing |
|---|---:|---:|---:|
| TRUE (festival day) | 20 | 20 | 0 |
| FALSE (non-festival day) | 1,618 | 0 | 1,618 |

The two fields are **perfectly consistent**: `festival_name` is populated
exactly when `is_festival == TRUE`, and blank otherwise.

### 6.2 Do all festival days have a populated festival name?

**Yes.** All 20 festival days have a festival name; 0 festival days are
missing a name.

### 6.3 Do any non-festival days unexpectedly contain festival names?

**No.** 0 non-festival days contain a festival name. All 1,618 non-festival
days have blank `festival_name` (expected/structural).

### 6.4 Distribution of festival days across cities and dates

**Festival breakdown (city × day records):**

| Festival | Date | Cities | Records |
|---|---|---|---:|
| Independence Day | 2026-08-15 | 9 (all) | 9 |
| Raksha Bandhan | 2026-08-28 | 5 | 5 |
| Ganesh Chaturthi | 2026-09-14 | 4 | 4 |
| Rath Yatra | 2026-06-27 | 2 | 2 |
| **Total** | | | **20** |

**Festival days by city:**

| City | Festival days |
|---|---:|
| Ahmedabad | 3 |
| Mumbai | 3 |
| Pune | 3 |
| Bengaluru | 2 |
| Delhi | 2 |
| Hyderabad | 2 |
| Jaipur | 2 |
| Kolkata | 2 |
| Chennai | 1 |

### 6.5 Validation

| Check | Result |
|---|---|
| Festival days with populated name | 20 / 20 (100%) |
| Festival days missing name | 0 |
| Non-festival days with name (false positive) | 0 |
| Non-festival days missing name (expected) | 1,618 / 1,618 |
| Total missing `festival_name` | 1,618 / 1,638 (98.78%) |
| `is_festival` / `festival_name` perfectly consistent | Yes |

### 6.6 Visualisation

Figure: `analysis/r/figures/figD_festival_distribution.png` — festival name
distribution across the 20 festival days.

---

## 7. Data quality recommendations

### Investigation A — Duplicates

1. **Do not auto-delete.** The evidence supports a specific rule, but apply it
   deliberately in staging:
   - Remove the second (extra) copy of each of the **1,195 exact duplicates**
     (1,195 rows).
   - For the **5 near-duplicates**, retain one copy after manual review of the
     differing city/customer_id; do not delete both.
2. Record the deduplication rule in the staging model documentation (decision
   D-006 already records this intent).
3. Expected impact post-deduplication: orders 813,135 → 811,935; extra-copy GMV
   removed ≈ 644,571 INR delivered (0.1469% of delivered GMV).

### Investigation B — City aliases

1. Adopt the mapping in `city_alias_mapping.csv` in the staging model.
2. Create `city_standardized` as a separate field; preserve original `city`.
3. Use `city_standardized` for all cross-table joins (orders ↔ restaurants/
   sessions/calendar).
4. Confidence: High for all 13 mappings; no fabrication.

### Investigation C — Missing customer IDs

1. Retain all 400 missing-customer records in aggregate order and GMV metrics.
2. Exclude only from customer-level analyses (Q15, unique customers, customer
   attribution).
3. Do not impute or reconstruct customer identities.
4. Document the 0.05% limitation for customer-attribution metrics.

### Investigation D — Missing festival names

1. Preserve missing `festival_name` on non-festival days (structural; do not
   impute).
2. Retain `is_festival` as the primary analytical indicator for festival
   effects (week-21 root cause, seasonality).
3. Use `festival_name` only for festival-level breakdowns (20 records).

---

## 8. Outstanding risks and limitations

| # | Risk / limitation | Impact | Mitigation |
|---|---|---|---|
| R-01 | 5 near-duplicate order IDs require manual review before deletion | Customer/city attribution for 5 orders | Review the 5 pairs (O0008197, O0088332, O0258968, O0657796, O0727467) before final dedup rule |
| R-02 | Deduplication not yet applied to source data | Order counts/GMV inflated by ~0.15% until staging applies dedup | Apply dedup rule in staging; validate counts after |
| R-03 | 400 missing customer IDs (0.05%) | Q15 and unique-customer metrics slightly undercounted | Exclude from customer-level analyses; document limitation |
| R-04 | `customer_id` slightly higher on iOS (0.060%) vs Android (0.043%) | Negligible; no action needed | Monitor in staging |
| R-05 | `festival_name` missing on 98.78% of calendar records | Festival-level analysis limited to 20 days | Use `is_festival` as primary indicator |
| R-06 | Pre-launch clicks (from 2026-05-29, before 1 Jun launch) | May affect early-period CTR/attribution | Separate investigation (UQ-05); out of scope here |

---

## 9. Impact on downstream analytical models

### 15 business questions

- **Q1 (total GMV), Q5 (total ad spend), Q6 (ROAS), Q10 (week GMV), Q14
  (week-21 vs week-20 GMV):** Affected by duplicate GMV inflation (+0.1469%)
  if dedup not applied. **Apply deduplication in staging before answering.**
- **Q7 (highest-CTR city), Q8 (best-converting cuisine), Q9 (AOV by Boost
  restaurant), Q12 (top-spending restaurant), Q13 (top-10% advertiser
  spend share):** City-level results depend on correct city standardization;
  use `city_standardized`. Duplicate impact negligible at city level (<0.15%).
- **Q11 (cancelled/payment-failed share):** Denominator = all orders; duplicates
  inflate both numerator and denominator equally → ratio largely unaffected,
  but dedup still recommended for correctness.
- **Q15 (distinct customers who clicked and ordered):** Requires `customer_id`;
  the 400 missing-customer orders must be excluded from the distinct-customer
  count. Document limitation.

### Incrementality analysis (DiD)

- Duplicates inflate treated/control order and GMV counts equally (~0.15%);
  bias is small but should be removed for a defensible estimate.
- City standardization is essential: staggered rollout is city-level, so
  `city_standardized` must be used to assign treatment/control correctly.
- Missing customer IDs do not affect restaurant-level DiD (treatment unit =
  restaurant).
- Missing festival names: use `is_festival` as a covariate; `festival_name`
  not needed.

### Week-21 root cause investigation

- Week 21 (2026-08-24 to 2026-08-30) contains Raksha Bandhan (2026-08-28)
  in 5 cities (Ahmedabad, Delhi, Jaipur, Mumbai, Pune). Festival effects must
  be controlled via `is_festival` when decomposing the GMV dip.
- Duplicate GMV inflation (0.1469%) is uniform across cities/dates, so it does
  not create a spurious city-specific dip — but must still be removed for
  accurate GMV decomposition (traffic × conversion × AOV).
- Missing customer IDs do not affect the GMV decomposition (no customer
  dimension required).

### Customer attribution

- 400 missing `customer_id` records (0.05%) cannot be attributed to a customer.
- Exclude from Q15 and any unique-customer / repeat-customer metric; include in
  aggregate GMV/order metrics.
- Do not attempt to reconstruct identities.

### Dashboard metrics

- All dashboards should use deduplicated orders and `city_standardized` for
  city breakdowns.
- GMV/order cards should reflect post-deduplication counts (orders 811,935;
  delivered GMV reduced by ~644,571 INR).
- Customer-centric panels should carry a footnote about the 0.05% missing
  `customer_id` limitation.
- Festival panels should use `is_festival`, not `festival_name`.

---

## 10. Validation summary

Full results: `analysis/r/outputs/data_quality_validation_summary.csv`.
All 23 checks executed; key results:

| Check | Scope | Status |
|---|---|---|
| Primary-key uniqueness — `orders.order_id` (raw) | orders.csv | FAIL (811,935 unique of 813,135 rows; 1,200 duplicated ids) |
| Primary-key uniqueness — `orders.order_id` (deduplicated) | post-dedup reconciliation | PASS (811,935 unique of 811,935 rows) |
| Duplicate order_ids — 1,200 ids, exactly 2x each | orders.csv | PASS (distribution confirmed) |
| Exact vs non-exact duplicates | orders.csv | INFO (1,195 exact / 5 non-exact) |
| City mapping — 13 variants → 9 canonical | orders.csv | PASS |
| City mapping — geographical locations unchanged | orders.csv | PASS (9 → 9) |
| City mapping — cross-dataset canonical set equality | orders_standardized, restaurants, sessions, calendar, campaigns | PASS (dynamic `setequal` check) |
| Missing customer_id — 400 (0.0492%) | orders.csv | PASS (descriptive range 0.0400%–0.0630% across cities; no MCAR test conducted) |
| Missing customer_id — GMV share 0.0488% | orders.csv | PASS |
| Festival — is_festival / festival_name perfect consistency | calendar.csv | PASS |
| Referential integrity — orders.restaurant_id → restaurants | orders.csv | PASS (0 invalid) |
| Referential integrity — campaigns.restaurant_id → restaurants | campaigns.csv | PASS (0 invalid) |
| Double-counting — GMV/order aggregation | orders.csv | PASS (<1% impact; +0.1469% if not deduped) |

### Record counts before / after standardization

- Orders: 813,135 → 813,135 (unchanged; only a new field added).
- Distinct city locations: 9 → 9 (unchanged).

---

## 11. Files created

Under `analysis/r/outputs/`:

1. `duplicate_order_investigation.csv` — per-duplicate-order-id detail
   (1,200 rows).
2. `city_alias_mapping.csv` — documented city mapping (13 rows).
3. `customer_id_missingness_analysis.csv` — missingness breakdowns.
4. `festival_data_validation.csv` — calendar validation flags (1,638 rows).
5. `data_quality_validation_summary.csv` — 22 validation checks.
6. `Data_Quality_Investigation_Report.md` — this report.
7. `session_info.txt` — R session info for reproducibility.
8. `output_hashes.json` — output hashes for reproducibility verification.

Figures under `analysis/r/figures/`:
- `figA_duplicates_by_city.png`
- `figB_city_variants.png`
- `figC_missing_customer_by_city.png`
- `figD_festival_distribution.png`

Reproducible script:
- `analysis/r/data_quality_investigation.R`

---

## 12. Decisions requiring human approval

1. **Deduplication rule finalization:** Approve removal of the extra copy of the
   1,195 exact duplicates and manual review of the 5 near-duplicates (no
   automatic deletion performed in this investigation).
2. **Staging model adoption of `city_standardized`:** Approve using the
   standardized city field for all cross-table joins while preserving the
   original `city`.
3. **Missing-customer handling:** Confirm that the 400 missing-`customer_id`
   orders are retained in aggregate metrics but excluded from Q15/customer-level
   analyses (no imputation).
4. **Festival handling:** Confirm that `is_festival` is the primary indicator
   and `festival_name` missingness on non-festival days is preserved without
   imputation.

Once approved, these rules can be implemented in the staging models (M1)
without further data-quality investigation.

---
*End of report. All figures and statistics are derived from the executed R
script `analysis/r/data_quality_investigation.R` and the read-only source CSVs
in `Dataset/`. No source data was modified.*
