-- ============================================================================
-- Lifecycle segmentation — personalized (relative) threshold, per decision
-- locked 2026-08-18 (see docs/2026-08-18-phase3-lifecycle-thresholds.md).
--
-- A flat "N days since last order = at risk" rule was tested and rejected:
-- the median repeat customer's own normal reorder gap (79.9 days) already
-- exceeds a naive 75-day cutoff, so a flat threshold would misclassify the
-- majority of healthy repeat customers as at-risk. Instead, each repeat
-- customer is compared against their OWN historical cadence.
--
-- Thresholds used (both calibrated against the real distribution, not
-- asserted round numbers — see the companion doc for the full comparison):
--   - Repeat customers (>=2 orders): ratio = recency_days / avg_days_between_orders
--       ratio <= 1.0        -> Active   (still within their normal cycle)
--       1.0 < ratio <= 2.0  -> Cooling  (moderately overdue vs their own pattern)
--       ratio > 2.0         -> At-Risk  (has gone at least 2x their normal gap)
--     k=2.0 chosen after comparing k=1.5/1.75/2.0 — see doc for the
--     resulting segment-size comparison at each value.
--   - One-time purchasers (exactly 1 order, no personal cadence to compare
--     against): calibrated against the population's actual first-to-second-
--     order gap distribution (median 63 days, 75th percentile 141 days).
--     A one-time buyer who hasn't returned within 141 days has gone longer
--     than 75% of customers who DO come back ever take to do so.
--       recency_days <= 141  -> New — Within Normal Repeat Window
--       recency_days > 141   -> One-Time — Past Typical Repeat Window
-- ============================================================================
DROP TABLE IF EXISTS lifecycle_segments;

CREATE TABLE lifecycle_segments AS
SELECT
    customer_key,
    customer_id,
    is_guest,
    n_purchase_orders,
    recency_days,
    avg_days_between_orders,
    CASE
        WHEN n_purchase_orders >= 2
        THEN ROUND(recency_days * 1.0 / NULLIF(avg_days_between_orders, 0), 2)
    END AS ratio_recency_to_avg_gap,
    CASE
        WHEN is_guest = 1 THEN 'Guest — Not Individually Segmented'
        -- n_purchase_orders = 0: this customer's ONLY curated activity is a
        -- return/cancellation with no matching purchase anywhere in the
        -- dataset — their original purchase falls before the dataset's
        -- 2009-12-01 start date. 23 customers (0.4%), a dataset-boundary
        -- artifact, not a modeling choice. See Phase 3 doc for the check.
        WHEN n_purchase_orders = 0 THEN 'Returns-Only — No Purchase Visible in Dataset Window'
        WHEN n_purchase_orders = 1 AND recency_days <= 141 THEN 'New — Within Normal Repeat Window'
        WHEN n_purchase_orders = 1 AND recency_days > 141  THEN 'One-Time — Past Typical Repeat Window'
        WHEN n_purchase_orders >= 2 AND recency_days * 1.0 / NULLIF(avg_days_between_orders, 0) <= 1.0 THEN 'Active'
        WHEN n_purchase_orders >= 2 AND recency_days * 1.0 / NULLIF(avg_days_between_orders, 0) <= 2.0 THEN 'Cooling'
        WHEN n_purchase_orders >= 2 THEN 'At-Risk'
    END AS lifecycle_segment
FROM customer_360;

CREATE INDEX IF NOT EXISTS idx_lifecycle_customer_id ON lifecycle_segments(customer_id);
