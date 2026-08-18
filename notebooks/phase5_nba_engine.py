"""
Phase 5 — Next-Best-Action engine.

Priority-ordered rule tree (decision locked 2026-08-18): rules evaluated
top to bottom, first match wins, exactly one action per customer. Every
recommendation carries: the evidence that triggered it, the rule name/id,
and a counterfactual — which rule would have fired if the single most
relevant input had crossed to the other side of its threshold.

Key design choice: return-rate anomaly is measured RELATIVE TO ORDER-
FREQUENCY PEERS, not as a raw number. This directly encodes the Phase 4
finding that raw return rate is not a reliable value/risk signal once
purchase volume is accounted for — using it raw here would repeat the
exact mistake Phase 4 spent two rounds of controls disproving.
"""
import sqlite3
import pandas as pd
import numpy as np

DB_PATH = "/home/claude/customer360/data/customer360.db"
RESULTS_DIR = "/home/claude/customer360/results"

conn = sqlite3.connect(DB_PATH)

c360 = pd.read_sql("SELECT * FROM customer_360", conn)
lifecycle = pd.read_sql("SELECT customer_key, lifecycle_segment, ratio_recency_to_avg_gap FROM lifecycle_segments", conn)
cat_mix = pd.read_csv(f"{RESULTS_DIR}/customer_category_mix.csv")[["customer_key", "dominant_category"]]

df = c360.merge(lifecycle, on="customer_key", how="left").merge(cat_mix, on="customer_key", how="left")
print(f"Base population: {len(df):,}")

# ------------------------------------------------------------------
# Peer grouping: order-frequency quartile (same method as Phase 4)
# ------------------------------------------------------------------
identified = df[df["is_guest"] == 0].copy()
identified["freq_quartile"] = pd.qcut(
    identified["n_purchase_orders"].rank(method="first"), 4,
    labels=["F1", "F2", "F3", "F4"]
)
# Peer-adjusted return-rate percentile: rank within frequency quartile, 0-100
identified["peer_return_percentile"] = identified.groupby("freq_quartile", observed=True)["revenue_return_rate"].rank(pct=True) * 100

# ------------------------------------------------------------------
# Value tier: terciles of net_revenue among identified customers
# (data-derived cutpoints, computed once, reused in the rule tree and
# documented in the output rather than re-derived silently downstream)
# ------------------------------------------------------------------
low_cut, high_cut = identified["net_revenue"].quantile([1/3, 2/3])
print(f"Value tier cutpoints (data-derived): Low < {low_cut:,.2f} | Mid {low_cut:,.2f}-{high_cut:,.2f} | High >= {high_cut:,.2f}")

def value_tier(rev):
    if rev >= high_cut:
        return "High"
    elif rev >= low_cut:
        return "Mid"
    return "Low"

identified["value_tier"] = identified["net_revenue"].apply(value_tier)

df = df.merge(
    identified[["customer_key", "freq_quartile", "peer_return_percentile", "value_tier"]],
    on="customer_key", how="left"
)

RETURN_ANOMALY_PCTL = 75  # peer-adjusted return rate percentile threshold

def apply_rules(row):
    """Returns (rule_id, rule_name, action, evidence, counterfactual)."""

    # Rule 1: no purchase visible in curated data
    if row["lifecycle_segment"] == "Returns-Only — No Purchase Visible in Dataset Window":
        return (1, "No Purchase History",
                "No Action — Insufficient Purchase History",
                f"Only curated activity is a return/cancellation; no purchase present in the dataset window.",
                "N/A — would require a visible purchase to evaluate any other rule.")

    # Rule 2: guest
    if row["is_guest"] == 1:
        return (2, "Guest Entity",
                "No Individual Action — Guest Segment (Aggregate Marketing Only)",
                f"Synthetic entity representing {row['n_purchase_orders']:,} orders from unidentified customers; not an individual to target.",
                "N/A — would require a persistent customer ID to score individually.")

    # Rule 3: At-Risk AND High-Value
    if row["lifecycle_segment"] == "At-Risk" and row["value_tier"] == "High":
        return (3, "High-Value At-Risk",
                "Win-Back Offer — High-Value At-Risk",
                f"Recency is {row['ratio_recency_to_avg_gap']:.1f}x their own normal reorder gap "
                f"(net revenue ${row['net_revenue']:,.2f}, top value tercile).",
                f"If value tier were Mid or Low instead of High, rule 5 (Re-engagement Nudge — Standard At-Risk) would fire instead.")

    # Rule 4: peer-adjusted return anomaly (cuts across remaining segments)
    if pd.notna(row["peer_return_percentile"]) and row["peer_return_percentile"] >= RETURN_ANOMALY_PCTL:
        return (4, "Anomalous Returns vs. Peers",
                "Fit/Quality Outreach — Anomalous Returns",
                f"Return rate is in the {row['peer_return_percentile']:.0f}th percentile among customers with a similar order "
                f"count ({row['freq_quartile']}, {int(row['n_purchase_orders'])} orders) — high relative to peers, not just high in absolute terms.",
                f"If peer_return_percentile were below {RETURN_ANOMALY_PCTL} instead of {row['peer_return_percentile']:.0f}, "
                f"this customer's lifecycle segment ({row['lifecycle_segment']}) would have determined the action instead.")

    # Rule 5: At-Risk (remaining)
    if row["lifecycle_segment"] == "At-Risk":
        return (5, "Standard At-Risk",
                "Re-engagement Nudge — Standard At-Risk",
                f"Recency is {row['ratio_recency_to_avg_gap']:.1f}x their own normal reorder gap of "
                f"{row['avg_days_between_orders']:.0f} days (value tier: {row['value_tier']}).",
                "If value tier were High, rule 3 (Win-Back Offer) would fire instead.")

    # Rule 6: Cooling
    if row["lifecycle_segment"] == "Cooling":
        return (6, "Cooling",
                "Light-Touch Reminder — Approaching Normal Reorder Window",
                f"Recency is {row['ratio_recency_to_avg_gap']:.1f}x their normal gap of {row['avg_days_between_orders']:.0f} days "
                f"(between 1.0x and 2.0x — moderately overdue, not yet at-risk).",
                "If the ratio exceeded 2.0, rule 5 or 3 (At-Risk track) would fire instead.")

    # Rule 7: One-time, past typical repeat window
    if row["lifecycle_segment"] == "One-Time — Past Typical Repeat Window":
        return (7, "Lapsed First-Time Buyer",
                "Second-Purchase Incentive — Lapsed First-Time Buyer",
                f"Single order, {row['recency_days']} days ago — past the 141-day window in which 75% of repeat "
                f"customers make their second purchase.",
                "If recency_days were <= 141, rule 8 (Nurture — New Customer) would fire instead.")

    # Rule 8: New, within normal window
    if row["lifecycle_segment"] == "New — Within Normal Repeat Window":
        return (8, "New Customer On Track",
                "Nurture — New Customer, On Track",
                f"Single order, {row['recency_days']} days ago — still within the normal 141-day repeat-purchase window.",
                "If recency_days exceeded 141, rule 7 (Second-Purchase Incentive) would fire instead.")

    # Rule 9: Active, high value
    if row["lifecycle_segment"] == "Active" and row["value_tier"] == "High":
        return (9, "Healthy High-Value Active",
                "Loyalty/Referral Ask — Healthy High-Value Active",
                f"Active (recency {row['ratio_recency_to_avg_gap']:.1f}x normal gap), net revenue ${row['net_revenue']:,.2f} "
                f"(top value tercile), return rate not anomalous vs. peers ({row['peer_return_percentile']:.0f}th percentile).",
                f"If value tier were Mid or Low, rule 10 (Standard Retention) would fire instead.")

    # Rule 10: Active, remaining — default/catch-all
    if row["lifecycle_segment"] == "Active":
        return (10, "Healthy Active (Standard)",
                "Standard Retention — Healthy Active Customer",
                f"Active (recency {row['ratio_recency_to_avg_gap']:.1f}x normal gap), value tier {row['value_tier']}, "
                f"return rate not anomalous vs. peers.",
                f"If value tier were High, rule 9 (Loyalty/Referral Ask) would fire instead.")

    return (99, "Unclassified", "REVIEW — No Rule Matched", "No rule condition matched this customer.", "N/A")


results = df.apply(apply_rules, axis=1, result_type="expand")
results.columns = ["rule_id", "rule_name", "action", "evidence", "counterfactual"]
nba = pd.concat([df[["customer_key", "customer_id", "is_guest", "lifecycle_segment",
                       "n_purchase_orders", "net_revenue", "value_tier",
                       "peer_return_percentile", "dominant_category"]], results], axis=1)

print(f"\nUnclassified (rule_id=99, should be 0): {(nba['rule_id']==99).sum()}")
print("\nAction distribution:")
print(nba["action"].value_counts().to_string())

nba.to_sql("nba_recommendations", conn, if_exists="replace", index=False)
nba.to_csv(f"{RESULTS_DIR}/nba_recommendations.csv", index=False)
print(f"\nExported {len(nba):,} rows to results/nba_recommendations.csv and nba_recommendations table")

conn.close()
