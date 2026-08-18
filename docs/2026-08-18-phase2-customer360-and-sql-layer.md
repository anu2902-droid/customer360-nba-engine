# Phase 2 — Customer 360 Table & Advanced SQL Analysis Layer

## What was built
- `sql/01_customer_360.sql` → `customer_360` table (5,877 rows: 1 guest + 5,876 identified customers with real product purchases). Recency/frequency/monetary, tenure, average inter-purchase gap (via `LAG` window function over each customer's ordered purchase dates), return rate, discount/postage exposure.
- `sql/02_rfm_baseline.sql` → `rfm_baseline` table. Classic `NTILE(5)` quintile RFM, kept as its own table (not merged into `customer_360`) so it stands as a fixed comparison point for the "what RFM alone would have missed" analysis coming in Phase 4.
- `sql/03_cohort_retention.sql` — monthly acquisition cohorts × month-offset retention, via window-function-free date arithmetic on distinct (customer, month) activity pairs.
- `sql/04_rolling_and_period_over_period.sql` — monthly revenue trend, 3-month rolling average (`AVG() OVER (ROWS BETWEEN 2 PRECEDING...)`), MoM and YoY % change (`LAG`).
- `sql/05_ranking_and_pareto.sql` — product revenue concentration (`RANK()`, cumulative `SUM() OVER`).
- `sql/06_customer_rank_by_country.sql` — `RANK() OVER (PARTITION BY country ...)`.

Result CSVs for all of the above are in `results/` — small enough to commit directly, unlike the underlying database.

## Two real issues the validation checks caught (not just "code ran once")

**1. A GROUP BY column-collision bug that silently produced wrong numbers.** The first version of the monthly trend query aliased its year-month string as `month`. `dim_date` already has a real column called `month` (the integer 1–12). SQLite resolved `GROUP BY month` / `ORDER BY month` to the real `dim_date.month` column instead of the alias, collapsing 25 calendar months (Dec 2009 – Dec 2011) into 12 buckets keyed by month-number only — mixing 2009, 2010, and 2011 data into the same row. The output still looked plausible (12 rows, real-looking revenue numbers) — it would have passed a casual glance. Caught because the validation script asserted an expected row count and the mismatch (12 vs. 25) forced a look. Renamed the alias to `year_month`; documented the root cause in the SQL file itself so it can't quietly regress.

**2. One identified customer (ID 12636, USA) has zero rows in `fact_order_line`.** Their only transaction is a standalone `POST` (postage) line with no product purchase — likely a shipping-only correction tied to an existing customer ID. `customer_360` is built via `INNER JOIN` to `fact_order_line`, so this customer is correctly absent from any purchase-behavior table (there's no purchase to characterize). Immaterial at n=1, but documented rather than silently dropped — this is exactly the kind of row a less careful build would either wrongly include with all-zero/null behavioral fields, or drop without noticing.

## Findings worth carrying into the README

**Revenue trend, with a caveat that matters**: the data spans Dec 1, 2009 through **Dec 9, 2011 only** — December 2011 is a 9-day partial month, not a full one. The raw trend shows a -69.15% MoM drop in Dec 2011 and a -41.93% YoY drop — both are real arithmetic on the data, but reporting them as "revenue collapsed" without the partial-month caveat would be a fabricated finding. Any dashboard or narrative using this trend must either exclude Dec 2011 or annotate it as partial.

**Pareto concentration**: 1,041 of 4,907 products (21.2% of the catalog) generate 80% of product revenue — a real, checkable 80/20-adjacent concentration, not asserted.

**RFM baseline distribution** (identified customers, n=5,876): Mid-Tier 2,289 (39.0%), Lost/Low Value 1,539 (26.2%), Champions 1,340 (22.8%), New/Promising 438 (7.5%), At-Risk High Value 270 (4.6%). This is the baseline Phase 4 will argue against — specifically the "At-Risk High Value" and "Champions" buckets are where a deeper model should disagree with RFM on a few named customers.

**Revenue reconciliation**: `customer_360.net_revenue` summed across all customers vs. `fact_order_line.line_revenue` summed directly differ by $0.02 on $18.94M — expected per-row rounding drift (each customer's revenue is `ROUND(...,2)` before summing), not a data integrity issue. Documented with an explicit tolerance in the validation script rather than either ignored or wrongly flagged as an error.
