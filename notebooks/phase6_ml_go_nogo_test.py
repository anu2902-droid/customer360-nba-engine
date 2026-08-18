"""
Phase 6 — ML go/no-go, decided empirically (locked 2026-08-18).

Question: does a simple, honestly-trained model rank customers by
repeat-purchase likelihood better than the rule-based NBA engine's
signals alone? If not, that's a real, tested conclusion — not an
assumption — that the rule engine already captures the available signal.

Design, to avoid the two classic pitfalls of churn/repeat-purchase
modeling on a fixed historical extract:
  1. Leakage: every feature is computed using ONLY transactions up to a
     cutoff date T. The label uses ONLY transactions in the 90 days AFTER
     T. No feature is allowed to see the future it's predicting.
  2. Definitional circularity: recency_days-as-of-T is a feature (it's a
     real behavioral signal), but the model is NOT told the Phase 3
     lifecycle_segment label itself, since that's derived from the same
     recency/gap logic being tested as a baseline — including it would
     let the model trivially reproduce the rule engine's own logic
     rather than test it.

Cutoff: T = 2011-09-10 (dataset's last date, 2011-12-09, minus exactly
90 days) — gives one full, untruncated 90-day observation window that
doesn't run into the partial-December-2011 issue documented in Phase 2.
"""
import sqlite3
import pandas as pd
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.metrics import roc_auc_score, precision_recall_curve
from scipy import stats

DB_PATH = "/home/claude/customer360/data/customer360.db"
RESULTS_DIR = "/home/claude/customer360/results"

CUTOFF = "2011-09-10"
WINDOW_END = "2011-12-09"

conn = sqlite3.connect(DB_PATH)

# ------------------------------------------------------------------
# Feature set: behavior as-of CUTOFF only
# ------------------------------------------------------------------
lines_before = pd.read_sql(f"""
    SELECT f.customer_key, c.is_guest, d.full_date, f.is_return, f.line_revenue, f.invoice_no
    FROM fact_order_line f
    JOIN dim_date d ON f.date_key = d.date_key
    JOIN dim_customer c ON f.customer_key = c.customer_key
    WHERE d.full_date <= '{CUTOFF}' AND c.is_guest = 0
""", conn)

agg = lines_before.groupby("customer_key").apply(lambda g: pd.Series({
    "n_purchase_orders": g.loc[g["is_return"] == 0, "invoice_no"].nunique(),
    "n_return_orders": g.loc[g["is_return"] == 1, "invoice_no"].nunique(),
    "gross_revenue": g.loc[g["is_return"] == 0, "line_revenue"].sum(),
    "net_revenue": g["line_revenue"].sum(),
    "returned_revenue": -g.loc[g["is_return"] == 1, "line_revenue"].sum(),
    "last_order_date": g["full_date"].max(),
    "first_order_date": g["full_date"].min(),
}), include_groups=False).reset_index()

agg["recency_days_at_cutoff"] = (pd.Timestamp(CUTOFF) - pd.to_datetime(agg["last_order_date"])).dt.days
agg["tenure_days_at_cutoff"] = (pd.to_datetime(agg["last_order_date"]) - pd.to_datetime(agg["first_order_date"])).dt.days
agg["revenue_return_rate_at_cutoff"] = agg["returned_revenue"] / agg["gross_revenue"].replace(0, np.nan)
agg["revenue_return_rate_at_cutoff"] = agg["revenue_return_rate_at_cutoff"].fillna(0)

# avg_days_between_orders as-of-cutoff
purchase_dates = lines_before[lines_before["is_return"] == 0][["customer_key", "full_date"]].drop_duplicates()
purchase_dates = purchase_dates.sort_values(["customer_key", "full_date"])
purchase_dates["prev_date"] = purchase_dates.groupby("customer_key")["full_date"].shift(1)
purchase_dates["gap"] = (pd.to_datetime(purchase_dates["full_date"]) - pd.to_datetime(purchase_dates["prev_date"])).dt.days
gap_agg = purchase_dates.groupby("customer_key")["gap"].mean().rename("avg_days_between_orders_at_cutoff").reset_index()

feat = agg.merge(gap_agg, on="customer_key", how="left")
# Peer-adjusted return percentile at cutoff (same method as Phase 5, recomputed at-cutoff)
feat["freq_quartile_at_cutoff"] = pd.qcut(feat["n_purchase_orders"].rank(method="first"), 4, labels=["F1", "F2", "F3", "F4"])
feat["peer_return_percentile_at_cutoff"] = feat.groupby("freq_quartile_at_cutoff", observed=True)["revenue_return_rate_at_cutoff"].rank(pct=True) * 100

# Only customers with an actual purchase before cutoff can be scored
feat = feat[feat["n_purchase_orders"] >= 1].copy()
print(f"Customers with purchase history before cutoff ({CUTOFF}): {len(feat):,}")

# ------------------------------------------------------------------
# Label: >=1 purchase order in (CUTOFF, WINDOW_END]
# ------------------------------------------------------------------
lines_after = pd.read_sql(f"""
    SELECT f.customer_key, COUNT(DISTINCT f.invoice_no) as future_orders
    FROM fact_order_line f
    JOIN dim_date d ON f.date_key = d.date_key
    JOIN dim_customer c ON f.customer_key = c.customer_key
    WHERE d.full_date > '{CUTOFF}' AND d.full_date <= '{WINDOW_END}'
      AND f.is_return = 0 AND c.is_guest = 0
    GROUP BY f.customer_key
""", conn)

feat = feat.merge(lines_after, on="customer_key", how="left")
feat["future_orders"] = feat["future_orders"].fillna(0)
feat["repeat_purchase_90d"] = (feat["future_orders"] > 0).astype(int)

print(f"Positive rate (repeat purchase within 90 days): {feat['repeat_purchase_90d'].mean():.3f}")

feature_cols = [
    "recency_days_at_cutoff", "tenure_days_at_cutoff", "n_purchase_orders",
    "n_return_orders", "net_revenue", "revenue_return_rate_at_cutoff",
    "avg_days_between_orders_at_cutoff", "peer_return_percentile_at_cutoff",
]
model_df = feat.dropna(subset=feature_cols).copy()
print(f"Rows with complete features (drops one-time-only customers with no defined avg gap): {len(model_df):,}")

X = model_df[feature_cols]
y = model_df["repeat_purchase_90d"]

X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.3, random_state=42, stratify=y)

model = LogisticRegression(max_iter=1000)
model.fit(X_train, y_train)
pred_proba = model.predict_proba(X_test)[:, 1]
model_auc = roc_auc_score(y_test, pred_proba)
print(f"\nLogistic regression AUC (held-out test set, n={len(X_test):,}): {model_auc:.4f}")

coef_df = pd.DataFrame({"feature": feature_cols, "coefficient": model.coef_[0]}).sort_values("coefficient")
print("\nCoefficients (standardized scale not applied — signs/relative magnitude still informative):")
print(coef_df.to_string())

# ------------------------------------------------------------------
# Baseline 1: rule-engine's own core signal alone — recency-to-cadence
# ratio (the same signal Phase 3's lifecycle segmentation is built on)
# ------------------------------------------------------------------
model_df["ratio_at_cutoff"] = model_df["recency_days_at_cutoff"] / model_df["avg_days_between_orders_at_cutoff"].replace(0, np.nan)
test_idx = X_test.index
baseline1_auc = roc_auc_score(y_test, -model_df.loc[test_idx, "ratio_at_cutoff"].fillna(model_df["ratio_at_cutoff"].median()))
print(f"\nBaseline — ranking by rule-engine's recency/cadence ratio alone: AUC = {baseline1_auc:.4f}")

# ------------------------------------------------------------------
# Baseline 2: raw recency_days alone (the naive, pre-Phase-3 approach)
# ------------------------------------------------------------------
baseline2_auc = roc_auc_score(y_test, -model_df.loc[test_idx, "recency_days_at_cutoff"])
print(f"Baseline — ranking by raw recency_days alone (naive/pre-Phase-3): AUC = {baseline2_auc:.4f}")

print(f"\n{'='*70}\nGO/NO-GO COMPARISON\n{'='*70}")
print(f"Logistic regression (multi-feature):          AUC = {model_auc:.4f}")
print(f"Rule engine's own signal (recency/cadence ratio): AUC = {baseline1_auc:.4f}")
print(f"Naive raw recency_days:                        AUC = {baseline2_auc:.4f}")
lift_vs_rule = model_auc - baseline1_auc
print(f"\nModel's lift over the rule engine's own signal: {lift_vs_rule:+.4f} AUC points")

results_summary = pd.DataFrame([
    {"method": "Logistic regression (7 features)", "auc": model_auc},
    {"method": "Rule engine signal (recency/cadence ratio)", "auc": baseline1_auc},
    {"method": "Naive raw recency_days", "auc": baseline2_auc},
])
results_summary.to_csv(f"{RESULTS_DIR}/ml_go_nogo_comparison.csv", index=False)
coef_df.to_csv(f"{RESULTS_DIR}/ml_model_coefficients.csv", index=False)

conn.close()
print("\nPhase 6 ML go/no-go test complete.")
