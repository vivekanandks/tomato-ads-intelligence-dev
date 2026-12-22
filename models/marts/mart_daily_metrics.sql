-- =============================================================================
-- Mart: mart_daily_metrics
-- Sources: fct_orders, fct_ad_clicks, fct_ad_impressions, fct_sessions,
--          int_attribution, int_orders, dim_calendar
-- Grain: one row per city × date (city, date)
--
-- Purpose: Daily business metrics by city: GMV, orders, sessions, AOV,
-- cancellation/payment-failure rates, ad spend, CTR, CPC, conversion rate,
-- and attributed ROAS. Each fact is aggregated to city × date SEPARATELY
-- before joining, to avoid join fan-out between orders, clicks, impressions,
-- and sessions at city × day grain.
--
-- Canonical metric definitions (see docs/METRIC_DEFINITIONS.md, D-001 to D-004):
--   GMV              = SUM(items_value + delivery_fee - discount), delivered only
--   AOV              = GMV / delivered orders
--   Ad spend         = SUM(cost_inr) from ad_clicks (all clicks, incl. pre-launch)
--   CTR              = clicks / impressions (total served impressions)
--   CPC              = ad spend / clicks
--   Conversion rate  = attributed delivered orders / clicks, 24h attribution window
--                      (int_attribution config; last-click policy PD-05 pending)
--   Attributed ROAS  = attributed GMV / ad spend
--   Attributed and incremental ROAS strictly separated (D-010); this mart holds
--   ATTRIBUTED metrics only. Incremental metrics live in mart_incrementality.
--
-- Alignment caveat:
--   `attributed_orders` / `attributed_gmv` are grouped by order_date while
--   `clicks` / `ad_spend` are grouped by click_date. For cross-midnight
--   click→order pairs within the 24h window, daily ratios reflect order-date
--   attribution over same-day clicks. Aggregate over the full period for exact
--   click-cohort reconciliation.
--
-- Attribution window: canonical 24h per D-003. Sensitivity windows (1h, 6h,
-- 48h) live in int_attribution's config CTE; mart_daily_metrics recomputes
-- attributed metrics if int_attribution is rebuilt under a different window.
--
-- Transformations:
--   1. Aggregate fct_orders to city_standardized × order_date (orders, GMV)
--   2. Aggregate fct_ad_clicks to restaurant_city × click_date (clicks, spend,
--      pre-launch vs campaign-attributable split)
--   3. Aggregate fct_ad_impressions to restaurant_city × date (impressions)
--   4. Aggregate fct_sessions to city × date (traffic sessions)
--   5. Aggregate int_attribution + int_orders + fct_ad_clicks to city × order_date
--      (all attributed orders/GMV + campaign-attributable-only subset)
--   6. Left-join all aggregates on (city, date) onto dim_calendar so every
--      city × date in the calendar appears (rows with no activity show NULLs,
--      not dropped records)
--   7. Compute derived ratios with division-by-zero protection (NULL, not 0)
-- =============================================================================

CREATE OR REPLACE TABLE mart_daily_metrics AS
WITH orders_agg AS (
    SELECT
        city_standardized AS city,
        order_date AS date,
        COUNT(*) AS total_orders,
        COUNT(*) FILTER (WHERE status = 'delivered') AS delivered_orders,
        COUNT(*) FILTER (WHERE status = 'cancelled') AS cancelled_orders,
        COUNT(*) FILTER (WHERE status = 'payment_failed') AS payment_failed_orders,
        SUM(delivered_gmv) AS gmv
    FROM fct_orders
    GROUP BY city_standardized, order_date
),
sessions_agg AS (
    SELECT
        city,
        date,
        SUM(sessions) AS sessions
    FROM fct_sessions
    GROUP BY city, date
),
clicks_agg AS (
    SELECT
        restaurant_city AS city,
        click_date AS date,
        COUNT(*) AS clicks,
        SUM(CASE WHEN is_pre_launch THEN 1 ELSE 0 END) AS pre_launch_clicks,
        SUM(CASE WHEN is_campaign_attributable THEN 1 ELSE 0 END) AS campaign_attributable_clicks,
        SUM(cost_inr) AS ad_spend,
        SUM(CASE WHEN is_campaign_attributable THEN cost_inr ELSE 0 END) AS attributable_ad_spend
    FROM fct_ad_clicks
    GROUP BY restaurant_city, click_date
),
impressions_agg AS (
    SELECT
        restaurant_city AS city,
        date,
        SUM(impressions) AS impressions,
        SUM(viewable_impressions) AS viewable_impressions
    FROM fct_ad_impressions
    GROUP BY restaurant_city, date
),
attribution_agg AS (
    SELECT
        o.city_standardized AS city,
        CAST(o.order_ts AS DATE) AS date,
        COUNT(DISTINCT a.order_id) AS attributed_orders,
        SUM(a.order_delivered_gmv) AS attributed_gmv,
        COUNT(DISTINCT CASE WHEN c.is_campaign_attributable THEN a.order_id END) AS campaign_attributed_orders,
        SUM(CASE WHEN c.is_campaign_attributable THEN a.order_delivered_gmv ELSE 0 END) AS campaign_attributed_gmv
    FROM int_attribution a
    INNER JOIN int_orders o ON a.order_id = o.order_id
    INNER JOIN fct_ad_clicks c ON a.click_id = c.click_id
    GROUP BY o.city_standardized, CAST(o.order_ts AS DATE)
)
SELECT
    cal.city,
    cal.date,
    cal.rain_mm,
    cal.is_festival,
    cal.festival_name,
    -- Traffic
    sa.sessions,
    -- Orders / GMV
    oa.total_orders,
    oa.delivered_orders,
    oa.cancelled_orders,
    oa.payment_failed_orders,
    oa.gmv,
    CASE WHEN oa.delivered_orders IS NOT NULL AND oa.delivered_orders > 0
         THEN CAST(oa.gmv AS DOUBLE) / oa.delivered_orders END AS aov,
    CASE WHEN oa.total_orders IS NOT NULL AND oa.total_orders > 0
         THEN CAST(oa.cancelled_orders AS DOUBLE) / oa.total_orders END AS cancellation_rate,
    CASE WHEN oa.total_orders IS NOT NULL AND oa.total_orders > 0
         THEN CAST(oa.payment_failed_orders AS DOUBLE) / oa.total_orders END AS payment_failure_rate,
    -- Clicks / spend
    ca.clicks,
    ca.pre_launch_clicks,
    ca.campaign_attributable_clicks,
    ca.ad_spend,
    ca.attributable_ad_spend,
    -- Impressions
    ia.impressions,
    ia.viewable_impressions,
    -- Derived ratios (canonical definitions, D-001 to D-004)
    CASE WHEN ia.impressions IS NOT NULL AND ia.impressions > 0
         THEN CAST(ca.clicks AS DOUBLE) / ia.impressions END AS ctr,
    CASE WHEN ca.clicks IS NOT NULL AND ca.clicks > 0
         THEN CAST(ca.ad_spend AS DOUBLE) / ca.clicks END AS cpc,
    -- Attribution metrics (24h window, int_attribution config; PD-05 pending)
    aa.attributed_orders,
    aa.attributed_gmv,
    aa.campaign_attributed_orders,
    aa.campaign_attributed_gmv,
    CASE WHEN ca.clicks IS NOT NULL AND ca.clicks > 0
         THEN CAST(aa.attributed_orders AS DOUBLE) / ca.clicks END AS conversion_rate,
    CASE WHEN ca.ad_spend IS NOT NULL AND ca.ad_spend > 0
         THEN CAST(aa.attributed_gmv AS DOUBLE) / ca.ad_spend END AS attributed_roas
FROM dim_calendar cal
LEFT JOIN sessions_agg sa ON cal.city = sa.city AND cal.date = sa.date
LEFT JOIN orders_agg oa ON cal.city = oa.city AND cal.date = oa.date
LEFT JOIN clicks_agg ca ON cal.city = ca.city AND cal.date = ca.date
LEFT JOIN impressions_agg ia ON cal.city = ia.city AND cal.date = ia.date
LEFT JOIN attribution_agg aa ON cal.city = aa.city AND cal.date = aa.date
ORDER BY cal.city, cal.date;

-- Primary key: (city, date)
