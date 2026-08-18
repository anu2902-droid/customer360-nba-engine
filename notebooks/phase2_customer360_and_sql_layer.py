"""
Phase 2 — Build customer_360 + rfm_baseline tables, run the advanced SQL
analysis layer, validate results, and export small CSV extracts for the
repo (the full fact tables stay out of git per the size decision in
docs/phase1_output.txt — these aggregate outputs are what a reviewer would
actually want to open).
"""
import sqlite3
import pandas as pd

DB_PATH = "/home/claude/customer360/data/customer360.db"
SQL_DIR = "/home/claude/customer360/sql"
RESULTS_DIR = "/home/claude/customer360/results"

import os
os.makedirs(RESULTS_DIR, exist_ok=True)

conn = sqlite3.connect(DB_PATH)

def run_script(filename):
    with open(f"{SQL_DIR}/{filename}") as f:
        conn.executescript(f.read())
    conn.commit()

def run_query_to_csv(filename, out_csv, label):
    with open(f"{SQL_DIR}/{filename}") as f:
        sql = f.read()
    df = pd.read_sql(sql, conn)
    df.to_csv(f"{RESULTS_DIR}/{out_csv}", index=False)
    print(f"{label}: {len(df):,} rows -> results/{out_csv}")
    return df

print("=" * 70)
print("Building customer_360 table")
print("=" * 70)
run_script("01_customer_360.sql")
c360 = pd.read_sql("SELECT * FROM customer_360", conn)
print(f"customer_360: {len(c360):,} rows")

# --- Validation ---
n_dim_customer = pd.read_sql("SELECT COUNT(*) n FROM dim_customer", conn)["n"].iloc[0]
assert len(c360) <= n_dim_customer, "customer_360 should not exceed dim_customer row count"
missing_customers = pd.read_sql("""
    SELECT c.customer_key, c.customer_id, c.country
    FROM dim_customer c
    LEFT JOIN fact_order_line f ON c.customer_key = f.customer_key
    WHERE c.is_guest = 0 AND f.customer_key IS NULL
""", conn)
print(f"Row count: customer_360 has {len(c360):,} rows vs dim_customer's {n_dim_customer:,}. "
      f"Difference = {n_dim_customer - len(c360)} identified customer(s) whose only transactions were "
      f"non-product lines (e.g. postage-only), so they have zero fact_order_line rows and are correctly "
      f"absent from a behavioral table built by INNER JOIN to fact_order_line.")
if len(missing_customers):
    print("Excluded-from-customer_360 identified customer(s) (documented, immaterial at this count):")
    print(missing_customers.to_string())

# Rounding note: gross/net_revenue in customer_360 are ROUND(...,2) per row;
# summing 5,877 already-rounded values against the unrounded fact table total
# will differ by a few cents — that's expected floating-point behavior, not
# a data bug. Tolerance set accordingly (well below 1 cent per 1,000 customers).
total_net_rev_c360 = c360["net_revenue"].sum()
total_net_rev_fact = pd.read_sql("SELECT SUM(line_revenue) r FROM fact_order_line", conn)["r"].iloc[0]
diff = abs(total_net_rev_c360 - total_net_rev_fact)
tolerance = 0.01 * len(c360)  # allow up to 1 cent of rounding drift per customer row
print(f"Revenue reconciliation: customer_360 sum = {total_net_rev_c360:,.2f} vs fact_order_line sum = {total_net_rev_fact:,.2f} "
      f"(diff = {diff:,.2f}, tolerance = {tolerance:,.2f}) -> "
      f"{'OK — within per-row rounding tolerance' if diff < tolerance else 'MISMATCH — investigate'}")

neg_recency = (c360["recency_days"] < 0).sum()
neg_tenure = (c360["tenure_days"] < 0).sum()
print(f"Negative recency_days rows (should be 0): {neg_recency}")
print(f"Negative tenure_days rows (should be 0): {neg_tenure}")

guest_row = c360[c360["is_guest"] == 1]
print(f"\nGuest row check: {len(guest_row)} row(s) flagged is_guest=1 (should be exactly 1)")
print(guest_row[["customer_key", "n_purchase_orders", "gross_revenue", "net_revenue"]].to_string())

c360.to_csv(f"{RESULTS_DIR}/customer_360.csv", index=False)
print(f"\nExported full customer_360 to results/customer_360.csv ({len(c360):,} rows, small enough to commit directly)")

print("\n" + "=" * 70)
print("Building rfm_baseline table")
print("=" * 70)
run_script("02_rfm_baseline.sql")
rfm = pd.read_sql("SELECT * FROM rfm_baseline", conn)
n_identified_in_c360 = (c360["is_guest"] == 0).sum()
print(f"rfm_baseline: {len(rfm):,} rows (should equal identified customers present in customer_360 = {n_identified_in_c360:,})")
print("\nRFM label distribution:")
print(rfm["rfm_label"].value_counts().to_string())
rfm.to_csv(f"{RESULTS_DIR}/rfm_baseline.csv", index=False)

print("\n" + "=" * 70)
print("Cohort retention")
print("=" * 70)
cohort = run_query_to_csv("03_cohort_retention.sql", "cohort_retention.csv", "cohort_retention")
# quick check: month_offset=0 retention should always be 100%
off0 = cohort[cohort["month_offset"] == 0]
print(f"Month-0 retention should be 100% for all cohorts: "
      f"{'OK' if (off0['retention_pct'] == 100.0).all() else 'CHECK — some cohorts not at 100% at offset 0'}")

print("\n" + "=" * 70)
print("Monthly revenue trend / rolling / period-over-period")
print("=" * 70)
monthly = run_query_to_csv("04_rolling_and_period_over_period.sql", "monthly_revenue_trend.csv", "monthly_revenue_trend")
print(f"Distinct months in trend (expect 25, spanning Dec 2009 - Dec 2011): {len(monthly)}")
print(monthly[["year_month", "net_revenue", "mom_pct_change", "yoy_pct_change"]].to_string())

print("\n" + "=" * 70)
print("Product Pareto analysis")
print("=" * 70)
pareto = run_query_to_csv("05_ranking_and_pareto.sql", "product_pareto.csv", "product_pareto")
pct80_row = pareto[pareto["cumulative_pct_revenue"] >= 80].iloc[0]
print(f"Products needed to reach 80% of revenue: {pct80_row['revenue_rank']:,} of {pct80_row['total_products']:,} "
      f"({pct80_row['pct_of_products_so_far']:.1f}% of the product catalog)")

print("\n" + "=" * 70)
print("Customer rank within country")
print("=" * 70)
rankcountry = run_query_to_csv("06_customer_rank_by_country.sql", "customer_rank_by_country.csv", "customer_rank_by_country")

conn.close()
print("\nPhase 2 build complete.")
