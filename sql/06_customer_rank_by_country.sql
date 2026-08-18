-- ============================================================================
-- Customer rank within country
-- Identified customers only — ranking the single guest entity against real
-- individual customers would compare an aggregate of 243K unrelated
-- transactions to one person, which is not a meaningful rank.
-- ============================================================================
SELECT
    customer_key,
    customer_id,
    country,
    net_revenue,
    RANK() OVER (PARTITION BY country ORDER BY net_revenue DESC) AS rank_in_country,
    COUNT(*) OVER (PARTITION BY country)                          AS customers_in_country
FROM customer_360
WHERE is_guest = 0
ORDER BY country, rank_in_country;
