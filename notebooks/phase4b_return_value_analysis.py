"""
Phase 4b — Centerpiece finding: are high-return customers actually low-value,
or does that only look true until you control for category mix?

Method: Spearman correlation (revenue is heavily skewed — see distribution
below, so Pearson would be misleading) between return rate and net revenue,
computed (a) pooled across all identified customers, then (b) within each
dominant-product-category stratum. If the pooled relationship weakens,
disappears, or reverses within strata, that's a Simpson's-paradox-style
confound: category mix was driving the apparent relationship, not return
behavior itself.
"""
import sqlite3
import pandas as pd
import numpy as np
from scipy import stats

DB_PATH = "/home/claude/customer360/data/customer360.db"
RESULTS_DIR = "/home/claude/customer360/results"

conn = sqlite3.connect(DB_PATH)

# ------------------------------------------------------------------
# Customer-level category mix
# ------------------------------------------------------------------
cat_rev = pd.read_sql("""
    SELECT f.customer_key, dpc.derived_category_synthetic AS category, SUM(f.line_revenue) AS revenue
    FROM fact_order_line f
    JOIN dim_product_category dpc ON f.stock_code = dpc.stock_code
    JOIN dim_customer c ON f.customer_key = c.customer_key
    WHERE f.is_return = 0 AND c.is_guest = 0
    GROUP BY f.customer_key, category
""", conn)

pivot = cat_rev.pivot_table(index="customer_key", columns="category", values="revenue", fill_value=0)
totals = pivot.sum(axis=1)
dominant_category = pivot.idxmax(axis=1)
dominant_share = (pivot.max(axis=1) / totals).rename("dominant_category_share")
cat_mix = pd.DataFrame({"dominant_category": dominant_category}).join(dominant_share)
cat_mix = cat_mix.reset_index()

print(f"Customers with category mix computed: {len(cat_mix):,}")
print("\nDominant category distribution:")
print(cat_mix["dominant_category"].value_counts().to_string())

# ------------------------------------------------------------------
# Join to customer_360
# ------------------------------------------------------------------
c360 = pd.read_sql("SELECT * FROM customer_360 WHERE is_guest = 0 AND n_purchase_orders >= 1", conn)
df = c360.merge(cat_mix, on="customer_key", how="inner")
print(f"\nAnalysis population (identified, >=1 purchase order, category mix known): {len(df):,}")

# revenue_return_rate: NaN when gross_revenue = 0 (shouldn't happen given
# n_purchase_orders>=1, but guard anyway)
df["revenue_return_rate"] = df["revenue_return_rate"].fillna(0)

print("\nnet_revenue distribution (mean vs median shows the skew):")
print(df["net_revenue"].describe(percentiles=[.25, .5, .75, .9, .95, .99]).to_string())

# ------------------------------------------------------------------
# POOLED test
# ------------------------------------------------------------------
print("\n" + "=" * 70)
print("POOLED (unconditional) relationship")
print("=" * 70)
rho, p = stats.spearmanr(df["revenue_return_rate"], df["net_revenue"])
print(f"Spearman correlation, return rate vs net revenue (n={len(df):,}): rho={rho:.4f}, p={p:.2e}")

df["return_rate_quartile"] = pd.qcut(df["revenue_return_rate"].rank(method="first"), 4,
                                       labels=["Q1 (lowest return rate)", "Q2", "Q3", "Q4 (highest return rate)"])
pooled_summary = df.groupby("return_rate_quartile", observed=True)["net_revenue"].agg(
    median_net_revenue="median", mean_net_revenue="mean", n="count"
)
print("\nMedian/mean net revenue by return-rate quartile (pooled, no category control):")
print(pooled_summary.to_string())

q1 = df[df["return_rate_quartile"] == "Q1 (lowest return rate)"]["net_revenue"]
q4 = df[df["return_rate_quartile"] == "Q4 (highest return rate)"]["net_revenue"]
u_stat, u_p = stats.mannwhitneyu(q1, q4, alternative="two-sided")
print(f"\nMann-Whitney U test, Q1 vs Q4 net revenue: U={u_stat:.0f}, p={u_p:.2e}")
print(f"Q1 (lowest return rate) median net revenue: {q1.median():,.2f}")
print(f"Q4 (highest return rate) median net revenue: {q4.median():,.2f}")
print(f"Naive read: Q4 median is {'HIGHER' if q4.median() > q1.median() else 'LOWER'} than Q1 -> "
      f"{'this would support the low-value assumption' if q4.median() < q1.median() else 'this CONTRADICTS the low-value assumption even pooled'}")

# ------------------------------------------------------------------
# STRATIFIED by dominant category
# ------------------------------------------------------------------
print("\n" + "=" * 70)
print("STRATIFIED by dominant category (min 100 customers per stratum)")
print("=" * 70)
strata_results = []
for cat, sub in df.groupby("dominant_category"):
    if len(sub) < 100:
        continue
    if sub["revenue_return_rate"].nunique() < 4:
        continue
    rho_s, p_s = stats.spearmanr(sub["revenue_return_rate"], sub["net_revenue"])
    sub_q = sub.copy()
    sub_q["rrq"] = pd.qcut(sub_q["revenue_return_rate"].rank(method="first"), 4, labels=[1, 2, 3, 4])
    med_by_q = sub_q.groupby("rrq", observed=True)["net_revenue"].median()
    strata_results.append({
        "dominant_category": cat,
        "n": len(sub),
        "spearman_rho": round(rho_s, 4),
        "p_value": p_s,
        "median_net_revenue_Q1_lowest_returns": med_by_q.get(1, np.nan),
        "median_net_revenue_Q4_highest_returns": med_by_q.get(4, np.nan),
    })

strata_df = pd.DataFrame(strata_results).sort_values("n", ascending=False)
strata_df["q4_higher_than_q1"] = strata_df["median_net_revenue_Q4_highest_returns"] > strata_df["median_net_revenue_Q1_lowest_returns"]
print(strata_df.to_string())

strata_df.to_csv(f"{RESULTS_DIR}/return_rate_vs_value_by_category.csv", index=False)
df.to_csv(f"{RESULTS_DIR}/customer_category_mix.csv", index=False)

# ------------------------------------------------------------------
# STRATIFIED by order-frequency quartile — the control that actually mattered
# ------------------------------------------------------------------
print("\n" + "=" * 70)
print("STRATIFIED by order-frequency quartile (the real confound)")
print("=" * 70)
print(f"Correlation, n_purchase_orders vs net_revenue: rho={stats.spearmanr(df['n_purchase_orders'], df['net_revenue'])[0]:.4f}")
print(f"Correlation, n_purchase_orders vs revenue_return_rate: rho={stats.spearmanr(df['n_purchase_orders'], df['revenue_return_rate'])[0]:.4f}")

df["freq_quartile"] = pd.qcut(df["n_purchase_orders"].rank(method="first"), 4,
                                labels=["F1 (fewest orders)", "F2", "F3", "F4 (most orders)"])
freq_results = []
for fq, sub in df.groupby("freq_quartile", observed=True):
    if sub["revenue_return_rate"].nunique() < 4:
        continue
    rho_f, p_f = stats.spearmanr(sub["revenue_return_rate"], sub["net_revenue"])
    sub2 = sub.copy()
    sub2["rrq"] = pd.qcut(sub2["revenue_return_rate"].rank(method="first"), 4, labels=[1, 2, 3, 4])
    med = sub2.groupby("rrq", observed=True)["net_revenue"].median()
    freq_results.append({
        "freq_quartile": fq,
        "n": len(sub),
        "order_count_range": f"{sub['n_purchase_orders'].min()}-{sub['n_purchase_orders'].max()}",
        "spearman_rho": round(rho_f, 4),
        "p_value": p_f,
        "median_net_revenue_Q1_lowest_returns": med.get(1, np.nan),
        "median_net_revenue_Q4_highest_returns": med.get(4, np.nan),
    })
freq_df = pd.DataFrame(freq_results)
freq_df["q4_higher_than_q1"] = freq_df["median_net_revenue_Q4_highest_returns"] > freq_df["median_net_revenue_Q1_lowest_returns"]
print(freq_df.to_string())
freq_df.to_csv(f"{RESULTS_DIR}/return_rate_vs_value_by_order_frequency.csv", index=False)

conn.close()
print("\nPhase 4b analysis complete.")
