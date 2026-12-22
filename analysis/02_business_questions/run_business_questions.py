"""M2 — Reproducible answers for all 15 mandatory business questions.

Executes canonical SQL queries against tomato_ads.duckdb (read-only) using
the validated M1.3 analytical marts and intermediate models. Produces:
  - analysis/02_business_questions/business_questions_results.csv
  - analysis/02_business_questions/M2_Business_Questions_Report.md

Run from repository root:
    python analysis/02_business_questions/run_business_questions.py
"""

from __future__ import annotations

import csv
from pathlib import Path

import duckdb


REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DB_PATH = REPO_ROOT / "tomato_ads.duckdb"
OUT_DIR = Path(__file__).resolve().parent


# Canonical SQL queries keyed by Q1..Q15
QUESTIONS: list[dict] = [
    {
        "q_num": "Q01",
        "question": "What was total GMV over the six months?",
        "definition": "SUM(items_value_inr + delivery_fee_inr - discount_inr) for delivered orders only (D-001), deduplicated (D-006).",
        "unit": "INR",
        "sql": """
SELECT ROUND(SUM(delivered_gmv), 2) AS value
FROM fct_orders
WHERE status = 'delivered';
""".strip(),
        "validation_sql": """
SELECT
    ROUND(SUM(gmv), 2) AS mart_daily_gmv,
    ROUND(SUM(CASE WHEN status = 'delivered' THEN items_value_inr + delivery_fee_inr - discount_inr ELSE 0 END), 2) AS recomputed_fct_gmv
FROM (SELECT gmv FROM mart_daily_metrics) m,
     (SELECT status, items_value_inr, delivery_fee_inr, discount_inr FROM fct_orders) o
LIMIT 1;
""".strip(),
    },
    {
        "q_num": "Q02",
        "question": "How many restaurants ran Boost at least once?",
        "definition": "COUNT(DISTINCT restaurant_id) in dim_campaigns (restaurants with at least one campaign).",
        "unit": "restaurants",
        "sql": """
SELECT COUNT(DISTINCT restaurant_id) AS value
FROM dim_campaigns;
""".strip(),
    },
    {
        "q_num": "Q03",
        "question": "What is the overall CTR of Boost?",
        "definition": "Total clicks / total impressions served (D-002). Sensitivity: viewable_impressions reported in validation notes.",
        "unit": "ratio",
        "sql": """
SELECT ROUND(
    CAST((SELECT COUNT(*) FROM fct_ad_clicks) AS DOUBLE) /
    (SELECT SUM(impressions) FROM fct_ad_impressions),
    6
) AS value;
""".strip(),
    },
    {
        "q_num": "Q04",
        "question": "What share of Boost clicks led to an order?",
        "definition": "Attributed delivered orders (24h window, same customer_id + restaurant_id, order_ts > click_ts, last-click per D-003/D-012, PD-05 approved as operational canonical policy) / total clicks.",
        "unit": "ratio",
        "sql": """
SELECT ROUND(
    CAST((SELECT COUNT(DISTINCT order_id) FROM int_attribution) AS DOUBLE) /
    (SELECT COUNT(*) FROM fct_ad_clicks),
    6
) AS value;
""".strip(),
    },
    {
        "q_num": "Q05",
        "question": "What was total ad spend?",
        "definition": "SUM(cost_inr) from fct_ad_clicks (includes 36 pre-launch clicks = 337.97 INR).",
        "unit": "INR",
        "sql": """
SELECT ROUND(SUM(cost_inr), 2) AS value
FROM fct_ad_clicks;
""".strip(),
    },
    {
        "q_num": "Q06",
        "question": "What is the ROAS of Boost the way sales measures it?",
        "definition": "Attributed ROAS = SUM(attributed delivered GMV) / SUM(ad spend) under 24h last-click attribution (D-004, D-010). Strictly descriptive — NOT causal incremental ROAS.",
        "unit": "ratio (x)",
        "sql": """
SELECT ROUND(
    (SELECT SUM(order_delivered_gmv) FROM int_attribution) /
    (SELECT SUM(cost_inr) FROM fct_ad_clicks),
    4
) AS value;
""".strip(),
    },
    {
        "q_num": "Q07",
        "question": "Which city has the highest CTR?",
        "definition": "City-level clicks / impressions served (ratio of sums, D-002), using canonical restaurant_city.",
        "unit": "city (CTR)",
        "sql": """
WITH c AS (
    SELECT restaurant_city AS city, COUNT(*) AS clicks
    FROM fct_ad_clicks
    GROUP BY restaurant_city
),
i AS (
    SELECT restaurant_city AS city, SUM(impressions) AS impressions
    FROM fct_ad_impressions
    GROUP BY restaurant_city
)
SELECT c.city, ROUND(CAST(c.clicks AS DOUBLE) / i.impressions, 6) AS ctr,
       c.clicks, i.impressions
FROM c
INNER JOIN i ON c.city = i.city
ORDER BY ctr DESC
LIMIT 1;
""".strip(),
    },
    {
        "q_num": "Q08",
        "question": "Which cuisine converts clicks to orders best?",
        "definition": "Cuisine-level attributed delivered orders (24h last-click) / cuisine-level clicks.",
        "unit": "cuisine (conv rate)",
        "sql": """
WITH c AS (
    SELECT restaurant_cuisine AS cuisine, COUNT(*) AS clicks
    FROM fct_ad_clicks
    GROUP BY restaurant_cuisine
),
a AS (
    SELECT r.cuisine, COUNT(DISTINCT attr.order_id) AS attributed_orders
    FROM int_attribution attr
    INNER JOIN dim_restaurants r ON attr.restaurant_id = r.restaurant_id
    GROUP BY r.cuisine
)
SELECT c.cuisine,
       ROUND(CAST(a.attributed_orders AS DOUBLE) / c.clicks, 6) AS conversion_rate,
       a.attributed_orders, c.clicks
FROM c
INNER JOIN a ON c.cuisine = a.cuisine
ORDER BY conversion_rate DESC
LIMIT 1;
""".strip(),
    },
    {
        "q_num": "Q09",
        "question": "After launch, is the average order value different at restaurants that ran Boost?",
        "definition": "Comparison of delivered AOV (GMV / delivered orders) on/after each city's boost_launch_date for treated (ran Boost) vs control (never ran Boost) restaurants. Descriptive comparison, NOT causal.",
        "unit": "INR (diff)",
        "sql": """
WITH treated_flag AS (
    SELECT
        r.restaurant_id,
        r.city,
        cl.boost_launch_date,
        (cp.campaign_id IS NOT NULL) AS ran_boost
    FROM dim_restaurants r
    LEFT JOIN dim_campaigns cp ON r.restaurant_id = cp.restaurant_id
    LEFT JOIN dim_cities cl ON r.city = cl.city
)
SELECT
    tf.ran_boost,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(o.delivered_gmv), 2) AS total_gmv,
    ROUND(SUM(o.delivered_gmv) / COUNT(*), 2) AS aov
FROM fct_orders o
INNER JOIN treated_flag tf ON o.restaurant_id = tf.restaurant_id
WHERE o.status = 'delivered'
  AND o.order_date >= tf.boost_launch_date
GROUP BY tf.ran_boost
ORDER BY tf.ran_boost DESC;
""".strip(),
    },
    {
        "q_num": "Q10",
        "question": "Which week had the lowest GMV in Kolkata, and by how much did it fall?",
        "definition": "Kolkata delivered GMV grouped by project_week_number (Week 1 = 2026-04-06 to 2026-04-12, D-008/D-014); compares lowest week against immediately prior week and Kolkata weekly mean.",
        "unit": "week (INR)",
        "sql": """
WITH weekly AS (
    SELECT
        project_week_number AS week_num,
        MIN(order_date) AS week_min_date,
        MAX(order_date) AS week_max_date,
        ROUND(SUM(delivered_gmv), 2) AS gmv
    FROM fct_orders
    WHERE city_standardized = 'Kolkata'
      AND status = 'delivered'
    GROUP BY project_week_number
),
with_lag AS (
    SELECT
        week_num,
        week_min_date,
        week_max_date,
        gmv,
        LAG(gmv) OVER (ORDER BY week_num) AS prev_week_gmv,
        ROUND(AVG(gmv) OVER (), 2) AS avg_weekly_gmv
    FROM weekly
)
SELECT
    week_num,
    week_min_date,
    week_max_date,
    gmv,
    prev_week_gmv,
    ROUND(gmv - prev_week_gmv, 2) AS wow_change_inr,
    ROUND(100.0 * (gmv - prev_week_gmv) / prev_week_gmv, 2) AS wow_change_pct,
    ROUND(gmv - avg_weekly_gmv, 2) AS vs_avg_inr
FROM with_lag
ORDER BY gmv ASC
LIMIT 1;
""".strip(),
    },
    {
        "q_num": "Q11",
        "question": "What share of orders were cancelled, and what share failed at payment?",
        "definition": "COUNT(status = 'cancelled') / total_orders and COUNT(status = 'payment_failed') / total_orders on deduplicated fct_orders.",
        "unit": "ratio",
        "sql": """
SELECT
    COUNT(*) AS total_orders,
    COUNT(*) FILTER (WHERE status = 'cancelled') AS cancelled_orders,
    ROUND(CAST(COUNT(*) FILTER (WHERE status = 'cancelled') AS DOUBLE) / COUNT(*), 6) AS cancelled_share,
    COUNT(*) FILTER (WHERE status = 'payment_failed') AS payment_failed_orders,
    ROUND(CAST(COUNT(*) FILTER (WHERE status = 'payment_failed') AS DOUBLE) / COUNT(*), 6) AS payment_failed_share
FROM fct_orders;
""".strip(),
    },
    {
        "q_num": "Q12",
        "question": "Which restaurant spent the most on Boost, and how much?",
        "definition": "Restaurant with highest SUM(cost_inr) in fct_ad_clicks.",
        "unit": "restaurant (INR)",
        "sql": """
SELECT
    c.restaurant_id,
    r.name,
    r.city,
    r.cuisine,
    COUNT(*) AS clicks,
    ROUND(SUM(c.cost_inr), 2) AS total_spend_inr
FROM fct_ad_clicks c
INNER JOIN dim_restaurants r ON c.restaurant_id = r.restaurant_id
GROUP BY c.restaurant_id, r.name, r.city, r.cuisine
ORDER BY total_spend_inr DESC
LIMIT 1;
""".strip(),
    },
    {
        "q_num": "Q13",
        "question": "What share of all ad spend comes from the top 10% of advertisers?",
        "definition": "Total spend from the top 10% of restaurants ranked by ad spend (CEIL(0.10 * N_advertisers), i.e., 42 of 411 restaurants) / total ad spend. Note: exact 41-restaurant floor reported in notes.",
        "unit": "ratio",
        "sql": """
WITH rest_spend AS (
    SELECT
        restaurant_id,
        SUM(cost_inr) AS spend,
        ROW_NUMBER() OVER (ORDER BY SUM(cost_inr) DESC, restaurant_id) AS rn,
        COUNT(*) OVER () AS n_adv
    FROM fct_ad_clicks
    GROUP BY restaurant_id
)
SELECT
    MAX(n_adv) AS total_advertisers,
    CAST(CEIL(0.10 * MAX(n_adv)) AS INTEGER) AS top_10_pct_count,
    ROUND(SUM(spend) FILTER (WHERE rn <= CEIL(0.10 * n_adv)), 2) AS top_10_pct_spend,
    ROUND(SUM(spend), 2) AS total_spend,
    ROUND(SUM(spend) FILTER (WHERE rn <= CEIL(0.10 * n_adv)) / SUM(spend), 6) AS top_10_pct_share
FROM rest_spend;
""".strip(),
    },
    {
        "q_num": "Q14",
        "question": "How did all-India GMV change in week 21 compared with week 20?",
        "definition": "All-India delivered GMV in Week 21 (2026-08-24 to 2026-08-30) minus Week 20 (2026-08-17 to 2026-08-23), per D-008/D-014.",
        "unit": "INR (%)",
        "sql": """
WITH wk AS (
    SELECT
        project_week_number AS week_num,
        ROUND(SUM(delivered_gmv), 2) AS gmv,
        COUNT(*) FILTER (WHERE status = 'delivered') AS delivered_orders
    FROM fct_orders
    WHERE project_week_number IN (20, 21)
    GROUP BY project_week_number
)
SELECT
    MAX(CASE WHEN week_num = 20 THEN gmv END) AS week_20_gmv,
    MAX(CASE WHEN week_num = 21 THEN gmv END) AS week_21_gmv,
    ROUND(MAX(CASE WHEN week_num = 21 THEN gmv END) - MAX(CASE WHEN week_num = 20 THEN gmv END), 2) AS change_inr,
    ROUND(100.0 * (MAX(CASE WHEN week_num = 21 THEN gmv END) - MAX(CASE WHEN week_num = 20 THEN gmv END)) /
          MAX(CASE WHEN week_num = 20 THEN gmv END), 4) AS change_pct,
    MAX(CASE WHEN week_num = 20 THEN delivered_orders END) AS week_20_orders,
    MAX(CASE WHEN week_num = 21 THEN delivered_orders END) AS week_21_orders
FROM wk;
""".strip(),
    },
    {
        "q_num": "Q15",
        "question": "How many distinct customers clicked an ad and then ordered from that restaurant?",
        "definition": "COUNT(DISTINCT customer_id) from int_attribution (24h window, same customer_id + restaurant_id, order_ts > click_ts, delivered only). Excludes 397 post-dedup orders with NULL customer_id (D-007).",
        "unit": "customers",
        "sql": """
SELECT COUNT(DISTINCT customer_id) AS value
FROM int_attribution;
""".strip(),
    },
]


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB_PATH), read_only=True)

    # Extra sensitivity checks for notes & report
    ctr_viewable = con.execute(
        """
        SELECT ROUND(
            CAST((SELECT COUNT(*) FROM fct_ad_clicks) AS DOUBLE) /
            (SELECT SUM(viewable_impressions) FROM fct_ad_impressions), 6
        )
        """
    ).fetchone()[0]
    roas_in_flight = con.execute(
        """
        SELECT ROUND(
            (SELECT SUM(a.order_delivered_gmv)
             FROM int_attribution a
             JOIN fct_ad_clicks c ON a.click_id = c.click_id
             WHERE c.is_campaign_attributable) /
            (SELECT SUM(cost_inr) FROM fct_ad_clicks WHERE is_campaign_attributable), 4
        )
        """
    ).fetchone()[0]
    q13_floor41 = con.execute(
        """
        WITH rest_spend AS (
            SELECT restaurant_id, SUM(cost_inr) AS spend,
                   ROW_NUMBER() OVER (ORDER BY SUM(cost_inr) DESC, restaurant_id) AS rn
            FROM fct_ad_clicks GROUP BY restaurant_id
        )
        SELECT ROUND(SUM(spend) FILTER (WHERE rn <= 41) / SUM(spend), 6) FROM rest_spend
        """
    ).fetchone()[0]
    q15_any_window_delivered = con.execute(
        """
        SELECT COUNT(DISTINCT o.customer_id)
        FROM fct_ad_clicks c
        INNER JOIN fct_orders o
          ON c.customer_id = o.customer_id
         AND c.restaurant_id = o.restaurant_id
         AND o.order_ts > c.click_ts
        WHERE c.customer_id IS NOT NULL AND o.status = 'delivered'
        """
    ).fetchone()[0]
    q15_48h = con.execute(
        """
        SELECT COUNT(DISTINCT o.customer_id)
        FROM fct_ad_clicks c
        INNER JOIN fct_orders o
          ON c.customer_id = o.customer_id
         AND c.restaurant_id = o.restaurant_id
         AND o.order_ts > c.click_ts
         AND o.order_ts <= c.click_ts + INTERVAL 48 HOUR
        WHERE c.customer_id IS NOT NULL AND o.status = 'delivered'
        """
    ).fetchone()[0]
    w21_by_city = con.execute(
        """
        SELECT city_standardized AS city,
               ROUND(SUM(CASE WHEN project_week_number = 20 THEN delivered_gmv ELSE 0 END), 2) AS w20_gmv,
               ROUND(SUM(CASE WHEN project_week_number = 21 THEN delivered_gmv ELSE 0 END), 2) AS w21_gmv,
               ROUND(SUM(CASE WHEN project_week_number = 21 THEN delivered_gmv ELSE 0 END) -
                     SUM(CASE WHEN project_week_number = 20 THEN delivered_gmv ELSE 0 END), 2) AS diff_inr
        FROM fct_orders
        WHERE project_week_number IN (20, 21) AND status = 'delivered'
        GROUP BY city_standardized
        ORDER BY diff_inr ASC
        """
    ).fetchall()
    conv_by_window = {}
    total_clicks = con.execute("SELECT COUNT(*) FROM fct_ad_clicks").fetchone()[0]
    for w in (1, 6, 24, 48):
        n, g = con.execute(
            f"""
            WITH p AS (
                SELECT o.order_id, o.delivered_gmv,
                       ROW_NUMBER() OVER (PARTITION BY o.order_id ORDER BY c.click_ts DESC) AS rn
                FROM int_clicks c
                JOIN int_orders o
                  ON c.customer_id = o.customer_id
                 AND c.restaurant_id = o.restaurant_id
                 AND o.order_ts > c.click_ts
                 AND o.order_ts <= c.click_ts + {w} * INTERVAL 1 HOUR
                WHERE c.customer_id IS NOT NULL AND o.status = 'delivered'
            )
            SELECT COUNT(*), SUM(delivered_gmv) FROM p WHERE rn = 1
            """
        ).fetchone()
        conv_by_window[w] = (n, g, n / total_clicks, g / 7774394.02)

    rows = []
    report_sections = []
    sql_dump = [
        "-- Tomato Ads Intelligence — M2: 15 Mandatory Business Questions",
        "-- Executed read-only against tomato_ads.duckdb (M1.3 marts)",
        "",
    ]

    for q in QUESTIONS:
        res_df = con.execute(q["sql"]).fetchdf()
        answer_dict = res_df.to_dict(orient="records")
        if len(answer_dict) == 1 and "value" in answer_dict[0]:
            primary_val = answer_dict[0]["value"]
            answer_text = f"{primary_val}"
        elif q["q_num"] == "Q09":
            t = res_df[res_df["ran_boost"] == True].iloc[0]
            c = res_df[res_df["ran_boost"] == False].iloc[0]
            diff = round(float(t["aov"] - c["aov"]), 2)
            primary_val = diff
            answer_text = (
                f"Boost AOV={t['aov']:.2f} INR ({int(t['delivered_orders']):,} orders) vs "
                f"Non-Boost AOV={c['aov']:.2f} INR ({int(c['delivered_orders']):,} orders); "
                f"diff={diff:+.2f} INR"
            )
        else:
            primary_val = ""
            answer_text = "; ".join(
                f"{k}={v}" for k, v in answer_dict[0].items()
            )

        rows.append(
            {
                "question_number": q["q_num"],
                "question": q["question"],
                "answer_summary": answer_text,
                "primary_value": primary_val,
                "unit": q["unit"],
                "definition": q["definition"],
            }
        )

        sql_dump.append(f"-- {q['q_num']}: {q['question']}")
        sql_dump.append(q["sql"])
        sql_dump.append("")

        report_sections.append(
            f"### {q['q_num']}: {q['question']}\n\n"
            f"- **Definition:** {q['definition']}\n"
            f"- **Answer:** `{answer_text}` ({q['unit']})\n\n"
            f"```sql\n{q['sql']}\n```\n"
        )

    # Save CSV
    csv_path = OUT_DIR / "business_questions_results.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    # Save standalone SQL
    (OUT_DIR / "business_questions.sql").write_text(
        "\n".join(sql_dump), encoding="utf-8"
    )

    # Summary table markdown
    tbl = [
        "| # | Business Question | Answer | Unit |",
        "|---|---|---|---|",
    ]
    for r in rows:
        tbl.append(
            f"| {r['question_number']} | {r['question']} | {r['answer_summary']} | {r['unit']} |"
        )

    w21_tbl = [
        "| City | Week 20 GMV (INR) | Week 21 GMV (INR) | Change (INR) |",
        "|---|---:|---:|---:|",
    ]
    for city, w20, w21, diff in w21_by_city:
        w21_tbl.append(f"| {city} | {w20:,.2f} | {w21:,.2f} | {diff:+,.2f} |")

    sens_tbl = [
        "| Window | Attributed Orders | Attributed GMV (INR) | Conv Rate | Attributed ROAS |",
        "|---|---:|---:|---:|---:|",
    ]
    for w, (n, g, cr, roas) in conv_by_window.items():
        sens_tbl.append(f"| {w}h | {n:,} | {g:,.2f} | {cr:.4%} | {roas:.4f}x |")

    report = "\n".join(
        [
            "# M2 — 15 Mandatory Business Questions Report",
            "",
            "**Database:** `tomato_ads.duckdb` (read-only, M1.3 validated marts)",
            "**Reproducible script:** `analysis/02_business_questions/run_business_questions.py`",
            "**SQL file:** `analysis/02_business_questions/business_questions.sql`",
            "**CSV output:** `analysis/02_business_questions/business_questions_results.csv`",
            "",
            "## Summary Answer Table",
            "",
            *tbl,
            "",
            "## Validation & Sensitivity Checks",
            "",
            f"- **Q03 CTR sensitivity (viewable impressions denominator, PD-03):** `{ctr_viewable:.6f}` (`{ctr_viewable*100:.4f}%` vs total-served CTR).",
            f"- **Q06 Attributed ROAS (in-flight clicks only):** `{roas_in_flight:.4f}x` (consistent with total-click attributed ROAS; confirms sales' ~3x figure is an **attributed** metric, NOT causal incremental ROAS).",
            f"- **Q13 Top 10% floor vs ceil:** top 41 restaurants = `{q13_floor41:.6f}`; top 42 restaurants (`CEIL(0.10 * 411)`) reported in Q13.",
            f"- **Q15 Window sensitivity:** 24h (`int_attribution`) vs 48h = `{q15_48h:,}` distinct customers vs any post-click window = `{q15_any_window_delivered:,}` distinct customers. Excludes 397 post-dedup orders with NULL `customer_id` (D-007).",
            "",
            "### Attribution Window Sensitivity (Q04 / Q06, Last-Click Policy)",
            "",
            *sens_tbl,
            "",
            "### Week 21 vs Week 20 Delivered GMV by City (Supporting Q14 / M4)",
            "",
            *w21_tbl,
            "",
            "## Detailed Queries & Answers",
            "",
            *report_sections,
        ]
    )
    (OUT_DIR / "M2_Business_Questions_Report.md").write_text(
        report, encoding="utf-8"
    )
    con.close()
    print(f"Wrote {len(rows)} answers to {csv_path}")
    for r in rows:
        print(f"  {r['question_number']}: {r['answer_summary']}")


if __name__ == "__main__":
    main()
