"""Generate the 2-page Executive Readout PDF (M7) using actual repo results.

Uses matplotlib.backends.backend_pdf.PdfPages (zero extra dependencies).
Output: docs/Tomato_Ads_Executive_Readout.pdf
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
import pandas as pd


REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_PDF = REPO_ROOT / "docs" / "Tomato_Ads_Executive_Readout.pdf"
M2_CSV = REPO_ROOT / "analysis" / "02_business_questions" / "business_questions_results.csv"
M3_JSON = REPO_ROOT / "analysis" / "03_incrementality" / "incrementality_summary.json"
M4_JSON = REPO_ROOT / "analysis" / "04_root_cause" / "root_cause_summary.json"
M3_ES_IMG = REPO_ROOT / "analysis" / "03_incrementality" / "figures" / "fig2_event_study_gmv.png"
M3_ROAS_IMG = REPO_ROOT / "analysis" / "03_incrementality" / "figures" / "fig4_roas_comparison.png"
M4_LMDI_IMG = REPO_ROOT / "analysis" / "04_root_cause" / "figures" / "fig3_lmdi_decomposition.png"


def main() -> None:
    m3 = json.loads(M3_JSON.read_text(encoding="utf-8"))
    m4 = json.loads(M4_JSON.read_text(encoding="utf-8"))
    m2 = pd.read_csv(M2_CSV).set_index("question_number")

    OUT_PDF.parent.mkdir(parents=True, exist_ok=True)
    with PdfPages(OUT_PDF) as pdf:
        # ---- PAGE 1: Executive Summary & Causal Incrementality ----
        fig1 = plt.figure(figsize=(8.27, 11.69))  # A4 portrait
        fig1.text(0.06, 0.94, "Tomato Ads Intelligence — Executive Readout", fontsize=20, fontweight="bold", color="#111827")
        fig1.text(0.06, 0.912, "Does Boost create incremental value? Evidence from staggered rollout DiD & Week-21 root-cause audit", fontsize=10, color="#4b5563")
        fig1.text(0.06, 0.892, "Page 1 of 2  |  Data: 6 Apr – 4 Oct 2026 (1.65M rows, 9 cities, 1,080 restaurants)  |  Dec 2026", fontsize=8.5, color="#6b7280")

        # KPI headline strip
        kpis = [
            ("Total Delivered GMV", f"₹{float(m2.loc['Q01','primary_value'])/1e6:.1f}M"),
            ("Total Ad Spend", f"₹{float(m2.loc['Q05','primary_value'])/1e6:.2f}M"),
            ("Attributed ROAS (Sales)", f"{m3['attributed_roas']:.2f}x"),
            ("Causal iROAS (CS-DiD)", f"{m3['incremental_roas']:.2f}x"),
        ]
        for i, (lbl, val) in enumerate(kpis):
            ax_k = fig1.add_axes([0.06 + i * 0.225, 0.805, 0.205, 0.068])
            ax_k.set_facecolor("#f3f4f6")
            ax_k.set_xticks([]); ax_k.set_yticks([])
            for sp in ax_k.spines.values():
                sp.set_edgecolor("#d1d5db")
            ax_k.text(0.5, 0.68, lbl, ha="center", va="center", fontsize=8, color="#4b5563")
            color = "#b45309" if "Attributed" in lbl else ("#047857" if "Causal" in lbl else "#111827")
            ax_k.text(0.5, 0.28, val, ha="center", va="center", fontsize=14, fontweight="bold", color=color)

        summary_text = (
            "Key Finding 1 — Sales' 3.11x ROAS overstates Boost's causal return by 3.17×.\n"
            f"Using Callaway–Sant'Anna staggered Difference-in-Differences (411 treated vs. 669 never-treated restaurants,\n"
            f"28,080 restaurant-weeks), Boost generated +{m3['att_orders_per_rest_week']:.2f} incremental orders/restaurant-week and\n"
            f"+₹{m3['att_gmv_per_rest_week']:,.0f}/restaurant-week in delivered GMV (95% CI: [₹{m3['att_gmv_ci_low']:,.0f}, ₹{m3['att_gmv_ci_high']:,.0f}], p < 1e-11).\n"
            f"Across {m3['treated_post_unit_weeks']:,} post-adoption restaurant-weeks, total incremental GMV = ₹{m3['incremental_gmv']/1e6:.2f}M\n"
            f"and total incremental orders = {m3['incremental_orders']:,.0f}, yielding a causal iROAS of {m3['incremental_roas']:.2f}x\n"
            f"(95% CI: [{m3['incremental_roas_ci_low']:.2f}x, {m3['incremental_roas_ci_high']:.2f}x] restaurant-clustered; [{m3['incremental_roas_ci_low_city']:.2f}x, {m3['incremental_roas_ci_high_city']:.2f}x] city-clustered).\n\n"
            "Diagnostics Supporting Credibility:\n"
            f"• Joint pre-trends Wald test (e = −8 … −2): GMV p = {m3['pretrend_gmv_p_value']:.3f}, Orders p = {m3['pretrend_orders_p_value']:.3f} (no pre-trend violation).\n"
            f"• Placebo test (−6w shifted cohorts, pre-actual weeks): ATT = ₹{m3['placebo_gmv_att']:,.0f}/wk, p = {m3['placebo_gmv_p_rest']:.3f} (not significant).\n"
            "• Mechanism check: AOV effect = ₹0.48 (p = 0.914) — Boost lifts order volume, not basket size.\n"
            "• Robustness: Not-yet-treated (₹1,483/wk), same-city (₹1,521/wk), active-only (₹1,673/wk)."
        )
        fig1.text(0.06, 0.775, summary_text, fontsize=8.8, va="top", linespacing=1.42, color="#1f2937")

        # Embed Event Study + ROAS comparison charts
        if M3_ES_IMG.exists():
            ax_es = fig1.add_axes([0.06, 0.255, 0.88, 0.28])
            ax_es.imshow(plt.imread(M3_ES_IMG))
            ax_es.axis("off")
        if M3_ROAS_IMG.exists():
            ax_r = fig1.add_axes([0.20, 0.045, 0.60, 0.20])
            ax_r.imshow(plt.imread(M3_ROAS_IMG))
            ax_r.axis("off")

        pdf.savefig(fig1)
        plt.close(fig1)

        # ---- PAGE 2: Week-21 Root Cause, Recommendations & Limitations ----
        fig2 = plt.figure(figsize=(8.27, 11.69))
        fig2.text(0.06, 0.94, "Week-21 Root Cause, Recommendations & Limitations", fontsize=18, fontweight="bold", color="#111827")
        fig2.text(0.06, 0.914, "Page 2 of 2  |  Kolkata Anomaly Audit, AI Analyst Readiness & Action Plan", fontsize=8.5, color="#6b7280")

        m4_text = (
            "Key Finding 2 — Kolkata's −₹391,147 (−20.74%) Week-21 dip was an Android 7.4.0 UPI bug.\n"
            f"All-India GMV actually rose +₹100,744 (+0.59%) in Week 21, masking Kolkata's steep fall\n"
            f"(₹{m4['week_20_gmv']:,.0f} → ₹{m4['week_21_gmv']:,.0f}). Exact LMDI decomposition shows delivery success rate\n"
            f"(delivered / attempts) drove {m4['lmdi_factors']['delivery_rate']['share_of_drop_pct']:.1f}% (−₹{abs(m4['lmdi_factors']['delivery_rate']['gmv_contribution_inr']):,.0f}) of the drop;\n"
            "sessions (−1.4%), attempt rate (+0.4%), and AOV (−2.0%) contributed minimally.\n"
            f"• Isolated segment: Android v7.4.0 (Kolkata only) × UPI failed {m4['android_740_upi_failures']}/{m4['android_740_upi_attempts']} attempts ({m4['android_740_upi_fail_rate_pct']:.2f}%)\n"
            f"  vs. {m4['baseline_w20_upi_fail_rate_pct']:.2f}% Week-20 baseline → {m4['excess_failures_android_740_upi']:.1f} excess failures (~₹{m4['estimated_lost_gmv_android_740_upi_inr']:,.0f} lost GMV).\n"
            "• Rainfall ruled out as primary driver: failures collapsed from 25.47% (29 Aug) to 1.54% (30 Aug) on v7.4.1\n"
            "  rollout while rain stayed 29.1 mm; iOS, web, COD, card, and wallet remained at baseline."
        )
        fig2.text(0.06, 0.88, m4_text, fontsize=8.8, va="top", linespacing=1.42, color="#1f2937")

        if M4_LMDI_IMG.exists():
            ax_l = fig2.add_axes([0.10, 0.48, 0.80, 0.26])
            ax_l.imshow(plt.imread(M4_LMDI_IMG))
            ax_l.axis("off")

        recs_text = (
            "Recommendations (Tied to Evidence & Uncertainty)\n"
            "1. Stop selling Boost on 3.1x attributed ROAS; report causal iROAS (~0.98x, CI [0.70x–1.26x]) alongside\n"
            "   attributed ROAS (3.11x) in sales decks and restaurant dashboards to preserve advertiser trust.\n"
            "2. Re-price or target Boost by cuisine/cohort: Group 2 cohorts (₹1,815/wk ATT) and high-converting cuisines\n"
            "   (Pizza: 5.96% conv.) show stronger lift than early Group 1 cohorts (₹1,267/wk ATT). Test CPC caps.\n"
            "3. Run a randomized geo/restaurant holdout test before scaling Boost spend further, to close the\n"
            "   self-selection gap that observational DiD cannot fully eliminate.\n"
            "4. Add automated payment-failure canary alerts by city × platform × app_version × payment_method\n"
            "   (a 5% UPI failure alert would have caught Android 7.4.0 on 24 Aug and prevented ~₹349k loss).\n\n"
            "Methodological Limitations & Governance\n"
            "• Only 9 cities (UQ-02): city-clustered and wild-cluster bootstrap SEs reported alongside restaurant-clustered SEs.\n"
            "• Self-selection within cities: unobserved time-varying shocks coinciding with adoption cannot be ruled out.\n"
            "• Pre-launch clicks (36 clicks, ₹337.97) and 397 post-dedup NULL customer_id orders transparently preserved.\n"
            "• Attribution policy: 24h last-click (D-012/D-016). AI Analyst: read-only DuckDB + SQL allowlist (20/20 core & 30/30 expanded eval pass)."
        )
        fig2.text(0.06, 0.44, recs_text, fontsize=8.8, va="top", linespacing=1.42, color="#1f2937")

        fig2.text(0.06, 0.04, "Reproducible artifacts: models/marts/*.sql  •  analysis/02–05/*  •  semantic/metrics.yml  •  app/api/main.py", fontsize=7.5, color="#6b7280")
        pdf.savefig(fig2)
        plt.close(fig2)

    print(f"Wrote 2-page executive PDF to {OUT_PDF}")


if __name__ == "__main__":
    main()
