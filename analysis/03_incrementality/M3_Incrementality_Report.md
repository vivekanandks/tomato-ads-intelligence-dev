# M3 — Causal Incrementality Analysis Report

**Primary Estimator:** Callaway–Sant'Anna (2021) Group-Time ATT (`ATT(g, t)`), never-treated controls (resolving `PD-01`)
**Attribution Policy:** Last-click, 24h window (`D-012`, adopted as operational canonical policy for descriptive attributed ROAS — resolving `PD-05`)
**Panel:** Balanced restaurant × project_week (`1,080 × 26 = 28,080` rows), 2026-04-06 to 2026-10-04
**Reproducible script:** `analysis/03_incrementality/run_incrementality.py`

## 1. Executive Summary

- **Estimated incremental GMV per treated restaurant-week (ATT):** **₹1,499.25** (95% CI restaurant-clustered: `[₹1,071.66, ₹1,926.84]`, p = `6.317e-12`; city-clustered SE = `₹152.99`, wild-cluster bootstrap SE = `₹155.50`).
- **Estimated incremental delivered orders per treated restaurant-week (ATT):** **2.71** (95% CI: `[2.09, 3.33]`, p = `1.549e-17`).
- **Total incremental GMV (5,089 treated post-adoption restaurant-weeks):** **₹7,629,698.64** (95% CI: `[₹5,453,691.61, ₹9,805,705.67]`).
- **Total incremental delivered orders:** **13,781** (95% CI: `[10,612, 16,950]`).
- **Causal Incremental ROAS (iROAS):** **0.98x** (95% CI: `[0.70x, 1.26x]` vs total ad spend ₹7,774,394.02; city-clustered 95% CI: `[0.79x, 1.18x]`).
- **Attributed ROAS (Sales / 24h last-click):** **3.11x** — **3.17×** the causal iROAS estimate, because last-click attribution credits organic orders that would have happened without Boost.

## 2. Treatment & Control Design

- **Treated restaurants:** `411` restaurants that ran a Boost campaign (each has exactly 1 campaign; 1:1 with `dim_campaigns`).
- **Never-treated controls:** `669` restaurants across all 9 cities (`67–79` per city).
- **Staggered adoption cohorts (6 cohorts, 2 city rollout waves):**
  - Group 1 (launch `2026-06-01`: Bengaluru, Chennai, Hyderabad, Pune): W9 (`54`), W10 (`53`), W11 (`66`).
  - Group 2 (launch `2026-07-27`: Ahmedabad, Delhi, Jaipur, Kolkata, Mumbai): W17 (`89`), W18 (`78`), W19 (`71`).
- **Early campaign endings:** `77` of `411` campaigns ended before `2026-10-04`. Primary estimate uses ITT across all post-adoption weeks (`e ≥ 0`); active-campaign-only check is included in Section 5.
- **Panel reconciliation:** `28,080` rows; exact match to `fct_orders` (`811,935` orders, `₹438,146,397.00` delivered GMV) and `fct_ad_clicks` (`₹7,774,394.02` ad spend).

## 3. Estimator Selection (`PD-01` Resolution)

Conventional two-way fixed effects (TWFE) is vulnerable to negative-weighting bias under staggered adoption when treatment effects vary across cohorts or over time. We adopt **Callaway–Sant'Anna (2021) group-time ATT(`g, t`)** with never-treated controls as the primary estimator and report TWFE only as a diagnostic check. Universal base period `g − 1` is used so event-study leads directly test parallel trends.

## 4. Cohort-Level ATT Results (Delivered GMV)

| Cohort Week | Restaurants | ATT GMV (INR/wk) | 95% CI (Rest-Clustered) | p-value | City-Clustered SE |
|---:|---:|---:|---|---:|---:|
| W9 | 54 | 1,541.80 | [515.77, 2,567.83] | 0.003227 | 356.53 |
| W10 | 53 | 1,197.24 | [129.03, 2,265.44] | 0.02804 | 440.07 |
| W11 | 66 | 1,072.41 | [129.74, 2,015.08] | 0.02576 | 214.83 |
| W17 | 89 | 1,737.88 | [684.53, 2,791.24] | 0.001222 | 501.39 |
| W18 | 78 | 1,557.13 | [462.98, 2,651.27] | 0.005281 | 530.02 |
| W19 | 71 | 2,253.65 | [1,230.09, 3,277.21] | 1.593e-05 | 257.13 |

## 5. Parallel Trends, Placebo & Robustness Checks

- **Joint pre-trends Wald test (GMV, `e = −8 … −2`):** `χ²(7) = 8.17`, `p = 0.3181`.
- **Joint pre-trends Wald test (Orders, `e = −8 … −2`):** `χ²(7) = 7.68`, `p = 0.3618`.
- **Placebo test (-6w shifted cohorts, pre-actual weeks only, GMV):** ATT = `₹325.77`, `p = 0.1459`.

| Specification | ATT (per rest-week) | 95% CI (Rest-Clustered) | p-value (Rest) | City SE | Pre-trend p |
|---|---:|---|---:|---:|---:|
| CS-DiD never-treated (Primary, GMV) | 1,499.25 | [1,071.66, 1,926.84] | 6.317e-12 | 152.99 | 0.3181 |
| CS-DiD not-yet-treated (GMV) | 1,482.61 | [1,052.02, 1,913.20] | 1.492e-11 | 153.44 | 0.3758 |
| CS-DiD same-city never-treated (GMV) | 1,521.12 | [1,084.64, 1,957.61] | 8.461e-12 | 0.00 | 0.4723 |
| CS-DiD active-campaign weeks only (GMV) | 1,672.99 | [1,239.34, 2,106.64] | 3.983e-14 | 148.85 | 0.3181 |
| CS-DiD Group 1 cohorts W9-W11 (GMV) | 1,266.58 | [682.42, 1,850.73] | 2.14e-05 | 154.57 | 0.6573 |
| CS-DiD Group 2 cohorts W17-W19 (GMV) | 1,814.77 | [1,195.06, 2,434.47] | 9.482e-09 | 308.50 | 0.1291 |
| CS-DiD Placebo (-6w shift, pre-period, GMV) | 325.77 | [-113.37, 764.91] | 0.1459 | 243.38 | 0.3949 |
| CS-DiD never-treated (Orders) | 2.71 | [2.09, 3.33] | 1.549e-17 | 0.20 | 0.3618 |
| CS-DiD never-treated (AOV) | 0.48 | [-8.20, 9.16] | 0.9135 | 3.29 | 0.2731 |
| TWFE diagnostic (GMV) | 1,632.70 | [1,401.80, 1,863.61] | 1.124e-43 | n/a | n/a |
| TWFE diagnostic (Orders) | 2.97 | [2.61, 3.34] | 1.319e-57 | n/a | n/a |

## 6. Attributed ROAS vs. Causal Incremental ROAS

| Metric | Numerator (INR) | Denominator (INR) | Ratio | Type |
|---|---:|---:|---:|---|
| Attributed ROAS (24h last-click, `D-012`) | 24,177,663.00 | 7,774,394.02 | **3.1099x** | Descriptive (NOT causal) |
| Incremental ROAS (CS-DiD, never-treated) | 7,629,698.64 | 7,774,394.02 | **0.9814x** | Causal ATT estimate |
| Incremental ROAS (in-flight spend sensitivity) | 7,629,698.64 | 7,770,833.48 | **0.9818x** | Causal sensitivity |

## 7. Assumptions, Limitations & Business Interpretation

1. **Parallel trends:** Supported visually (`fig1_parallel_trends_gmv.png`, `fig2_event_study_gmv.png`) and checked via joint Wald test and -6w placebo test.
2. **Self-selection within cities:** Restaurants chose whether to buy Boost. Fixed effects absorb time-invariant differences, but time-varying unobserved shocks coinciding with adoption cannot be ruled out completely.
3. **Few city clusters (`UQ-02`):** Only 9 cities exist, so city-clustered SEs and Rademacher wild cluster bootstrap SEs are reported alongside restaurant-clustered SEs.
4. **SUTVA / spillovers:** Treated restaurants could cannibalize nearby control restaurants within the same city, which would bias `ATT` upward. Same-city vs cross-city controls are compared in the robustness table.
5. **Attribution vs incrementality:** Last-click attribution overstates Boost's incremental return because many clicking customers would have ordered organically from the same restaurant.

## 8. Generated Visualisations

- `analysis/03_incrementality/figures/fig1_parallel_trends_gmv.png`
- `analysis/03_incrementality/figures/fig2_event_study_gmv.png`
- `analysis/03_incrementality/figures/fig3_event_study_orders.png`
- `analysis/03_incrementality/figures/fig4_roas_comparison.png`