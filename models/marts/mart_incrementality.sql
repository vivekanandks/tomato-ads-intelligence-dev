-- =============================================================================
-- Mart: mart_incrementality
-- Sources: fct_orders, fct_ad_clicks, dim_campaigns, dim_cities, int_attribution,
--          int_orders
-- Grain: one row per restaurant (restaurant_id)
--
-- PURPOSE AND SCOPE (READ BEFORE USING):
--   This mart prepares restaurant-level pre/post-treatment aggregates required
--   for incrementality estimation. It is a DESCRIPTIVE staging step for the
--   DiD analysis planned in M3. It does NOT estimate causal effects itself.
--
--   PD-01 (DiD estimator: Callaway–Sant'Anna vs Sun–Abraham vs TWFE) is PENDING.
--   PD-05 (attribution multi-match policy: last-click proposed, NOT approved) is PENDING.
--   Confidence intervals and formal inference are NOT included here; they are
--   part of M3 (incrementality). No unsupported causal assumptions are made.
--
--   "Attributed" metrics here use the proposed last-click policy at the
--   canonical 24h window and are kept strictly separate from any incremental
--   estimate (D-010). Never label attributed sales as incremental sales.
--
-- Treatment definition:
--   is_treated = TRUE if the restaurant has a campaign (campaign_id present in
--   dim_campaigns), i.e., it adopted Boost. Control restaurants have no campaign.
--   treatment_start_date = campaign start date for treated; city Boost launch
--   date for controls (placebo treatment time at city rollout).
--
-- Pre/post periods are defined relative to each restaurant's
-- treatment_start_date:
--   pre_period:  order_date <  treatment_start_date
--   post_period: order_date >= treatment_start_date
--
-- Columns labeled "raw" (e.g., raw_gmv_lift) are simple before-after differences
-- and are NOT causal estimates.
--
-- Transformations:
--   1. Join restaurants to campaigns (LEFT; control restaurants have NULL campaign)
--   2. Attach city group and city Boost launch date from dim_cities
--   3. Determine is_treated and treatment_start_date per restaurant
--   4. Aggregate fct_orders into pre/post orders and GMV per restaurant
--   5. Aggregate fct_ad_clicks into pre/post clicks and spend per restaurant
--   6. Aggregate int_attribution into attributed orders / attributed GMV (24h)
--   7. Compute raw (non-causal) pre/post differences for reference only
-- =============================================================================

CREATE OR REPLACE TABLE mart_incrementality AS
WITH restaurant_treatment AS (
    SELECT
        r.restaurant_id,
        r.city,
        cl.city_group,
        cl.boost_launch_date,
        cp.campaign_id,
        cp.campaign_start_date,
        cp.campaign_end_date,
        cp.objective AS campaign_objective,
        CASE WHEN cp.campaign_id IS NOT NULL THEN TRUE ELSE FALSE END AS is_treated,
        COALESCE(cp.campaign_start_date, cl.boost_launch_date) AS treatment_start_date
    FROM dim_restaurants r
    LEFT JOIN dim_campaigns cp ON r.restaurant_id = cp.restaurant_id
    LEFT JOIN dim_cities cl ON r.city = cl.city
),
orders_agg AS (
    SELECT
        o.restaurant_id,
        COUNT(*) AS total_orders,
        SUM(CASE WHEN o.order_date < rt.treatment_start_date THEN 1 ELSE 0 END) AS pre_orders,
        SUM(CASE WHEN o.order_date >= rt.treatment_start_date THEN 1 ELSE 0 END) AS post_orders,
        SUM(CASE WHEN o.order_date < rt.treatment_start_date AND o.status = 'delivered' THEN 1 ELSE 0 END) AS pre_delivered_orders,
        SUM(CASE WHEN o.order_date >= rt.treatment_start_date AND o.status = 'delivered' THEN 1 ELSE 0 END) AS post_delivered_orders,
        SUM(CASE WHEN o.order_date < rt.treatment_start_date THEN o.delivered_gmv ELSE 0 END) AS pre_gmv,
        SUM(CASE WHEN o.order_date >= rt.treatment_start_date THEN o.delivered_gmv ELSE 0 END) AS post_gmv
    FROM fct_orders o
    INNER JOIN restaurant_treatment rt ON o.restaurant_id = rt.restaurant_id
    GROUP BY o.restaurant_id
),
clicks_agg AS (
    SELECT
        c.restaurant_id,
        COUNT(*) AS total_clicks,
        SUM(CASE WHEN c.click_date < rt.treatment_start_date THEN 1 ELSE 0 END) AS pre_clicks,
        SUM(CASE WHEN c.click_date >= rt.treatment_start_date THEN 1 ELSE 0 END) AS post_clicks,
        SUM(CASE WHEN c.click_date < rt.treatment_start_date THEN c.cost_inr ELSE 0 END) AS pre_spend,
        SUM(CASE WHEN c.click_date >= rt.treatment_start_date THEN c.cost_inr ELSE 0 END) AS post_spend,
        SUM(CASE WHEN c.is_campaign_attributable THEN 1 ELSE 0 END) AS campaign_attributable_clicks,
        SUM(CASE WHEN c.is_campaign_attributable THEN c.cost_inr ELSE 0 END) AS attributable_spend
    FROM fct_ad_clicks c
    INNER JOIN restaurant_treatment rt ON c.restaurant_id = rt.restaurant_id
    GROUP BY c.restaurant_id
),
attribution_agg AS (
    SELECT
        o.restaurant_id,
        COUNT(DISTINCT a.order_id) AS attributed_orders,
        SUM(a.order_delivered_gmv) AS attributed_gmv,
        COUNT(DISTINCT CASE WHEN c.is_campaign_attributable THEN a.order_id END) AS campaign_attributed_orders,
        SUM(CASE WHEN c.is_campaign_attributable THEN a.order_delivered_gmv ELSE 0 END) AS campaign_attributed_gmv
    FROM int_attribution a
    INNER JOIN int_orders o ON a.order_id = o.order_id
    INNER JOIN fct_ad_clicks c ON a.click_id = c.click_id
    GROUP BY o.restaurant_id
)
SELECT
    rt.restaurant_id,
    rt.city,
    rt.city_group,
    rt.boost_launch_date,
    rt.campaign_id,
    rt.campaign_start_date,
    rt.campaign_end_date,
    rt.campaign_objective,
    rt.is_treated,
    rt.treatment_start_date,
    oa.total_orders,
    oa.pre_orders,
    oa.post_orders,
    oa.pre_delivered_orders,
    oa.post_delivered_orders,
    oa.pre_gmv,
    oa.post_gmv,
    ca.total_clicks,
    ca.pre_clicks,
    ca.post_clicks,
    ca.pre_spend,
    ca.post_spend,
    ca.campaign_attributable_clicks,
    ca.attributable_spend,
    aa.attributed_orders,
    aa.attributed_gmv,
    aa.campaign_attributed_orders,
    aa.campaign_attributed_gmv,
    -- Raw (non-causal) before-after differences — reference only, NOT incremental
    CASE WHEN oa.post_gmv IS NOT NULL AND oa.pre_gmv IS NOT NULL
         THEN oa.post_gmv - oa.pre_gmv END AS raw_gmv_lift,
    CASE WHEN oa.post_orders IS NOT NULL AND oa.pre_orders IS NOT NULL
         THEN oa.post_orders - oa.pre_orders END AS raw_orders_lift,
    -- Attributed ROAS (proposed last-click, 24h; PD-05 pending — NOT approved)
    CASE WHEN ca.post_spend IS NOT NULL AND ca.post_spend > 0
         THEN CAST(aa.attributed_gmv AS DOUBLE) / ca.post_spend END AS post_period_attributed_roas,
    CASE WHEN ca.attributable_spend IS NOT NULL AND ca.attributable_spend > 0
         THEN CAST(aa.campaign_attributed_gmv AS DOUBLE) / ca.attributable_spend END AS campaign_attributed_roas
FROM restaurant_treatment rt
LEFT JOIN orders_agg oa ON rt.restaurant_id = oa.restaurant_id
LEFT JOIN clicks_agg ca ON rt.restaurant_id = ca.restaurant_id
LEFT JOIN attribution_agg aa ON rt.restaurant_id = aa.restaurant_id
ORDER BY rt.restaurant_id;

-- Primary key: restaurant_id
