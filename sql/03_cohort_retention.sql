-- ============================================================================
-- Monthly acquisition cohort retention
-- Business question: of customers who first purchased in month X, what
-- share are still active N months later?
-- Guest entity excluded — cohorting a single synthetic customer that
-- represents 243K unrelated shoppers would fabricate a retention curve.
-- ============================================================================
WITH identified_lines AS (
    SELECT f.customer_key, d.full_date, f.invoice_no
    FROM fact_order_line f
    JOIN dim_date d ON f.date_key = d.date_key
    JOIN dim_customer c ON f.customer_key = c.customer_key
    WHERE f.is_return = 0 AND c.is_guest = 0
),
first_purchase AS (
    SELECT customer_key, MIN(strftime('%Y-%m', full_date)) AS cohort_month
    FROM identified_lines
    GROUP BY customer_key
),
activity AS (
    SELECT DISTINCT customer_key, strftime('%Y-%m', full_date) AS activity_month
    FROM identified_lines
),
cohort_activity AS (
    SELECT
        fp.cohort_month,
        a.activity_month,
        a.customer_key,
        (
            (CAST(strftime('%Y', a.activity_month || '-01') AS INTEGER) * 12
             + CAST(strftime('%m', a.activity_month || '-01') AS INTEGER))
            -
            (CAST(strftime('%Y', fp.cohort_month || '-01') AS INTEGER) * 12
             + CAST(strftime('%m', fp.cohort_month || '-01') AS INTEGER))
        ) AS month_offset
    FROM first_purchase fp
    JOIN activity a ON fp.customer_key = a.customer_key
),
cohort_sizes AS (
    SELECT cohort_month, COUNT(*) AS cohort_size
    FROM first_purchase
    GROUP BY cohort_month
)
SELECT
    ca.cohort_month,
    cs.cohort_size,
    ca.month_offset,
    COUNT(DISTINCT ca.customer_key)                                    AS active_customers,
    ROUND(COUNT(DISTINCT ca.customer_key) * 100.0 / cs.cohort_size, 1) AS retention_pct
FROM cohort_activity ca
JOIN cohort_sizes cs ON ca.cohort_month = cs.cohort_month
GROUP BY ca.cohort_month, ca.month_offset
ORDER BY ca.cohort_month, ca.month_offset;
