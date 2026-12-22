# M4 — Week-21 Kolkata GMV Root-Cause Investigation Report

**Anomaly:** Kolkata Week 21 (`2026-08-24` to `2026-08-30`) delivered GMV = **₹1,495,020.00**, down **−₹391,147.00 (−20.74%)** vs Week 20 (`₹1,886,167.00`).
**Identified Root Cause:** **Android app `v7.4.0` UPI payment-failure regression** during `2026-08-24`–`2026-08-29`, resolved by `v7.4.1` on `2026-08-30`.

## 1. Exact LMDI GMV Decomposition (Week 20 → Week 21)

Using `GMV = Sessions × (Attempts / Sessions) × (Delivered / Attempts) × AOV`:

| Factor | Week 20 | Week 21 | % Change | GMV Contribution (INR) | Share of Total Drop |
|---|---:|---:|---:|---:|---:|
| Sessions (Traffic) | 19,664 | 19,382 | -1.43% | -24,310.88 | 6.2% |
| Attempt Rate (Attempts/Sessions) | 0.1792 | 0.1798 | +0.36% | +6,058.72 | -1.5% |
| **Delivery Success Rate (Delivered/Attempts)** | **0.9492** | **0.7759** | **-18.26%** | **-339,282.13** | **86.7%** |
| AOV (INR / Delivered Order) | 564.05 | 552.89 | -1.98% | -33,612.71 | 8.6% |
| **Total** | **₹1,886,167.00** | **₹1,495,020.00** | **−20.74%** | **−₹391,147.00** | **100.0%** |

## 2. Segment Isolation: Android `7.4.0` × UPI

- **Android `7.4.0` × UPI in Kolkata (Week 21):** **`606` payment failures out of `940` attempts (`64.47%` failure rate)** vs Week-20 Kolkata UPI baseline (`1.29%`).
- **Excess payment failures attributable to `7.4.0` × UPI:** **`593.9` orders**.
- **Estimated direct GMV loss from excess failures:** **`₹348,880.20`** (~`89.2%` of the total −₹391,147 WoW drop!).
- All other segments remained near baseline: Android `7.3.5` (`1.06%`), Android `7.4.1` (`1.61%`), iOS `7.3.4` (`1.68%`), web (`0.78%`), COD (`2.29%`), card (`1.64%`), wallet (`1.14%`).

## 3. Ruling Out Confounders (Correlation vs. Causation)

- **Rainfall (confounder ruled out):** Weekly rainfall rose from `90.8 mm` (W20) to `240.7 mm` (W21). However, on **`2026-08-30`**, rainfall was still **`29.1 mm`** while payment failures collapsed from **`25.47%`** (`2026-08-29`) to **`1.54%`**, coinciding with the `v7.4.1` release. Moreover, rain affected all platforms equally, whereas the failure spike hit Android `7.4.0` × UPI exclusively.
- **Festivals:** `0` festival days in Kolkata during Week 21 (Raksha Bandhan on `2026-08-28` did not apply to Kolkata in `calendar.csv`).
- **Rollout timing / Boost:** Treatment adoption did not cause payment failures; all-India GMV actually rose **+0.59%** (`+₹100,744`) in Week 21.
- **Data quality:** Deduplication and city standardization were applied upstream in M1.1–M1.3; missing `customer_id` is unrelated to payment status.

## 4. Limitations

1. Observational incident analysis: exact deployment timestamps of `v7.4.0`/`v7.4.1` and payment-gateway error codes are not in the dataset; an experiment/rollback log would be required for formal causal proof.
2. Secondary retry/churn effects (customers abandoning after a failed UPI attempt) are not captured separately from `sessions`.

## 5. Artifacts & Figures

- `analysis/04_root_cause/kolkata_weekly_metrics.csv`
- `analysis/04_root_cause/kolkata_w21_segments.csv`
- `analysis/04_root_cause/kolkata_w20_w21_daily.csv`
- `analysis/04_root_cause/root_cause_summary.json`
- `analysis/04_root_cause/figures/fig1_kolkata_weekly_gmv.png`
- `analysis/04_root_cause/figures/fig2_daily_payfail_vs_rain.png`
- `analysis/04_root_cause/figures/fig3_lmdi_decomposition.png`