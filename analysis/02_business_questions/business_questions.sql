-- Tomato Ads Intelligence — M2: 15 Mandatory Business Questions
-- Executed read-only against tomato_ads.duckdb (M1.3 marts)

-- Q01: What was total GMV over the six months?
SELECT ROUND(SUM(delivered_gmv), 2) AS value
FROM fct_orders
WHERE status = 'delivered';

-- Q02: How many restaurants ran Boost at least once?
SELECT COUNT(DISTINCT restaurant_id) AS value
FROM dim_campaigns;

-- Q03: What is the overall CTR of Boost?
SELECT ROUND(
    CAST((SELECT COUNT(*) FROM fct_ad_clicks) AS DOUBLE) /
    (SELECT SUM(impressions) FROM fct_ad_impressions),
    6
) AS value;

-- Q04: What share of Boost clicks led to an order?
SELECT ROUND(
    CAST((SELECT COUNT(DISTINCT order_id) FROM int_attribution) AS DOUBLE) /
    (SELECT COUNT(*) FROM fct_ad_clicks),
    6
) AS value;

-- Q05: What was total ad spend?
SELECT ROUND(SUM(cost_inr), 2) AS value
FROM fct_ad_clicks;

-- Q06: What is the ROAS of Boost the way sales measures it?
SELECT ROUND(
    (SELECT SUM(order_delivered_gmv) FROM int_attribution) /
    (SELECT SUM(cost_inr) FROM fct_ad_clicks),
    4
) AS value;

-- Q07: Which city has the highest CTR?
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

-- Q08: Which cuisine converts clicks to orders best?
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

-- Q09: After launch, is the average order value different at restaurants that ran Boost?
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

-- Q10: Which week had the lowest GMV in Kolkata, and by how much did it fall?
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

-- Q11: What share of orders were cancelled, and what share failed at payment?
SELECT
    COUNT(*) AS total_orders,
    COUNT(*) FILTER (WHERE status = 'cancelled') AS cancelled_orders,
    ROUND(CAST(COUNT(*) FILTER (WHERE status = 'cancelled') AS DOUBLE) / COUNT(*), 6) AS cancelled_share,
    COUNT(*) FILTER (WHERE status = 'payment_failed') AS payment_failed_orders,
    ROUND(CAST(COUNT(*) FILTER (WHERE status = 'payment_failed') AS DOUBLE) / COUNT(*), 6) AS payment_failed_share
FROM fct_orders;

-- Q12: Which restaurant spent the most on Boost, and how much?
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

-- Q13: What share of all ad spend comes from the top 10% of advertisers?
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

-- Q14: How did all-India GMV change in week 21 compared with week 20?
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

-- Q15: How many distinct customers clicked an ad and then ordered from that restaurant?
SELECT COUNT(DISTINCT customer_id) AS value
FROM int_attribution;
