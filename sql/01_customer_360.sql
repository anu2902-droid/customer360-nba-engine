-- ============================================================================
-- Customer 360 table
-- Grain: one row per dim_customer.customer_key (5,878 rows — 5,877 identified
-- customers + 1 synthetic Guest entity).
--
-- This table is the single source of behavioral truth every downstream piece
-- (RFM, lifecycle segmentation, NBA engine, ML) reads from. It does NOT
-- contain segment labels or thresholds — those are judgment calls applied on
-- top of these raw behavioral facts in later scripts (avoids baking an
-- assumption into the fact table it should instead be tested against).
--
-- IMPORTANT: recency/tenure/gap metrics for customer_key = <guest> are
-- meaningless at the individual level (guest = 243K rows from unrelated
-- shoppers collapsed into one entity) — see data dictionary. Downstream
-- consumers must exclude is_guest = 1 from any RFM/lifecycle/NBA scoring
-- and report guest activity only in aggregate.
-- ============================================================================
DROP TABLE IF EXISTS customer_360;

CREATE TABLE customer_360 AS
WITH dataset_bounds AS (
    SELECT MIN(full_date) AS min_date, MAX(full_date) AS max_date
    FROM dim_date
),

order_agg AS (
    SELECT
        f.customer_key,
        COUNT(DISTINCT CASE WHEN f.is_return = 0 THEN f.invoice_no END)   AS n_purchase_orders,
        COUNT(DISTINCT CASE WHEN f.is_return = 1 THEN f.invoice_no END)   AS n_return_orders,
        SUM(CASE WHEN f.is_return = 0 THEN f.line_revenue ELSE 0 END)     AS gross_revenue,
        SUM(CASE WHEN f.is_return = 1 THEN -f.line_revenue ELSE 0 END)    AS returned_revenue,
        SUM(f.line_revenue)                                                AS net_revenue,
        SUM(CASE WHEN f.is_return = 0 THEN f.quantity ELSE 0 END)         AS gross_units,
        COUNT(DISTINCT f.stock_code)                                       AS distinct_products,
        MIN(d.full_date)                                                   AS first_order_date,
        MAX(d.full_date)                                                   AS last_order_date
    FROM fact_order_line f
    JOIN dim_date d ON f.date_key = d.date_key
    GROUP BY f.customer_key
),

-- Distinct purchase (non-return) dates per customer, used to measure the
-- actual gap between orders — the real distribution the Phase 3 lifecycle
-- thresholds must be tested against, not asserted round numbers.
purchase_dates AS (
    SELECT DISTINCT f.customer_key, d.full_date AS order_date
    FROM fact_order_line f
    JOIN dim_date d ON f.date_key = d.date_key
    WHERE f.is_return = 0
),

purchase_gaps AS (
    SELECT
        customer_key,
        order_date,
        julianday(order_date) - julianday(
            LAG(order_date) OVER (PARTITION BY customer_key ORDER BY order_date)
        ) AS days_since_prev_order
    FROM purchase_dates
),

gap_agg AS (
    SELECT
        customer_key,
        COUNT(*)                           AS n_purchase_days,
        AVG(days_since_prev_order)         AS avg_days_between_orders,
        MIN(days_since_prev_order)         AS min_days_between_orders,
        MAX(days_since_prev_order)         AS max_days_between_orders
    FROM purchase_gaps
    GROUP BY customer_key
),

charge_agg AS (
    SELECT
        customer_key,
        SUM(CASE WHEN charge_type = 'discount' THEN amount ELSE 0 END) AS discount_amount,
        SUM(CASE WHEN charge_type = 'postage'  THEN amount ELSE 0 END) AS postage_amount
    FROM fact_order_charge
    GROUP BY customer_key
)

SELECT
    c.customer_key,
    c.customer_id,
    c.is_guest,
    c.country,

    oa.first_order_date,
    oa.last_order_date,
    CAST(julianday(oa.last_order_date) - julianday(oa.first_order_date) AS INTEGER) AS tenure_days,
    CAST(julianday(db.max_date) - julianday(oa.last_order_date) AS INTEGER)         AS recency_days,

    oa.n_purchase_orders,
    oa.n_return_orders,
    ROUND(
        CAST(oa.n_return_orders AS REAL) / NULLIF(oa.n_purchase_orders + oa.n_return_orders, 0), 4
    ) AS order_return_rate,

    ROUND(oa.gross_revenue, 2)     AS gross_revenue,
    ROUND(oa.returned_revenue, 2)  AS returned_revenue,
    ROUND(oa.net_revenue, 2)       AS net_revenue,
    ROUND(
        CAST(oa.returned_revenue AS REAL) / NULLIF(oa.gross_revenue, 0), 4
    ) AS revenue_return_rate,

    ROUND(oa.gross_revenue / NULLIF(oa.n_purchase_orders, 0), 2) AS avg_order_value,
    oa.gross_units,
    oa.distinct_products,

    COALESCE(ga.n_purchase_days, oa.n_purchase_orders) AS n_purchase_days,
    ROUND(ga.avg_days_between_orders, 1) AS avg_days_between_orders,
    ga.min_days_between_orders,
    ga.max_days_between_orders,

    ROUND(COALESCE(cha.discount_amount, 0), 2) AS discount_amount,
    ROUND(COALESCE(cha.postage_amount, 0), 2)  AS postage_amount

FROM dim_customer c
JOIN order_agg oa ON c.customer_key = oa.customer_key
LEFT JOIN gap_agg ga ON c.customer_key = ga.customer_key
LEFT JOIN charge_agg cha ON c.customer_key = cha.customer_key
CROSS JOIN dataset_bounds db;

CREATE INDEX IF NOT EXISTS idx_c360_customer_id ON customer_360(customer_id);
