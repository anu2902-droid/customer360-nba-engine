"""
Phase 7 — Consolidated Tableau extract.

One flat, customer-grain CSV joining every customer-level output built so
far (customer_360, RFM baseline, lifecycle segment, NBA recommendation,
category mix, ML score) so Tableau only needs a single data source for
every customer-level view. Time-series and product-level CSVs stay
separate (different grain — joining them in here would fan out rows).
"""
import pandas as pd

RESULTS_DIR = "/home/claude/customer360/results"

c360 = pd.read_csv(f"{RESULTS_DIR}/customer_360.csv")
rfm = pd.read_csv(f"{RESULTS_DIR}/rfm_baseline.csv")[
    ["customer_key", "r_score", "f_score", "m_score", "rfm_total", "rfm_segment_code", "rfm_label"]
]
lifecycle = pd.read_csv(f"{RESULTS_DIR}/lifecycle_segments.csv")[
    ["customer_key", "ratio_recency_to_avg_gap", "lifecycle_segment"]
]
nba = pd.read_csv(f"{RESULTS_DIR}/nba_recommendations.csv")[
    ["customer_key", "value_tier", "peer_return_percentile", "dominant_category",
     "rule_id", "rule_name", "action", "evidence", "counterfactual"]
]
cat_mix = pd.read_csv(f"{RESULTS_DIR}/customer_category_mix.csv")[
    ["customer_key", "dominant_category_share"]
]
ml = pd.read_csv(f"{RESULTS_DIR}/ml_repeat_purchase_scores.csv")[
    ["customer_key", "ml_repeat_purchase_probability"]
]

master = (
    c360
    .merge(rfm, on="customer_key", how="left")
    .merge(lifecycle, on="customer_key", how="left")
    .merge(nba, on="customer_key", how="left")
    .merge(cat_mix, on="customer_key", how="left")
    .merge(ml, on="customer_key", how="left")
)

print(f"Master extract: {len(master):,} rows (should equal customer_360's {len(c360):,})")
assert len(master) == len(c360), "Row count changed during join — a merge fanned out"

master.to_csv(f"{RESULTS_DIR}/tableau_customer_master.csv", index=False)
print(f"Columns: {len(master.columns)}")
print(master.dtypes.to_string())
