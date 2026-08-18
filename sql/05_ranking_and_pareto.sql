-- ============================================================================
-- Product revenue concentration (Pareto / 80-20 analysis)
-- Business question: what % of SKUs drive 80% of revenue?
-- Window functions run over a pre-aggregated per-product total, not over
-- raw line items, so ranking never fans out fact-table rows.
-- ============================================================================
WITH product_rev AS (
    SELECT stock_code, SUM(line_revenue) AS revenue, SUM(quantity) AS units_sold
    FROM fact_order_line
    WHERE is_return = 0
    GROUP BY stock_code
),
ranked AS (
    SELECT
        p.stock_code,
        d.description,
        p.revenue,
        p.units_sold,
        RANK() OVER (ORDER BY p.revenue DESC) AS revenue_rank,
        SUM(p.revenue) OVER (ORDER BY p.revenue DESC ROWS UNBOUNDED PRECEDING) AS running_revenue,
        SUM(p.revenue) OVER ()                                                 AS total_revenue,
        COUNT(*) OVER ()                                                        AS total_products
    FROM product_rev p
    JOIN dim_product d ON p.stock_code = d.stock_code
)
SELECT
    stock_code,
    description,
    revenue,
    units_sold,
    revenue_rank,
    total_products,
    ROUND(revenue_rank * 100.0 / total_products, 2)      AS pct_of_products_so_far,
    ROUND(running_revenue * 100.0 / total_revenue, 2)     AS cumulative_pct_revenue
FROM ranked
ORDER BY revenue_rank;
