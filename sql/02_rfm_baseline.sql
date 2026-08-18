-- ============================================================================
-- RFM baseline scoring (classic quintile RFM)
-- Grain: one row per identified customer (guest excluded — RFM requires a
-- stable identity; scoring the guest entity would be meaningless).
--
-- Purpose: this IS the "what a standard RFM model would say" baseline.
-- It is deliberately kept as its OWN table, not merged into customer_360,
-- so Phase 4's "what RFM alone would have missed" comparison has a fixed,
-- inspectable reference point to argue against.
-- ============================================================================
DROP TABLE IF EXISTS rfm_baseline;

CREATE TABLE rfm_baseline AS
WITH base AS (
    SELECT
        customer_key,
        customer_id,
        recency_days,
        n_purchase_orders AS frequency,
        net_revenue        AS monetary
    FROM customer_360
    WHERE is_guest = 0
),
scored AS (
    SELECT
        *,
        -- Recent customers (low recency_days) should score high -> order DESC
        -- so the largest recency_days (least recent) lands in tile 1.
        NTILE(5) OVER (ORDER BY recency_days DESC) AS r_score,
        NTILE(5) OVER (ORDER BY frequency ASC)     AS f_score,
        NTILE(5) OVER (ORDER BY monetary ASC)      AS m_score
    FROM base
)
SELECT
    customer_key,
    customer_id,
    recency_days,
    frequency,
    monetary,
    r_score,
    f_score,
    m_score,
    (r_score + f_score + m_score)                  AS rfm_total,
    CAST(r_score AS TEXT) || CAST(f_score AS TEXT) || CAST(m_score AS TEXT) AS rfm_segment_code,
    CASE
        WHEN r_score >= 4 AND f_score >= 4 AND m_score >= 4 THEN 'Champions'
        WHEN r_score >= 4 AND f_score <= 2                  THEN 'New/Promising'
        WHEN r_score <= 2 AND f_score >= 4 AND m_score >= 4 THEN 'At-Risk High Value'
        WHEN r_score <= 2 AND f_score <= 2                  THEN 'Lost/Low Value'
        ELSE 'Mid-Tier'
    END AS rfm_label
FROM scored;

CREATE INDEX IF NOT EXISTS idx_rfm_customer_id ON rfm_baseline(customer_id);
