"""M3 — Causal Incrementality Analysis (Callaway–Sant'Anna Staggered DiD).

Reads exclusively from tomato_ads.duckdb (read-only) using validated M1.3
marts. Builds a balanced restaurant × project_week panel (1,080 × 26 = 28,080
rows), estimates Callaway–Sant'Anna (2021) group-time ATT(g, t) with
never-treated controls (primary) plus robustness checks, runs pre-trends,
placebo, and small-cluster inference checks, computes incremental GMV/orders/
iROAS vs attributed ROAS, and writes CSVs, figures, and M3 report.

Zero external stats packages required beyond numpy/pandas/duckdb/matplotlib.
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

RNG_SEED = 20261222
N_BOOT = 999


def norm_cdf(z: float) -> float:
    return 0.5 * math.erfc(-z / math.sqrt(2.0))


def two_sided_pval(z: float) -> float:
    if not np.isfinite(z):
        return float("nan")
    return math.erfc(abs(z) / math.sqrt(2.0))


def chi2_survival(x: float, df: int) -> float:
    """Survival function P(Chi2_df >= x) via incomplete gamma series/CF."""
    if df <= 0 or not np.isfinite(x) or x <= 0:
        return 1.0 if x <= 0 else float("nan")
    a = 0.5 * df
    z = 0.5 * x
    # Regularized lower incomplete gamma P(a, z)
    if z < a + 1.0:
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(500):
            ap += 1.0
            delta *= z / ap
            total += delta
            if abs(delta) < abs(total) * 1e-12:
                break
        p = total * math.exp(-z + a * math.log(z) - math.lgamma(a))
        return max(0.0, min(1.0, 1.0 - p))
    else:
        # Lentz continued fraction for upper Q(a, z)
        fpmin = 1e-300
        b = z + 1.0 - a
        c = 1.0 / fpmin
        d = 1.0 / b if abs(b) > fpmin else 1.0 / fpmin
        h = d
        for i in range(1, 500):
            an = -i * (i - a)
            b += 2.0
            d = an * d + b
            if abs(d) < fpmin:
                d = fpmin
            c = b + an / c
            if abs(c) < fpmin:
                c = fpmin
            d = 1.0 / d
            del_h = d * c
            h *= del_h
            if abs(del_h - 1.0) < 1e-12:
                break
        q = math.exp(-z + a * math.log(z) - math.lgamma(a)) * h
        return max(0.0, min(1.0, q))


def build_panel(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Build balanced restaurant × project_week panel (1,080 × 26 = 28,080)."""
    sql = """
    WITH spine AS (
        SELECT
            r.restaurant_id,
            r.city,
            cl.city_group,
            cl.boost_launch_date,
            r.cuisine,
            r.rating,
            cp.campaign_id,
            cp.campaign_start_date,
            cp.campaign_end_date,
            cp.objective AS campaign_objective,
            (cp.campaign_id IS NOT NULL) AS is_treated,
            CASE WHEN cp.campaign_id IS NOT NULL
                 THEN CAST(FLOOR((cp.campaign_start_date - DATE '2026-04-06') / 7) AS INTEGER) + 1
                 ELSE 0 END AS cohort_week,
            CASE WHEN cp.campaign_id IS NOT NULL
                 THEN CAST(FLOOR((cp.campaign_end_date - DATE '2026-04-06') / 7) AS INTEGER) + 1
                 ELSE 0 END AS campaign_end_week,
            w.week_num,
            w.week_start,
            w.week_end
        FROM dim_restaurants r
        LEFT JOIN dim_campaigns cp ON r.restaurant_id = cp.restaurant_id
        LEFT JOIN dim_cities cl ON r.city = cl.city
        CROSS JOIN (
            SELECT
                project_week_number AS week_num,
                MIN(date) AS week_start,
                MAX(date) AS week_end
            FROM int_dates
            GROUP BY project_week_number
        ) w
    ),
    orders_wk AS (
        SELECT
            restaurant_id,
            project_week_number AS week_num,
            COUNT(*) AS total_orders,
            COUNT(*) FILTER (WHERE status = 'delivered') AS delivered_orders,
            COALESCE(SUM(delivered_gmv), 0.0) AS delivered_gmv
        FROM fct_orders
        GROUP BY restaurant_id, project_week_number
    ),
    clicks_wk AS (
        SELECT
            c.restaurant_id,
            d.project_week_number AS week_num,
            COUNT(*) AS clicks,
            SUM(c.cost_inr) AS ad_spend,
            SUM(CASE WHEN c.is_campaign_attributable THEN c.cost_inr ELSE 0.0 END) AS attributable_spend
        FROM fct_ad_clicks c
        INNER JOIN int_dates d ON c.click_date = d.date
        GROUP BY c.restaurant_id, d.project_week_number
    ),
    fest_wk AS (
        SELECT
            cal.city,
            d.project_week_number AS week_num,
            MAX(CASE WHEN cal.is_festival THEN 1 ELSE 0 END) AS has_festival,
            AVG(cal.rain_mm) AS avg_rain_mm
        FROM dim_calendar cal
        INNER JOIN int_dates d ON cal.date = d.date
        GROUP BY cal.city, d.project_week_number
    )
    SELECT
        s.restaurant_id,
        s.city,
        s.city_group,
        s.cuisine,
        s.rating,
        s.is_treated,
        s.cohort_week,
        s.campaign_start_date,
        s.campaign_end_date,
        s.campaign_end_week,
        s.campaign_objective,
        s.week_num,
        s.week_start,
        s.week_end,
        (s.is_treated AND s.week_num >= s.cohort_week) AS is_post_treated,
        (s.is_treated AND s.week_num >= s.cohort_week AND s.week_num <= s.campaign_end_week) AS is_campaign_active_week,
        COALESCE(o.total_orders, 0) AS total_orders,
        COALESCE(o.delivered_orders, 0) AS delivered_orders,
        COALESCE(o.delivered_gmv, 0.0) AS delivered_gmv,
        CASE WHEN COALESCE(o.delivered_orders, 0) > 0
             THEN COALESCE(o.delivered_gmv, 0.0) / o.delivered_orders
             ELSE NULL END AS aov,
        COALESCE(ck.clicks, 0) AS clicks,
        COALESCE(ck.ad_spend, 0.0) AS ad_spend,
        COALESCE(ck.attributable_spend, 0.0) AS attributable_spend,
        COALESCE(fw.has_festival, 0) AS has_festival,
        COALESCE(fw.avg_rain_mm, 0.0) AS avg_rain_mm
    FROM spine s
    LEFT JOIN orders_wk o
        ON s.restaurant_id = o.restaurant_id AND s.week_num = o.week_num
    LEFT JOIN clicks_wk ck
        ON s.restaurant_id = ck.restaurant_id AND s.week_num = ck.week_num
    LEFT JOIN fest_wk fw
        ON s.city = fw.city AND s.week_num = fw.week_num
    ORDER BY s.restaurant_id, s.week_num;
    """
    return con.execute(sql).fetchdf()


def cs_did_estimate(
    panel: pd.DataFrame,
    outcome: str,
    control_type: str = "never_treated",
    active_only: bool = False,
    same_city_only: bool = False,
    cohort_col: str = "cohort_week",
    cohort_filter: list[int] | None = None,
    min_e: int | None = None,
    max_e: int | None = None,
    seed: int = RNG_SEED,
    n_boot: int = N_BOOT,
) -> dict:
    """Exact unconditional Callaway–Sant'Anna (2021) ATT(g, t) estimator.

    Uses universal base period g - 1 for every (g, t), exact unit-level
    influence functions for analytical restaurant-clustered SEs, and a
    Rademacher wild cluster bootstrap at city level (9 clusters) to report
    small-cluster-aware SEs.
    """
    # Pivot outcome to restaurant × week matrix
    wide = panel.pivot(index="restaurant_id", columns="week_num", values=outcome)
    meta = (
        panel[["restaurant_id", "city", "city_group", cohort_col, "campaign_end_week"]]
        .drop_duplicates("restaurant_id")
        .set_index("restaurant_id")
        .loc[wide.index]
    )

    cohorts = sorted(int(g) for g in meta[cohort_col].unique() if g > 0)
    if cohort_filter is not None:
        cohorts = [g for g in cohorts if g in cohort_filter]
    weeks = sorted(int(w) for w in wide.columns)
    n_units = len(wide)
    unit_ids = wide.index.to_numpy()
    cities = meta["city"].to_numpy()
    unique_cities = np.unique(cities)
    city_idx_map = {c: i for i, c in enumerate(unique_cities)}
    city_codes = np.array([city_idx_map[c] for c in cities])

    gt_rows = []
    # Store influence function vector (length n_units) for each (g, t)
    if_dict: dict[tuple[int, int], np.ndarray] = {}

    for g in cohorts:
        base_t = g - 1
        if base_t not in wide.columns:
            continue
        for t in weeks:
            if t == base_t:
                continue
            e = t - g
            if min_e is not None and e < min_e:
                continue
            if max_e is not None and e > max_e:
                continue

            dy = (wide[t] - wide[base_t]).to_numpy(dtype=float)

            # Treated mask
            t_mask = (meta[cohort_col].to_numpy() == g)
            if active_only and t >= g:
                t_mask = t_mask & (meta["campaign_end_week"].to_numpy() >= t)

            # Control mask
            if control_type == "never_treated":
                c_mask = meta[cohort_col].to_numpy() == 0
            elif control_type == "not_yet_treated":
                c_mask = (meta[cohort_col].to_numpy() == 0) | (
                    meta[cohort_col].to_numpy() > max(g, t)
                )
            else:
                raise ValueError(f"Unknown control_type: {control_type}")

            # Handle missing values (e.g., AOV when 0 orders)
            valid = np.isfinite(dy)
            t_mask = t_mask & valid
            c_mask = c_mask & valid

            if same_city_only:
                # Re-weight controls within each city containing cohort g
                treated_cities = np.unique(cities[t_mask])
                psi = np.zeros(n_units, dtype=float)
                att_num = 0.0
                n_t_total = int(t_mask.sum())
                n_c_total = 0
                if n_t_total == 0:
                    continue
                for cty in treated_cities:
                    tm_c = t_mask & (cities == cty)
                    cm_c = c_mask & (cities == cty)
                    nt = int(tm_c.sum())
                    nc = int(cm_c.sum())
                    if nt == 0 or nc == 0:
                        continue
                    n_c_total += nc
                    mt = dy[tm_c].mean()
                    mc = dy[cm_c].mean()
                    att_c = mt - mc
                    w_c = nt / n_t_total
                    att_num += w_c * att_c
                    psi[tm_c] = (n_units / n_t_total) * (dy[tm_c] - mt)
                    psi[cm_c] = -(n_units / n_t_total) * (nt / nc) * (dy[cm_c] - mc)
                if n_c_total == 0:
                    continue
                att = att_num
                n_t, n_c = n_t_total, n_c_total
            else:
                n_t = int(t_mask.sum())
                n_c = int(c_mask.sum())
                if n_t == 0 or n_c == 0:
                    continue
                mt = dy[t_mask].mean()
                mc = dy[c_mask].mean()
                att = float(mt - mc)
                psi = np.zeros(n_units, dtype=float)
                psi[t_mask] = (n_units / n_t) * (dy[t_mask] - mt)
                psi[c_mask] = -(n_units / n_c) * (dy[c_mask] - mc)

            se_rest = float(np.sqrt(np.mean(psi ** 2) / n_units))
            z = att / se_rest if se_rest > 0 else float("nan")
            gt_rows.append(
                {
                    "cohort_week": g,
                    "week_num": t,
                    "event_time": e,
                    "n_treated": n_t,
                    "n_control": n_c,
                    "att": att,
                    "se_restaurant": se_rest,
                    "ci_low": att - 1.96 * se_rest,
                    "ci_high": att + 1.96 * se_rest,
                    "p_value": two_sided_pval(z),
                }
            )
            if_dict[(g, t)] = psi

    gt_df = pd.DataFrame(gt_rows)
    if gt_df.empty:
        return {"gt": gt_df, "overall": {}, "event_study": pd.DataFrame(), "cohort": pd.DataFrame()}

    # Helper: aggregate subset of (g, t) with weights proportional to n_treated
    def aggregate(sub: pd.DataFrame) -> dict:
        w = sub["n_treated"].to_numpy(dtype=float)
        w = w / w.sum()
        est = float(np.sum(w * sub["att"].to_numpy(dtype=float)))
        psi_agg = np.zeros(n_units, dtype=float)
        for wi, (_, row) in zip(w, sub.iterrows()):
            psi_agg += wi * if_dict[(int(row["cohort_week"]), int(row["week_num"]))]
        se_rest = float(np.sqrt(np.mean(psi_agg ** 2) / n_units))
        # City-clustered SE (9 clusters) via summed influence function per city
        city_scores = np.bincount(city_codes, weights=psi_agg / n_units, minlength=len(unique_cities))
        se_city = float(np.sqrt(np.sum(city_scores ** 2)))
        # Rademacher wild cluster bootstrap SE (9 clusters)
        rng = np.random.default_rng(seed)
        rademacher = rng.choice([-1.0, 1.0], size=(n_boot, len(unique_cities)))
        boot_vals = rademacher @ city_scores
        se_city_boot = float(np.std(boot_vals, ddof=1))
        z_rest = est / se_rest if se_rest > 0 else float("nan")
        z_city = est / se_city if se_city > 0 else float("nan")
        return {
            "att": est,
            "se_restaurant": se_rest,
            "ci_low": est - 1.96 * se_rest,
            "ci_high": est + 1.96 * se_rest,
            "z_restaurant": z_rest,
            "p_restaurant": two_sided_pval(z_rest),
            "se_city": se_city,
            "ci_low_city": est - 1.96 * se_city,
            "ci_high_city": est + 1.96 * se_city,
            "p_city": two_sided_pval(z_city),
            "se_city_boot": se_city_boot,
            "n_gt_cells": len(sub),
            "treated_unit_weeks": int(sub["n_treated"].sum()),
        }

    # Overall post-treatment ATT (e >= 0)
    post = gt_df[gt_df["event_time"] >= 0]
    overall = aggregate(post) if not post.empty else {}

    # Cohort-level post-treatment ATT(g)
    cohort_rows = []
    for g, sub in post.groupby("cohort_week"):
        agg = aggregate(sub)
        agg["cohort_week"] = int(g)
        cohort_rows.append(agg)
    cohort_df = pd.DataFrame(cohort_rows).sort_values("cohort_week") if cohort_rows else pd.DataFrame()

    # Event-study ATT(e)
    es_rows = []
    for e, sub in gt_df.groupby("event_time"):
        agg = aggregate(sub)
        agg["event_time"] = int(e)
        es_rows.append(agg)
    # Add reference period e = -1 with ATT = 0
    es_rows.append(
        {
            "event_time": -1,
            "att": 0.0,
            "se_restaurant": 0.0,
            "ci_low": 0.0,
            "ci_high": 0.0,
            "z_restaurant": 0.0,
            "p_restaurant": 1.0,
            "se_city": 0.0,
            "ci_low_city": 0.0,
            "ci_high_city": 0.0,
            "p_city": 1.0,
            "se_city_boot": 0.0,
            "n_gt_cells": 0,
            "treated_unit_weeks": 0,
        }
    )
    es_df = pd.DataFrame(es_rows).sort_values("event_time").reset_index(drop=True)

    # Joint Wald pre-trends test on e <= -2 (for window -8..-2)
    pre_sub = gt_df[(gt_df["event_time"] <= -2) & (gt_df["event_time"] >= -8)]
    if not pre_sub.empty:
        pre_es_vals = []
        pre_es_psi = []
        for e, sub in pre_sub.groupby("event_time"):
            w = sub["n_treated"].to_numpy(dtype=float)
            w = w / w.sum()
            pre_es_vals.append(float(np.sum(w * sub["att"].to_numpy(dtype=float))))
            p_vec = np.zeros(n_units, dtype=float)
            for wi, (_, row) in zip(w, sub.iterrows()):
                p_vec += wi * if_dict[(int(row["cohort_week"]), int(row["week_num"]))]
            pre_es_psi.append(p_vec)
        theta_pre = np.array(pre_es_vals)
        P = np.vstack(pre_es_psi)  # (k, n_units)
        cov_pre = (P @ P.T) / (n_units ** 2)
        try:
            wald = float(theta_pre @ np.linalg.pinv(cov_pre) @ theta_pre)
            pval_pre = chi2_survival(wald, len(theta_pre))
        except Exception:
            wald, pval_pre = float("nan"), float("nan")
        overall["pretrend_wald_stat"] = wald
        overall["pretrend_df"] = len(theta_pre)
        overall["pretrend_p_value"] = pval_pre

    return {
        "gt": gt_df,
        "overall": overall,
        "cohort": cohort_df,
        "event_study": es_df,
    }


def twfe_diagnostic(panel: pd.DataFrame, outcome: str) -> dict:
    """Conventional TWFE DiD diagnostic (within-demeaned OLS, restaurant-clustered SE)."""
    df = panel[["restaurant_id", "city", "week_num", "is_post_treated", outcome]].dropna().copy()
    df["d"] = df["is_post_treated"].astype(float)
    df["y"] = df[outcome].astype(float)
    # Double demeaning (exact for balanced panel; iterative for safety)
    y = df["y"].to_numpy()
    d = df["d"].to_numpy()
    for _ in range(10):
        df["_y"] = y
        df["_d"] = d
        y = y - df.groupby("restaurant_id")["_y"].transform("mean").to_numpy()
        d = d - df.groupby("restaurant_id")["_d"].transform("mean").to_numpy()
        df["_y"] = y
        df["_d"] = d
        y = y - df.groupby("week_num")["_y"].transform("mean").to_numpy()
        d = d - df.groupby("week_num")["_d"].transform("mean").to_numpy()
    denom = float(np.sum(d * d))
    beta = float(np.sum(d * y) / denom)
    resid = y - beta * d
    df["_score"] = d * resid
    rest_scores = df.groupby("restaurant_id")["_score"].sum().to_numpy()
    n_g = len(rest_scores)
    se_rest = float(np.sqrt((n_g / (n_g - 1)) * np.sum(rest_scores ** 2) / (denom ** 2)))
    return {
        "estimator": "TWFE (diagnostic only)",
        "att": beta,
        "se_restaurant": se_rest,
        "ci_low": beta - 1.96 * se_rest,
        "ci_high": beta + 1.96 * se_rest,
        "p_value": two_sided_pval(beta / se_rest),
    }


def plot_figures(panel: pd.DataFrame, es_gmv: pd.DataFrame, es_ord: pd.DataFrame, roas_summary: dict) -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Parallel trends — weekly mean delivered GMV by rollout group
    p = panel.copy()
    p["group_label"] = np.where(
        ~p["is_treated"],
        "Never-treated control (n=669)",
        np.where(p["city_group"] == 1, "Group 1 treated (n=173, launch W9)", "Group 2 treated (n=238, launch W17)"),
    )
    wk_means = p.groupby(["week_num", "group_label"])["delivered_gmv"].mean().reset_index()
    fig, ax = plt.subplots(figsize=(10, 5))
    colors = {
        "Never-treated control (n=669)": "#4c78a8",
        "Group 1 treated (n=173, launch W9)": "#e45756",
        "Group 2 treated (n=238, launch W17)": "#f58518",
    }
    for lbl, sub in wk_means.groupby("group_label"):
        ax.plot(sub["week_num"], sub["delivered_gmv"], marker="o", markersize=3.5, linewidth=1.8, label=lbl, color=colors[lbl])
    ax.axvline(9, color="#e45756", linestyle="--", alpha=0.6, label="Group 1 launch (W9)")
    ax.axvline(17, color="#f58518", linestyle="--", alpha=0.6, label="Group 2 launch (W17)")
    ax.set_title("Weekly Mean Delivered GMV per Restaurant by Rollout Group")
    ax.set_xlabel("Project Week Number (Week 1 = 2026-04-06)")
    ax.set_ylabel("Mean Weekly Delivered GMV (INR)")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig1_parallel_trends_gmv.png", dpi=140)
    plt.close(fig)

    # 2 & 3. Event study plots
    for es, fname, title, ylabel in [
        (es_gmv, "fig2_event_study_gmv.png", "Callaway–Sant'Anna Event Study: Delivered GMV per Restaurant-Week", "ATT (INR / restaurant-week)"),
        (es_ord, "fig3_event_study_orders.png", "Callaway–Sant'Anna Event Study: Delivered Orders per Restaurant-Week", "ATT (orders / restaurant-week)"),
    ]:
        sub = es[(es["event_time"] >= -8) & (es["event_time"] <= 8)].copy()
        fig, ax = plt.subplots(figsize=(9.5, 4.8))
        ax.axhline(0, color="black", linewidth=0.9)
        ax.axvline(-0.5, color="#666666", linestyle="--", linewidth=1.0)
        pre = sub[sub["event_time"] < 0]
        post = sub[sub["event_time"] >= 0]
        ax.errorbar(pre["event_time"], pre["att"], yerr=1.96 * pre["se_restaurant"], fmt="o", color="#4c78a8", capsize=3, label="Pre-treatment leads (95% CI)")
        ax.errorbar(post["event_time"], post["att"], yerr=1.96 * post["se_restaurant"], fmt="o", color="#e45756", capsize=3, label="Post-treatment effects (95% CI)")
        ax.set_title(title)
        ax.set_xlabel("Weeks Relative to Campaign Start (e = 0 is launch week; e = -1 reference)")
        ax.set_ylabel(ylabel)
        ax.set_xticks(range(-8, 9))
        ax.legend(fontsize=8.5)
        ax.grid(alpha=0.25)
        fig.tight_layout()
        fig.savefig(FIG_DIR / fname, dpi=140)
        plt.close(fig)

    # 4. Attributed ROAS vs Causal Incremental ROAS
    fig, ax = plt.subplots(figsize=(7.5, 4.5))
    labels = ["Attributed ROAS\n(Sales / 24h last-click)", "Incremental ROAS\n(CS-DiD, never-treated)"]
    vals = [roas_summary["attributed_roas"], roas_summary["incremental_roas"]]
    errs_low = [0.0, roas_summary["incremental_roas"] - roas_summary["incremental_roas_ci_low"]]
    errs_high = [0.0, roas_summary["incremental_roas_ci_high"] - roas_summary["incremental_roas"]]
    bars = ax.bar(labels, vals, color=["#f58518", "#54a24b"], width=0.55)
    ax.errorbar([1], [vals[1]], yerr=[[errs_low[1]], [errs_high[1]]], fmt="none", ecolor="black", capsize=6, linewidth=1.4)
    ax.axhline(1.0, color="#333333", linestyle=":", linewidth=1.0, label="Break-even (1.0x)")
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.08, f"{v:.2f}x", ha="center", va="bottom", fontweight="bold")
    ax.set_ylabel("ROAS (INR GMV per INR Ad Spend)")
    ax.set_title("Attributed ROAS vs. Causal Incremental ROAS (95% CI)")
    ax.legend(fontsize=8.5)
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig4_roas_comparison.png", dpi=140)
    plt.close(fig)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    FIG_DIR.mkdir(parents=True, exist_ok=True)

    con = duckdb.connect(str(DB_PATH), read_only=True)
    panel = build_panel(con)

    # Reconcile panel with underlying marts
    fct_orders_cnt = con.execute("SELECT COUNT(*) FROM fct_orders").fetchone()[0]
    fct_gmv_sum = con.execute("SELECT SUM(delivered_gmv) FROM fct_orders").fetchone()[0]
    fct_spend_sum = con.execute("SELECT SUM(cost_inr) FROM fct_ad_clicks").fetchone()[0]
    attr_gmv_sum = con.execute("SELECT SUM(order_delivered_gmv) FROM int_attribution").fetchone()[0]
    attr_spend_inflight = con.execute(
        "SELECT SUM(cost_inr) FROM fct_ad_clicks WHERE is_campaign_attributable"
    ).fetchone()[0]
    con.close()

    assert len(panel) == 1080 * 26, f"Expected 28,080 rows, got {len(panel)}"
    assert int(panel["total_orders"].sum()) == fct_orders_cnt
    assert abs(float(panel["delivered_gmv"].sum()) - fct_gmv_sum) < 0.01
    assert abs(float(panel["ad_spend"].sum()) - fct_spend_sum) < 0.01

    panel.to_csv(OUT_DIR / "panel_restaurant_week.csv", index=False)

    # Primary CS-DiD estimates (never-treated controls)
    cs_gmv = cs_did_estimate(panel, "delivered_gmv", control_type="never_treated")
    cs_ord = cs_did_estimate(panel, "delivered_orders", control_type="never_treated")
    cs_aov = cs_did_estimate(panel, "aov", control_type="never_treated")

    # Robustness specifications for delivered_gmv
    cs_gmv_nyt = cs_did_estimate(panel, "delivered_gmv", control_type="not_yet_treated")
    cs_gmv_samecity = cs_did_estimate(panel, "delivered_gmv", control_type="never_treated", same_city_only=True)
    cs_gmv_active = cs_did_estimate(panel, "delivered_gmv", control_type="never_treated", active_only=True)
    cs_gmv_grp1 = cs_did_estimate(panel, "delivered_gmv", control_type="never_treated", cohort_filter=[9, 10, 11])
    cs_gmv_grp2 = cs_did_estimate(panel, "delivered_gmv", control_type="never_treated", cohort_filter=[17, 18, 19])
    twfe_gmv = twfe_diagnostic(panel, "delivered_gmv")
    twfe_ord = twfe_diagnostic(panel, "delivered_orders")

    # Placebo / falsification test: shift treated cohorts 6 weeks earlier, restrict to pre-actual weeks
    p_placebo = panel.copy()
    p_placebo["placebo_cohort"] = np.where(p_placebo["cohort_week"] > 0, p_placebo["cohort_week"] - 6, 0)
    # Only keep weeks strictly before actual cohort launch for each treated restaurant
    p_placebo = p_placebo[
        (p_placebo["cohort_week"] == 0) | (p_placebo["week_num"] < p_placebo["cohort_week"])
    ].copy()
    cs_placebo_gmv = cs_did_estimate(
        p_placebo,
        "delivered_gmv",
        control_type="never_treated",
        cohort_col="placebo_cohort",
        min_e=-2,
        max_e=4,
    )

    # Incremental GMV / Orders / iROAS
    treated_post_weeks = int(cs_gmv["overall"]["treated_unit_weeks"])
    inc_gmv = cs_gmv["overall"]["att"] * treated_post_weeks
    inc_gmv_lo = cs_gmv["overall"]["ci_low"] * treated_post_weeks
    inc_gmv_hi = cs_gmv["overall"]["ci_high"] * treated_post_weeks
    inc_gmv_lo_city = cs_gmv["overall"]["ci_low_city"] * treated_post_weeks
    inc_gmv_hi_city = cs_gmv["overall"]["ci_high_city"] * treated_post_weeks

    inc_ord = cs_ord["overall"]["att"] * treated_post_weeks
    inc_ord_lo = cs_ord["overall"]["ci_low"] * treated_post_weeks
    inc_ord_hi = cs_ord["overall"]["ci_high"] * treated_post_weeks

    iroas = inc_gmv / fct_spend_sum
    iroas_lo = inc_gmv_lo / fct_spend_sum
    iroas_hi = inc_gmv_hi / fct_spend_sum
    iroas_lo_city = inc_gmv_lo_city / fct_spend_sum
    iroas_hi_city = inc_gmv_hi_city / fct_spend_sum
    iroas_inflight = inc_gmv / attr_spend_inflight
    attributed_roas = attr_gmv_sum / fct_spend_sum

    # Save CSV outputs
    cs_gmv["gt"].to_csv(OUT_DIR / "cs_att_gt_gmv.csv", index=False)
    cs_gmv["event_study"].to_csv(OUT_DIR / "cs_event_study_gmv.csv", index=False)
    cs_gmv["cohort"].to_csv(OUT_DIR / "cs_cohort_att_gmv.csv", index=False)
    cs_ord["event_study"].to_csv(OUT_DIR / "cs_event_study_orders.csv", index=False)

    rob_rows = [
        {"spec": "CS-DiD never-treated (Primary, GMV)", **cs_gmv["overall"]},
        {"spec": "CS-DiD not-yet-treated (GMV)", **cs_gmv_nyt["overall"]},
        {"spec": "CS-DiD same-city never-treated (GMV)", **cs_gmv_samecity["overall"]},
        {"spec": "CS-DiD active-campaign weeks only (GMV)", **cs_gmv_active["overall"]},
        {"spec": "CS-DiD Group 1 cohorts W9-W11 (GMV)", **cs_gmv_grp1["overall"]},
        {"spec": "CS-DiD Group 2 cohorts W17-W19 (GMV)", **cs_gmv_grp2["overall"]},
        {"spec": "CS-DiD Placebo (-6w shift, pre-period, GMV)", **cs_placebo_gmv["overall"]},
        {"spec": "CS-DiD never-treated (Orders)", **cs_ord["overall"]},
        {"spec": "CS-DiD never-treated (AOV)", **cs_aov["overall"]},
        {
            "spec": "TWFE diagnostic (GMV)",
            "att": twfe_gmv["att"],
            "se_restaurant": twfe_gmv["se_restaurant"],
            "ci_low": twfe_gmv["ci_low"],
            "ci_high": twfe_gmv["ci_high"],
            "p_restaurant": twfe_gmv["p_value"],
            "treated_unit_weeks": treated_post_weeks,
        },
        {
            "spec": "TWFE diagnostic (Orders)",
            "att": twfe_ord["att"],
            "se_restaurant": twfe_ord["se_restaurant"],
            "ci_low": twfe_ord["ci_low"],
            "ci_high": twfe_ord["ci_high"],
            "p_restaurant": twfe_ord["p_value"],
            "treated_unit_weeks": treated_post_weeks,
        },
    ]
    pd.DataFrame(rob_rows).to_csv(OUT_DIR / "incrementality_robustness.csv", index=False)

    roas_summary = {
        "treated_restaurants": 411,
        "control_restaurants": 669,
        "treated_post_unit_weeks": treated_post_weeks,
        "att_gmv_per_rest_week": cs_gmv["overall"]["att"],
        "att_gmv_se_rest": cs_gmv["overall"]["se_restaurant"],
        "att_gmv_ci_low": cs_gmv["overall"]["ci_low"],
        "att_gmv_ci_high": cs_gmv["overall"]["ci_high"],
        "att_gmv_p_rest": cs_gmv["overall"]["p_restaurant"],
        "att_gmv_se_city": cs_gmv["overall"]["se_city"],
        "att_gmv_se_city_boot": cs_gmv["overall"]["se_city_boot"],
        "att_gmv_p_city": cs_gmv["overall"]["p_city"],
        "att_orders_per_rest_week": cs_ord["overall"]["att"],
        "att_orders_se_rest": cs_ord["overall"]["se_restaurant"],
        "att_orders_ci_low": cs_ord["overall"]["ci_low"],
        "att_orders_ci_high": cs_ord["overall"]["ci_high"],
        "att_orders_p_rest": cs_ord["overall"]["p_restaurant"],
        "incremental_gmv": inc_gmv,
        "incremental_gmv_ci_low": inc_gmv_lo,
        "incremental_gmv_ci_high": inc_gmv_hi,
        "incremental_gmv_ci_low_city": inc_gmv_lo_city,
        "incremental_gmv_ci_high_city": inc_gmv_hi_city,
        "incremental_orders": inc_ord,
        "incremental_orders_ci_low": inc_ord_lo,
        "incremental_orders_ci_high": inc_ord_hi,
        "total_ad_spend": fct_spend_sum,
        "in_flight_ad_spend": attr_spend_inflight,
        "attributed_gmv_24h_last_click": attr_gmv_sum,
        "attributed_roas": attributed_roas,
        "incremental_roas": iroas,
        "incremental_roas_ci_low": iroas_lo,
        "incremental_roas_ci_high": iroas_hi,
        "incremental_roas_ci_low_city": iroas_lo_city,
        "incremental_roas_ci_high_city": iroas_hi_city,
        "incremental_roas_inflight_spend": iroas_inflight,
        "pretrend_gmv_wald_stat": cs_gmv["overall"].get("pretrend_wald_stat"),
        "pretrend_gmv_df": cs_gmv["overall"].get("pretrend_df"),
        "pretrend_gmv_p_value": cs_gmv["overall"].get("pretrend_p_value"),
        "pretrend_orders_wald_stat": cs_ord["overall"].get("pretrend_wald_stat"),
        "pretrend_orders_df": cs_ord["overall"].get("pretrend_df"),
        "pretrend_orders_p_value": cs_ord["overall"].get("pretrend_p_value"),
        "placebo_gmv_att": cs_placebo_gmv["overall"]["att"],
        "placebo_gmv_p_rest": cs_placebo_gmv["overall"]["p_restaurant"],
        "attribution_overstatement_ratio": attributed_roas / iroas if iroas > 0 else float("nan"),
    }
    (OUT_DIR / "incrementality_summary.json").write_text(
        json.dumps(roas_summary, indent=2), encoding="utf-8"
    )

    plot_figures(panel, cs_gmv["event_study"], cs_ord["event_study"], roas_summary)

    # Write M3 report
    cohort_lines = [
        "| Cohort Week | Restaurants | ATT GMV (INR/wk) | 95% CI (Rest-Clustered) | p-value | City-Clustered SE |",
        "|---:|---:|---:|---|---:|---:|",
    ]
    for _, r in cs_gmv["cohort"].iterrows():
        cohort_lines.append(
            f"| W{int(r['cohort_week'])} | {int(r['treated_unit_weeks']/r['n_gt_cells']):d} | {r['att']:,.2f} | "
            f"[{r['ci_low']:,.2f}, {r['ci_high']:,.2f}] | {r['p_restaurant']:.4g} | {r['se_city']:,.2f} |"
        )

    rob_lines = [
        "| Specification | ATT (per rest-week) | 95% CI (Rest-Clustered) | p-value (Rest) | City SE | Pre-trend p |",
        "|---|---:|---|---:|---:|---:|",
    ]
    for r in rob_rows:
        pt_p = f"{r['pretrend_p_value']:.4f}" if pd.notna(r.get("pretrend_p_value")) else "n/a"
        c_se = f"{r['se_city']:,.2f}" if pd.notna(r.get("se_city")) else "n/a"
        rob_lines.append(
            f"| {r['spec']} | {r['att']:,.2f} | [{r['ci_low']:,.2f}, {r['ci_high']:,.2f}] | "
            f"{r['p_restaurant']:.4g} | {c_se} | {pt_p} |"
        )

    report = "\n".join(
        [
            "# M3 — Causal Incrementality Analysis Report",
            "",
            "**Primary Estimator:** Callaway–Sant'Anna (2021) Group-Time ATT (`ATT(g, t)`), never-treated controls (resolving `PD-01`)",
            "**Attribution Policy:** Last-click, 24h window (`D-012`, adopted as operational canonical policy for descriptive attributed ROAS — resolving `PD-05`)",
            "**Panel:** Balanced restaurant × project_week (`1,080 × 26 = 28,080` rows), 2026-04-06 to 2026-10-04",
            "**Reproducible script:** `analysis/03_incrementality/run_incrementality.py`",
            "",
            "## 1. Executive Summary",
            "",
            f"- **Estimated incremental GMV per treated restaurant-week (ATT):** **₹{cs_gmv['overall']['att']:,.2f}** "
            f"(95% CI restaurant-clustered: `[₹{cs_gmv['overall']['ci_low']:,.2f}, ₹{cs_gmv['overall']['ci_high']:,.2f}]`, "
            f"p = `{cs_gmv['overall']['p_restaurant']:.4g}`; city-clustered SE = `₹{cs_gmv['overall']['se_city']:,.2f}`, "
            f"wild-cluster bootstrap SE = `₹{cs_gmv['overall']['se_city_boot']:,.2f}`).",
            f"- **Estimated incremental delivered orders per treated restaurant-week (ATT):** **{cs_ord['overall']['att']:,.2f}** "
            f"(95% CI: `[{cs_ord['overall']['ci_low']:,.2f}, {cs_ord['overall']['ci_high']:,.2f}]`, p = `{cs_ord['overall']['p_restaurant']:.4g}`).",
            f"- **Total incremental GMV ({treated_post_weeks:,} treated post-adoption restaurant-weeks):** "
            f"**₹{inc_gmv:,.2f}** (95% CI: `[₹{inc_gmv_lo:,.2f}, ₹{inc_gmv_hi:,.2f}]`).",
            f"- **Total incremental delivered orders:** **{inc_ord:,.0f}** (95% CI: `[{inc_ord_lo:,.0f}, {inc_ord_hi:,.0f}]`).",
            f"- **Causal Incremental ROAS (iROAS):** **{iroas:.2f}x** (95% CI: `[{iroas_lo:.2f}x, {iroas_hi:.2f}x]` vs total ad spend ₹{fct_spend_sum:,.2f}; "
            f"city-clustered 95% CI: `[{iroas_lo_city:.2f}x, {iroas_hi_city:.2f}x]`).",
            f"- **Attributed ROAS (Sales / 24h last-click):** **{attributed_roas:.2f}x** — "
            f"**{roas_summary['attribution_overstatement_ratio']:.2f}×** the causal iROAS estimate, because last-click attribution credits organic orders that would have happened without Boost.",
            "",
            "## 2. Treatment & Control Design",
            "",
            "- **Treated restaurants:** `411` restaurants that ran a Boost campaign (each has exactly 1 campaign; 1:1 with `dim_campaigns`).",
            "- **Never-treated controls:** `669` restaurants across all 9 cities (`67–79` per city).",
            "- **Staggered adoption cohorts (6 cohorts, 2 city rollout waves):**",
            "  - Group 1 (launch `2026-06-01`: Bengaluru, Chennai, Hyderabad, Pune): W9 (`54`), W10 (`53`), W11 (`66`).",
            "  - Group 2 (launch `2026-07-27`: Ahmedabad, Delhi, Jaipur, Kolkata, Mumbai): W17 (`89`), W18 (`78`), W19 (`71`).",
            "- **Early campaign endings:** `77` of `411` campaigns ended before `2026-10-04`. Primary estimate uses ITT across all post-adoption weeks (`e ≥ 0`); active-campaign-only check is included in Section 5.",
            "- **Panel reconciliation:** `28,080` rows; exact match to `fct_orders` (`811,935` orders, `₹438,146,397.00` delivered GMV) and `fct_ad_clicks` (`₹7,774,394.02` ad spend).",
            "",
            "## 3. Estimator Selection (`PD-01` Resolution)",
            "",
            "Conventional two-way fixed effects (TWFE) is vulnerable to negative-weighting bias under staggered adoption when treatment effects vary across cohorts or over time. We adopt **Callaway–Sant'Anna (2021) group-time ATT(`g, t`)** with never-treated controls as the primary estimator and report TWFE only as a diagnostic check. Universal base period `g − 1` is used so event-study leads directly test parallel trends.",
            "",
            "## 4. Cohort-Level ATT Results (Delivered GMV)",
            "",
            *cohort_lines,
            "",
            "## 5. Parallel Trends, Placebo & Robustness Checks",
            "",
            f"- **Joint pre-trends Wald test (GMV, `e = −8 … −2`):** `χ²({roas_summary['pretrend_gmv_df']}) = {roas_summary['pretrend_gmv_wald_stat']:.2f}`, `p = {roas_summary['pretrend_gmv_p_value']:.4f}`.",
            f"- **Joint pre-trends Wald test (Orders, `e = −8 … −2`):** `χ²({roas_summary['pretrend_orders_df']}) = {roas_summary['pretrend_orders_wald_stat']:.2f}`, `p = {roas_summary['pretrend_orders_p_value']:.4f}`.",
            f"- **Placebo test (-6w shifted cohorts, pre-actual weeks only, GMV):** ATT = `₹{cs_placebo_gmv['overall']['att']:,.2f}`, `p = {cs_placebo_gmv['overall']['p_restaurant']:.4g}`.",
            "",
            *rob_lines,
            "",
            "## 6. Attributed ROAS vs. Causal Incremental ROAS",
            "",
            "| Metric | Numerator (INR) | Denominator (INR) | Ratio | Type |",
            "|---|---:|---:|---:|---|",
            f"| Attributed ROAS (24h last-click, `D-012`) | {attr_gmv_sum:,.2f} | {fct_spend_sum:,.2f} | **{attributed_roas:.4f}x** | Descriptive (NOT causal) |",
            f"| Incremental ROAS (CS-DiD, never-treated) | {inc_gmv:,.2f} | {fct_spend_sum:,.2f} | **{iroas:.4f}x** | Causal ATT estimate |",
            f"| Incremental ROAS (in-flight spend sensitivity) | {inc_gmv:,.2f} | {attr_spend_inflight:,.2f} | **{iroas_inflight:.4f}x** | Causal sensitivity |",
            "",
            "## 7. Assumptions, Limitations & Business Interpretation",
            "",
            "1. **Parallel trends:** Supported visually (`fig1_parallel_trends_gmv.png`, `fig2_event_study_gmv.png`) and checked via joint Wald test and -6w placebo test.",
            "2. **Self-selection within cities:** Restaurants chose whether to buy Boost. Fixed effects absorb time-invariant differences, but time-varying unobserved shocks coinciding with adoption cannot be ruled out completely.",
            "3. **Few city clusters (`UQ-02`):** Only 9 cities exist, so city-clustered SEs and Rademacher wild cluster bootstrap SEs are reported alongside restaurant-clustered SEs.",
            "4. **SUTVA / spillovers:** Treated restaurants could cannibalize nearby control restaurants within the same city, which would bias `ATT` upward. Same-city vs cross-city controls are compared in the robustness table.",
            "5. **Attribution vs incrementality:** Last-click attribution overstates Boost's incremental return because many clicking customers would have ordered organically from the same restaurant.",
            "",
            "## 8. Generated Visualisations",
            "",
            "- `analysis/03_incrementality/figures/fig1_parallel_trends_gmv.png`",
            "- `analysis/03_incrementality/figures/fig2_event_study_gmv.png`",
            "- `analysis/03_incrementality/figures/fig3_event_study_orders.png`",
            "- `analysis/03_incrementality/figures/fig4_roas_comparison.png`",
        ]
    )
    (OUT_DIR / "M3_Incrementality_Report.md").write_text(report, encoding="utf-8")

    print("=== M3 SUMMARY ===")
    print(json.dumps(roas_summary, indent=2))


if __name__ == "__main__":
    main()
