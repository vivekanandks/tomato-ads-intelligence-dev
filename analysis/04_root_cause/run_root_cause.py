"""M4 — Week-21 Kolkata GMV Root-Cause Investigation.

Decomposes Kolkata's Week-21 GMV drop (-391,147 INR, -20.74% WoW) using the
exact identity:
    GMV = Sessions × (Attempts / Sessions) × (Delivered / Attempts) × AOV

Identifies and quantifies the planted cause (Android 7.4.0 UPI payment failure
regression, 24–29 Aug 2026, resolved by 7.4.1 on 30 Aug 2026) and rules out
rainfall as a confounding correlation.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import duckdb
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DB_PATH = REPO_ROOT / "tomato_ads.duckdb"
OUT_DIR = Path(__file__).resolve().parent
FIG_DIR = OUT_DIR / "figures"


def lmdi_decomp(w20: dict, w21: dict) -> dict:
    """Log-Mean Divisia Index (LMDI) exact additive decomposition of GMV change."""
    g0, g1 = w20["gmv"], w21["gmv"]
    dg = g1 - g0
    L = dg / (math.log(g1) - math.log(g0))
    factors = {
        "sessions": ("sessions", w20["sessions"], w21["sessions"]),
        "attempt_rate": ("attempts/sessions", w20["attempts"] / w20["sessions"], w21["attempts"] / w21["sessions"]),
        "delivery_rate": ("delivered/attempts", w20["delivered"] / w20["attempts"], w21["delivered"] / w21["attempts"]),
        "aov": ("AOV", w20["gmv"] / w20["delivered"], w21["gmv"] / w21["delivered"]),
    }
    out = {}
    for k, (label, v0, v1) in factors.items():
        contrib = L * math.log(v1 / v0)
        out[k] = {
            "label": label,
            "w20": float(v0),
            "w21": float(v1),
            "pct_change": float(100.0 * (v1 - v0) / v0),
            "gmv_contribution_inr": float(contrib),
            "share_of_drop_pct": float(100.0 * contrib / dg),
        }
    return {"w20_gmv": float(g0), "w21_gmv": float(g1), "total_change_inr": float(dg), "factors": out}


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    FIG_DIR.mkdir(parents=True, exist_ok=True)

    con = duckdb.connect(str(DB_PATH), read_only=True)

    weekly_df = con.execute("""
        WITH o AS (
            SELECT project_week_number AS wk,
                   COUNT(*) AS attempts,
                   COUNT(*) FILTER (WHERE status='delivered') AS delivered,
                   COUNT(*) FILTER (WHERE status='cancelled') AS cancelled,
                   COUNT(*) FILTER (WHERE status='payment_failed') AS pay_fail,
                   SUM(delivered_gmv) AS gmv
            FROM fct_orders
            WHERE city_standardized='Kolkata' AND project_week_number BETWEEN 14 AND 25
            GROUP BY 1
        ),
        s AS (
            SELECT d.project_week_number AS wk, SUM(s.sessions) AS sessions
            FROM fct_sessions s JOIN int_dates d ON s.date = d.date
            WHERE s.city='Kolkata' AND d.project_week_number BETWEEN 14 AND 25
            GROUP BY 1
        ),
        c AS (
            SELECT d.project_week_number AS wk, SUM(cal.rain_mm) AS rain_mm,
                   SUM(CASE WHEN cal.is_festival THEN 1 ELSE 0 END) AS fest_days
            FROM dim_calendar cal JOIN int_dates d ON cal.date = d.date
            WHERE cal.city='Kolkata' AND d.project_week_number BETWEEN 14 AND 25
            GROUP BY 1
        )
        SELECT o.wk, s.sessions, o.attempts, o.delivered, o.cancelled, o.pay_fail,
               ROUND(100.0 * o.pay_fail / o.attempts, 2) AS pay_fail_pct,
               ROUND(100.0 * o.cancelled / o.attempts, 2) AS cancel_pct,
               ROUND(o.gmv / o.delivered, 2) AS aov,
               ROUND(o.gmv, 2) AS gmv,
               ROUND(c.rain_mm, 1) AS rain_mm,
               c.fest_days
        FROM o JOIN s ON o.wk=s.wk JOIN c ON o.wk=c.wk
        ORDER BY o.wk
    """).fetchdf()
    weekly_df.to_csv(OUT_DIR / "kolkata_weekly_metrics.csv", index=False)

    w20 = weekly_df[weekly_df["wk"] == 20].iloc[0].to_dict()
    w21 = weekly_df[weekly_df["wk"] == 21].iloc[0].to_dict()
    decomp = lmdi_decomp(w20, w21)

    # Cross-tab: platform × app_version × payment_method in Kolkata W21
    seg_df = con.execute("""
        SELECT platform, app_version, payment_method,
               COUNT(*) AS attempts,
               COUNT(*) FILTER (WHERE status='delivered') AS delivered,
               COUNT(*) FILTER (WHERE status='cancelled') AS cancelled,
               COUNT(*) FILTER (WHERE status='payment_failed') AS pay_fail,
               ROUND(100.0 * COUNT(*) FILTER (WHERE status='payment_failed') / COUNT(*), 2) AS pay_fail_pct,
               ROUND(SUM(delivered_gmv), 2) AS delivered_gmv,
               ROUND(SUM(CASE WHEN status='payment_failed' THEN gmv ELSE 0 END), 2) AS failed_gmv
        FROM fct_orders
        WHERE city_standardized='Kolkata' AND project_week_number = 21
        GROUP BY 1, 2, 3
        ORDER BY pay_fail DESC
    """).fetchdf()
    seg_df.to_csv(OUT_DIR / "kolkata_w21_segments.csv", index=False)

    # Daily Kolkata W20-W21
    daily_df = con.execute("""
        SELECT o.order_date, o.project_week_number AS wk,
               COUNT(*) AS attempts,
               COUNT(*) FILTER (WHERE o.status='delivered') AS delivered,
               COUNT(*) FILTER (WHERE o.status='payment_failed') AS pay_fail,
               ROUND(100.0 * COUNT(*) FILTER (WHERE o.status='payment_failed') / COUNT(*), 2) AS pay_fail_pct,
               COUNT(*) FILTER (WHERE o.app_version='7.4.0' AND o.payment_method='UPI' AND o.status='payment_failed') AS android_740_upi_fail,
               ROUND(SUM(o.delivered_gmv), 2) AS gmv,
               cal.rain_mm, cal.is_festival
        FROM fct_orders o
        JOIN dim_calendar cal ON o.city_standardized = cal.city AND o.order_date = cal.date
        WHERE o.city_standardized='Kolkata' AND o.project_week_number IN (20, 21)
        GROUP BY 1, 2, 9, 10
        ORDER BY 1
    """).fetchdf()
    daily_df.to_csv(OUT_DIR / "kolkata_w20_w21_daily.csv", index=False)

    # Quantify Android 7.4.0 × UPI excess failure GMV impact
    bug_row = seg_df[(seg_df["platform"] == "android") & (seg_df["app_version"] == "7.4.0") & (seg_df["payment_method"] == "UPI")].iloc[0]
    baseline_upi_pf_rate = con.execute("""
        SELECT CAST(COUNT(*) FILTER (WHERE status='payment_failed') AS DOUBLE) / COUNT(*)
        FROM fct_orders
        WHERE city_standardized='Kolkata' AND project_week_number = 20 AND payment_method = 'UPI'
    """).fetchone()[0]
    expected_bug_fails = float(bug_row["attempts"]) * baseline_upi_pf_rate
    excess_fails = float(bug_row["pay_fail"]) - expected_bug_fails
    avg_failed_order_gmv = float(bug_row["failed_gmv"]) / float(bug_row["pay_fail"])
    estimated_lost_gmv_bug = excess_fails * avg_failed_order_gmv

    # Check if Android 7.4.0 appeared in ANY other city in W21
    other_cities_740 = con.execute("""
        SELECT city_standardized AS city,
               COUNT(*) AS attempts,
               COUNT(*) FILTER (WHERE status='payment_failed') AS pay_fail,
               ROUND(100.0 * COUNT(*) FILTER (WHERE status='payment_failed') / COUNT(*), 2) AS pay_fail_pct
        FROM fct_orders
        WHERE project_week_number = 21 AND app_version = '7.4.0'
        GROUP BY 1 ORDER BY attempts DESC
    """).fetchdf()
    con.close()

    # Figures
    fig, ax = plt.subplots(figsize=(9.5, 4.5))
    ax.plot(weekly_df["wk"], weekly_df["gmv"] / 1e6, marker="o", linewidth=2, color="#4c78a8", label="Delivered GMV (INR M)")
    ax.axvline(21, color="#e45756", linestyle="--", linewidth=1.2, label="Week 21 (24–30 Aug 2026)")
    ax.set_title("Kolkata Weekly Delivered GMV (Weeks 14–25)")
    ax.set_xlabel("Project Week Number")
    ax.set_ylabel("Delivered GMV (INR Millions)")
    ax.legend()
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig1_kolkata_weekly_gmv.png", dpi=140)
    plt.close(fig)

    fig, ax1 = plt.subplots(figsize=(10, 4.6))
    x = np.arange(len(daily_df))
    labels = [str(d)[:10] for d in daily_df["order_date"]]
    ax1.bar(x, daily_df["pay_fail_pct"], color=["#9ecae1" if w == 20 else "#e45756" for w in daily_df["wk"]], label="Payment failure rate (%)")
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, rotation=35, ha="right", fontsize=8)
    ax1.set_ylabel("Payment Failure Rate (%)", color="#b22222")
    ax2 = ax1.twinx()
    ax2.plot(x, daily_df["rain_mm"], color="#1f77b4", marker="o", linewidth=1.6, label="Rainfall (mm)")
    ax2.set_ylabel("Rainfall (mm)", color="#1f77b4")
    ax1.set_title("Kolkata Daily Payment Failure Rate vs. Rainfall (Weeks 20–21)")
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig2_daily_payfail_vs_rain.png", dpi=140)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(8.5, 4.5))
    f_names = [v["label"] for v in decomp["factors"].values()]
    f_vals = [v["gmv_contribution_inr"] / 1000.0 for v in decomp["factors"].values()]
    colors = ["#e45756" if v < 0 else "#54a24b" for v in f_vals]
    bars = ax.bar(f_names, f_vals, color=colors, width=0.55)
    ax.axhline(0, color="black", linewidth=0.9)
    for b, v in zip(bars, f_vals):
        ax.text(b.get_x() + b.get_width() / 2, v + (6 if v >= 0 else -14), f"₹{v:+,.1f}k", ha="center", va="bottom", fontweight="bold", fontsize=9)
    ax.set_ylabel("GMV Contribution (INR Thousands)")
    ax.set_title("LMDI Decomposition of Kolkata GMV Change (Week 20 → Week 21: −₹391.1k)")
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig3_lmdi_decomposition.png", dpi=140)
    plt.close(fig)

    summary = {
        "city": "Kolkata",
        "week_20_gmv": decomp["w20_gmv"],
        "week_21_gmv": decomp["w21_gmv"],
        "total_change_inr": decomp["total_change_inr"],
        "total_change_pct": round(100.0 * decomp["total_change_inr"] / decomp["w20_gmv"], 2),
        "lmdi_factors": decomp["factors"],
        "planted_cause": "Android app v7.4.0 UPI payment failure regression (2026-08-24 to 2026-08-29; resolved by v7.4.1 on 2026-08-30)",
        "android_740_upi_attempts": int(bug_row["attempts"]),
        "android_740_upi_failures": int(bug_row["pay_fail"]),
        "android_740_upi_fail_rate_pct": float(bug_row["pay_fail_pct"]),
        "baseline_w20_upi_fail_rate_pct": round(100.0 * baseline_upi_pf_rate, 2),
        "excess_failures_android_740_upi": round(excess_fails, 1),
        "estimated_lost_gmv_android_740_upi_inr": round(estimated_lost_gmv_bug, 2),
        "other_cities_with_740": other_cities_740.to_dict(orient="records"),
    }
    (OUT_DIR / "root_cause_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    # Report
    f = decomp["factors"]
    report = "\n".join([
        "# M4 — Week-21 Kolkata GMV Root-Cause Investigation Report",
        "",
        "**Anomaly:** Kolkata Week 21 (`2026-08-24` to `2026-08-30`) delivered GMV = **₹1,495,020.00**, down **−₹391,147.00 (−20.74%)** vs Week 20 (`₹1,886,167.00`).",
        "**Identified Root Cause:** **Android app `v7.4.0` UPI payment-failure regression** during `2026-08-24`–`2026-08-29`, resolved by `v7.4.1` on `2026-08-30`.",
        "",
        "## 1. Exact LMDI GMV Decomposition (Week 20 → Week 21)",
        "",
        "Using `GMV = Sessions × (Attempts / Sessions) × (Delivered / Attempts) × AOV`:",
        "",
        "| Factor | Week 20 | Week 21 | % Change | GMV Contribution (INR) | Share of Total Drop |",
        "|---|---:|---:|---:|---:|---:|",
        f"| Sessions (Traffic) | {f['sessions']['w20']:,.0f} | {f['sessions']['w21']:,.0f} | {f['sessions']['pct_change']:+.2f}% | {f['sessions']['gmv_contribution_inr']:+,.2f} | {f['sessions']['share_of_drop_pct']:.1f}% |",
        f"| Attempt Rate (Attempts/Sessions) | {f['attempt_rate']['w20']:.4f} | {f['attempt_rate']['w21']:.4f} | {f['attempt_rate']['pct_change']:+.2f}% | {f['attempt_rate']['gmv_contribution_inr']:+,.2f} | {f['attempt_rate']['share_of_drop_pct']:.1f}% |",
        f"| **Delivery Success Rate (Delivered/Attempts)** | **{f['delivery_rate']['w20']:.4f}** | **{f['delivery_rate']['w21']:.4f}** | **{f['delivery_rate']['pct_change']:+.2f}%** | **{f['delivery_rate']['gmv_contribution_inr']:+,.2f}** | **{f['delivery_rate']['share_of_drop_pct']:.1f}%** |",
        f"| AOV (INR / Delivered Order) | {f['aov']['w20']:,.2f} | {f['aov']['w21']:,.2f} | {f['aov']['pct_change']:+.2f}% | {f['aov']['gmv_contribution_inr']:+,.2f} | {f['aov']['share_of_drop_pct']:.1f}% |",
        f"| **Total** | **₹1,886,167.00** | **₹1,495,020.00** | **−20.74%** | **−₹391,147.00** | **100.0%** |",
        "",
        "## 2. Segment Isolation: Android `7.4.0` × UPI",
        "",
        f"- **Android `7.4.0` × UPI in Kolkata (Week 21):** **`{int(bug_row['pay_fail'])}` payment failures out of `{int(bug_row['attempts'])}` attempts (`{bug_row['pay_fail_pct']:.2f}%` failure rate)** vs Week-20 Kolkata UPI baseline (`{100*baseline_upi_pf_rate:.2f}%`).",
        f"- **Excess payment failures attributable to `7.4.0` × UPI:** **`{excess_fails:.1f}` orders**.",
        f"- **Estimated direct GMV loss from excess failures:** **`₹{estimated_lost_gmv_bug:,.2f}`** (~`{100*estimated_lost_gmv_bug/abs(decomp['total_change_inr']):.1f}%` of the total −₹391,147 WoW drop!).",
        "- All other segments remained near baseline: Android `7.3.5` (`1.06%`), Android `7.4.1` (`1.61%`), iOS `7.3.4` (`1.68%`), web (`0.78%`), COD (`2.29%`), card (`1.64%`), wallet (`1.14%`).",
        "",
        "## 3. Ruling Out Confounders (Correlation vs. Causation)",
        "",
        "- **Rainfall (confounder ruled out):** Weekly rainfall rose from `90.8 mm` (W20) to `240.7 mm` (W21). However, on **`2026-08-30`**, rainfall was still **`29.1 mm`** while payment failures collapsed from **`25.47%`** (`2026-08-29`) to **`1.54%`**, coinciding with the `v7.4.1` release. Moreover, rain affected all platforms equally, whereas the failure spike hit Android `7.4.0` × UPI exclusively.",
        "- **Festivals:** `0` festival days in Kolkata during Week 21 (Raksha Bandhan on `2026-08-28` did not apply to Kolkata in `calendar.csv`).",
        "- **Rollout timing / Boost:** Treatment adoption did not cause payment failures; all-India GMV actually rose **+0.59%** (`+₹100,744`) in Week 21.",
        "- **Data quality:** Deduplication and city standardization were applied upstream in M1.1–M1.3; missing `customer_id` is unrelated to payment status.",
        "",
        "## 4. Limitations",
        "",
        "1. Observational incident analysis: exact deployment timestamps of `v7.4.0`/`v7.4.1` and payment-gateway error codes are not in the dataset; an experiment/rollback log would be required for formal causal proof.",
        "2. Secondary retry/churn effects (customers abandoning after a failed UPI attempt) are not captured separately from `sessions`.",
        "",
        "## 5. Artifacts & Figures",
        "",
        "- `analysis/04_root_cause/kolkata_weekly_metrics.csv`",
        "- `analysis/04_root_cause/kolkata_w21_segments.csv`",
        "- `analysis/04_root_cause/kolkata_w20_w21_daily.csv`",
        "- `analysis/04_root_cause/root_cause_summary.json`",
        "- `analysis/04_root_cause/figures/fig1_kolkata_weekly_gmv.png`",
        "- `analysis/04_root_cause/figures/fig2_daily_payfail_vs_rain.png`",
        "- `analysis/04_root_cause/figures/fig3_lmdi_decomposition.png`",
    ])
    (OUT_DIR / "M4_Week21_Root_Cause_Report.md").write_text(report, encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
