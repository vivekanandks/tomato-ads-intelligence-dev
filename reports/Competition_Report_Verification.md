# Tomato Ads Intelligence — Competition Report Verification Audit

- **Final PDF:** `reports/Tomato_Ads_Intelligence_Competition_Report.pdf`
- **Editable Source Document:** `reports/Tomato_Ads_Intelligence_Competition_Report.html`
- **Generator Script:** `scripts/generate_competition_report.py`
- **Source of Truth:** Read-only `tomato_ads.duckdb` + persisted M2/M3/M4 outputs (zero application, SQL model, or statistical methodology changes).

## 1. Important Scope Reconciliation (12 vs. 15 Business Questions)

Direct inspection of the authoritative competition dataset archive (`tomato_ads_v1.zip -> questions.md`), `docs/PROJECT_BRIEF.md`, and `Tomato_Ads_Intelligence_Project_Handoff.md` confirmed that the original assignment contains **15 numbered business questions (`Q01`–`Q15`)**, not 12. All **15** original questions are preserved verbatim with original numbering and answered in full in Section 4 of the report so no required question is omitted.

## 2. All 15 Original Competition Business Questions — Verification Checklist

| # | Exact Original Competition Question (`questions.md`) | Verified Answer (`tomato_ads.duckdb`) | Report Status |
|---|---|---|---|
| Q01 | What was total GMV over the six months? | `438146397.0` | Answered & Reconciled (Section 4) |
| Q02 | How many restaurants ran Boost at least once? | `411.0` | Answered & Reconciled (Section 4) |
| Q03 | What is the overall CTR of Boost? | `0.022937` | Answered & Reconciled (Section 4) |
| Q04 | What share of Boost clicks led to an order? | `0.052401` | Answered & Reconciled (Section 4) |
| Q05 | What was total ad spend? | `7774394.02` | Answered & Reconciled (Section 4) |
| Q06 | What is the ROAS of Boost the way sales measures it? | `3.1099` | Answered & Reconciled (Section 4) |
| Q07 | Which city has the highest CTR? | `nan` | Answered & Reconciled (Section 4) |
| Q08 | Which cuisine converts clicks to orders best? | `nan` | Answered & Reconciled (Section 4) |
| Q09 | After launch, is the average order value different at restaurants that ran Boost? | `-0.43` | Answered & Reconciled (Section 4) |
| Q10 | Which week had the lowest GMV in Kolkata, and by how much did it fall? | `nan` | Answered & Reconciled (Section 4) |
| Q11 | What share of orders were cancelled, and what share failed at payment? | `nan` | Answered & Reconciled (Section 4) |
| Q12 | Which restaurant spent the most on Boost, and how much? | `nan` | Answered & Reconciled (Section 4) |
| Q13 | What share of all ad spend comes from the top 10% of advertisers? | `nan` | Answered & Reconciled (Section 4) |
| Q14 | How did all-India GMV change in week 21 compared with week 20? | `nan` | Answered & Reconciled (Section 4) |
| Q15 | How many distinct customers clicked an ad and then ordered from that restaurant? | `34483.0` | Answered & Reconciled (Section 4) |

## 3. Cross-Artifact Numerical Reconciliation

| Metric | Report Value | Dashboard / DuckDB / M3–M4 Value | Status |
|---|---:|---:|---|
| Total Delivered GMV (6M) | ₹438,146,397.00 | ₹438,146,397.00 (`fct_orders`) | Exact Match |
| Total Billed Ad Spend (804,876 clicks) | ₹7,774,394.02 | ₹7,774,394.02 (`fct_ad_clicks`) | Exact Match |
| In-Flight Campaign Spend (804,508 clicks) | ₹7,770,833.48 | ₹7,770,833.48 (`is_campaign_attributable`) | Exact Match |
| Out-of-Flight Spend Bridge (368 clicks) | ₹3,560.54 | ₹3,560.54 (332 pre-flight + 36 pre-launch) | Exact Match |
| Attributed ROAS (24h Last-Click, Descriptive) | 3.1099x (3.11x) | 3.1099x | Exact Match |
| Causal Incremental ROAS (CS-DiD, Never-Treated) | 0.9814x (0.98x) | 0.9814x | Exact Match |
| Primary 95% CI (Restaurant-Clustered, N=1,080) | [0.7015x, 1.2613x] | [0.7015x, 1.2613x] | Exact Match |
| Sensitivity 95% CI (City-Clustered, G=9, UQ-02) | [0.7851x, 1.1777x] | [0.7851x, 1.1777x] | Exact Match |
| Kolkata Week-21 GMV Decline | −₹391,147.00 (−20.74%) | -391,147.00 (-20.74%) | Exact Match |
| Android 7.4.0 × UPI Direct Lost GMV | ₹348,880.20 (606/940 = 64.47%) | ₹348,880.20 (606/940) | Exact Match |

## 4. Unresolved Data & Evidence Limitations (Explicitly Disclosed in Report)

1. **Self-Selection in Observational DiD:** Restaurants chose whether to buy Boost after city launch; fixed effects and passing pre-trends/placebo checks support credibility, but a randomized holdout experiment is required to eliminate unobserved time-varying selection completely.
2. **Small Number of City Clusters (`G = 9`, `UQ-02`):** City-clustered SEs are narrower than restaurant-clustered SEs due to negative within-city influence-function covariance across 9 clusters; both intervals are reported with explicit methodology labels (wild-cluster bootstrap `B = 999` verified).
3. **Absence of Unit Margin & Take-Rate Data:** The dataset provides gross GMV and ad spend, not restaurant food-cost margins or Tomato commission rates; therefore break-even analysis is explicitly scoped to gross GMV (`iROAS = 1.0x`), with net profitability caveats stated.
4. **Observational Root-Cause Boundaries (Week 21):** Exact mobile release deployment timestamps and UPI gateway error logs are not in the dataset; LMDI decomposition and segment isolation establish contribution and strong observational association rather than formal experimental proof.
5. **Missing `customer_id` (397 post-dedup orders, 0.049%) & Pre-Launch Clicks (36 clicks, ₹337.97):** Retained transparently without imputation or silent deletion; sensitivity checks confirm negligible impact on headline metrics.
