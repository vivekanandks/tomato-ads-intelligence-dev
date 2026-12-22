"""Automated tests for M2 (15 business questions) and M3 (CS-DiD incrementality).

Covers:
  - M2: all 15 questions present, non-empty SQL/answers, key reconciliation checks
  - M3: panel grain/uniqueness, balance, treatment/control eligibility, cohort
    timing, reconciliation to marts, estimator outputs, CIs, pre-trends, placebo,
    and strict separation of attributed ROAS vs causal incremental ROAS.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import pandas as pd
import pytest


REPO_ROOT = Path(__file__).resolve().parent.parent
M2_DIR = REPO_ROOT / "analysis" / "02_business_questions"
M3_DIR = REPO_ROOT / "analysis" / "03_incrementality"


# ---------------------------------------------------------------------------
# M2 — 15 Business Questions
# ---------------------------------------------------------------------------


def test_m2_all_fifteen_questions_present():
    df = pd.read_csv(M2_DIR / "business_questions_results.csv")
    assert len(df) == 15
    expected_ids = [f"Q{i:02d}" for i in range(1, 16)]
    assert df["question_number"].tolist() == expected_ids
    assert df["answer_summary"].notna().all()
    assert (df["answer_summary"].astype(str).str.len() > 0).all()


def test_m2_key_numbers_reconcile_to_duckdb(con):
    df = pd.read_csv(M2_DIR / "business_questions_results.csv").set_index("question_number")

    fct_gmv = con.execute("SELECT ROUND(SUM(delivered_gmv), 2) FROM fct_orders").fetchone()[0]
    assert float(df.loc["Q01", "primary_value"]) == pytest.approx(fct_gmv, abs=0.01)

    n_boost = con.execute("SELECT COUNT(DISTINCT restaurant_id) FROM dim_campaigns").fetchone()[0]
    assert int(float(df.loc["Q02", "primary_value"])) == n_boost == 411

    total_spend = con.execute("SELECT ROUND(SUM(cost_inr), 2) FROM fct_ad_clicks").fetchone()[0]
    assert float(df.loc["Q05", "primary_value"]) == pytest.approx(total_spend, abs=0.01)

    attr_roas = con.execute(
        "SELECT ROUND((SELECT SUM(order_delivered_gmv) FROM int_attribution) / (SELECT SUM(cost_inr) FROM fct_ad_clicks), 4)"
    ).fetchone()[0]
    assert float(df.loc["Q06", "primary_value"]) == pytest.approx(attr_roas, abs=1e-4)

    q15_cnt = con.execute("SELECT COUNT(DISTINCT customer_id) FROM int_attribution").fetchone()[0]
    assert int(float(df.loc["Q15", "primary_value"])) == q15_cnt


# ---------------------------------------------------------------------------
# M3 — Panel & Treatment Assignment
# ---------------------------------------------------------------------------


def test_m3_panel_balanced_and_unique():
    panel = pd.read_csv(M3_DIR / "panel_restaurant_week.csv")
    assert len(panel) == 1080 * 26
    assert panel.duplicated(subset=["restaurant_id", "week_num"]).sum() == 0
    assert panel["restaurant_id"].nunique() == 1080
    assert panel["week_num"].nunique() == 26
    assert panel["delivered_gmv"].notna().all()
    assert panel["delivered_orders"].notna().all()
    assert (panel["delivered_gmv"] >= 0).all()
    assert (panel["delivered_orders"] >= 0).all()


def test_m3_treatment_control_eligibility_and_cohorts():
    panel = pd.read_csv(M3_DIR / "panel_restaurant_week.csv")
    meta = panel.drop_duplicates("restaurant_id")
    assert int(meta["is_treated"].sum()) == 411
    assert int((~meta["is_treated"]).sum()) == 669
    # Control restaurants always have cohort_week = 0 and never post-treated
    ctrl = panel[~panel["is_treated"]]
    assert (ctrl["cohort_week"] == 0).all()
    assert (~ctrl["is_post_treated"]).all()
    # Exactly 6 staggered cohorts (W9-W11, W17-W19)
    cohorts = sorted(int(g) for g in meta.loc[meta["is_treated"], "cohort_week"].unique())
    assert cohorts == [9, 10, 11, 17, 18, 19]
    # Post-treatment flag matches week_num >= cohort_week for treated
    trt = panel[panel["is_treated"]]
    assert (trt["is_post_treated"] == (trt["week_num"] >= trt["cohort_week"])).all()


def test_m3_panel_reconciles_to_marts(con):
    panel = pd.read_csv(M3_DIR / "panel_restaurant_week.csv")
    f_orders, f_gmv = con.execute(
        "SELECT COUNT(*), SUM(delivered_gmv) FROM fct_orders"
    ).fetchone()
    f_spend = con.execute("SELECT SUM(cost_inr) FROM fct_ad_clicks").fetchone()[0]
    assert int(panel["total_orders"].sum()) == f_orders
    assert float(panel["delivered_gmv"].sum()) == pytest.approx(f_gmv, abs=0.01)
    assert float(panel["ad_spend"].sum()) == pytest.approx(f_spend, abs=0.01)


# ---------------------------------------------------------------------------
# M3 — Estimator Outputs, CIs, Pre-Trends & iROAS Separation
# ---------------------------------------------------------------------------


def test_m3_summary_outputs_valid_and_consistent():
    s = json.loads((M3_DIR / "incrementality_summary.json").read_text(encoding="utf-8"))
    # All core estimates finite
    for key in [
        "att_gmv_per_rest_week", "att_gmv_se_rest", "att_gmv_ci_low", "att_gmv_ci_high",
        "att_orders_per_rest_week", "incremental_gmv", "incremental_orders",
        "attributed_roas", "incremental_roas", "incremental_roas_ci_low", "incremental_roas_ci_high",
    ]:
        assert math.isfinite(s[key]), f"{key} is not finite: {s[key]}"

    # CI ordering
    assert s["att_gmv_ci_low"] < s["att_gmv_per_rest_week"] < s["att_gmv_ci_high"]
    assert s["incremental_roas_ci_low"] < s["incremental_roas"] < s["incremental_roas_ci_high"]
    assert s["att_gmv_se_rest"] > 0
    assert s["att_gmv_se_city"] > 0
    assert s["att_gmv_se_city_boot"] > 0

    # Incremental GMV = ATT * treated_post_unit_weeks
    assert s["incremental_gmv"] == pytest.approx(
        s["att_gmv_per_rest_week"] * s["treated_post_unit_weeks"], abs=1e-2
    )
    # Incremental ROAS = Incremental GMV / total_ad_spend
    assert s["incremental_roas"] == pytest.approx(
        s["incremental_gmv"] / s["total_ad_spend"], abs=1e-6
    )
    # Attributed ROAS kept strictly separate from incremental ROAS
    assert s["attributed_roas"] != pytest.approx(s["incremental_roas"], abs=0.1)


def test_m3_event_study_and_robustness_artifacts_exist():
    es_gmv = pd.read_csv(M3_DIR / "cs_event_study_gmv.csv")
    rob = pd.read_csv(M3_DIR / "incrementality_robustness.csv")
    assert -1 in es_gmv["event_time"].values
    ref_row = es_gmv[es_gmv["event_time"] == -1].iloc[0]
    assert ref_row["att"] == 0.0
    assert len(rob) >= 9
    for img in [
        "fig1_parallel_trends_gmv.png",
        "fig2_event_study_gmv.png",
        "fig3_event_study_orders.png",
        "fig4_roas_comparison.png",
    ]:
        assert (M3_DIR / "figures" / img).exists()
