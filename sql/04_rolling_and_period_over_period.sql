-- ============================================================================
-- Monthly revenue trend with rolling average and period-over-period change
-- Guest and identified customers both included — this is a business-wide
-- revenue trend, not a customer-level metric.
--
-- NOTE: the output column is named year_month, not month. dim_date has a
-- real column called `month` (the 1-12 month number) — an earlier version
-- of this query aliased the year-month string as `month` and SQLite
-- resolved GROUP BY/ORDER BY `month` to dim_date.month instead of the
-- alias, silently collapsing 25 calendar months into 12 (one bucket per
-- month-of-year, mixing 2009/2010/2011 together). Caught by the Phase 2
-- validation script showing only 12 rows where 25 were expected — renamed
-- to avoid the collision, not just patched the symptom.
-- ============================================================================
WITH monthly AS (
    SELECT
        strftime('%Y-%m', d.full_date) AS year_month,
        SUM(f.line_revenue)             AS net_revenue,
        COUNT(DISTINCT f.invoice_no)    AS n_orders,
        COUNT(DISTINCT f.customer_key)  AS n_active_customers
    FROM fact_order_line f
    JOIN dim_date d ON f.date_key = d.date_key
    GROUP BY year_month
),
enriched AS (
    SELECT
        *,
        AVG(net_revenue) OVER (
            ORDER BY year_month ROWS BETWEEN 2 PRECEDING AND CURRENT ROW
        ) AS rolling_3mo_avg_revenue,
        LAG(net_revenue, 1)  OVER (ORDER BY year_month) AS prev_month_revenue,
        LAG(net_revenue, 12) OVER (ORDER BY year_month) AS revenue_12mo_ago
    FROM monthly
)
SELECT
    year_month,
    net_revenue,
    n_orders,
    n_active_customers,
    ROUND(rolling_3mo_avg_revenue, 2) AS rolling_3mo_avg_revenue,
    ROUND((net_revenue - prev_month_revenue) * 100.0 / NULLIF(prev_month_revenue, 0), 2) AS mom_pct_change,
    ROUND((net_revenue - revenue_12mo_ago) * 100.0 / NULLIF(revenue_12mo_ago, 0), 2)     AS yoy_pct_change
FROM enriched
ORDER BY year_month;
