"""
Derived export for the dashboard's centerpiece-finding visual only.
Reads the already-validated results/customer_category_mix.csv (the exact
population phase4b_return_value_analysis.py tested: identified customers,
>=1 purchase order, category mix known) and reproduces its freq_quartile /
return-rate-quartile binning logic exactly, to compute indexed median
net revenue per return-rate quartile within: Pooled, and each frequency
quartile (F1-F4). Does not modify or re-run phase4b; cross-validates
against its already-saved output before writing anything.
"""
import pandas as pd, numpy as np, json

RES = '/home/claude/customer360/results'

df = pd.read_csv(f'{RES}/customer_category_mix.csv')
print("Loaded customer_category_mix.csv:", len(df), "rows")

# Reproduce phase4b's exact binning
df["freq_quartile"] = pd.qcut(df["n_purchase_orders"].rank(method="first"), 4,
                               labels=["F1 (fewest orders)", "F2", "F3", "F4 (most orders)"])

def rrq_medians(sub):
    sub = sub.copy()
    sub["rrq"] = pd.qcut(sub["revenue_return_rate"].rank(method="first"), 4, labels=[1,2,3,4])
    return sub.groupby("rrq", observed=True)["net_revenue"].median()

# ---- cross-validate against phase4b's saved output ----
freq_saved = pd.read_csv(f'{RES}/return_rate_vs_value_by_order_frequency.csv')
mismatches = []
for fq, sub in df.groupby("freq_quartile", observed=True):
    med = rrq_medians(sub)
    saved = freq_saved[freq_saved['freq_quartile'] == fq].iloc[0]
    if abs(med.get(1, np.nan) - saved['median_net_revenue_Q1_lowest_returns']) > 0.5:
        mismatches.append((fq, 'Q1', med.get(1), saved['median_net_revenue_Q1_lowest_returns']))
    if abs(med.get(4, np.nan) - saved['median_net_revenue_Q4_highest_returns']) > 0.5:
        mismatches.append((fq, 'Q4', med.get(4), saved['median_net_revenue_Q4_highest_returns']))

pooled_med = rrq_medians(df)
print("Pooled Q1 median:", round(pooled_med.get(1),2), "(doc says 501)")
print("Pooled Q4 median:", round(pooled_med.get(4),2), "(doc says 1352)")
if abs(pooled_med.get(1) - 501) > 1 or abs(pooled_med.get(4) - 1352) > 1:
    mismatches.append(('pooled', 'Q1/Q4', pooled_med.get(1), pooled_med.get(4)))

if mismatches:
    print("MISMATCHES FOUND:", mismatches)
    raise SystemExit("Cross-validation failed — not writing output")
print("Cross-validation OK: recomputed medians match phase4b's saved output.")

# ---- build indexed panels: Pooled + F1..F4 ----
groups = [("Pooled (all customers)", df)] + [
    (fq, sub) for fq, sub in df.groupby("freq_quartile", observed=True)
]

panels = []
for name, sub in groups:
    med = rrq_medians(sub)
    base = med.get(1)
    row = {
        "group": str(name),
        "n": int(len(sub)),
        "bins": [
            {"q": "Q1", "median_revenue": round(float(med.get(1)), 2), "index": 100.0},
            {"q": "Q2", "median_revenue": round(float(med.get(2)), 2), "index": round(float(med.get(2)) / base * 100, 1)},
            {"q": "Q3", "median_revenue": round(float(med.get(3)), 2), "index": round(float(med.get(3)) / base * 100, 1)},
            {"q": "Q4", "median_revenue": round(float(med.get(4)), 2), "index": round(float(med.get(4)) / base * 100, 1)},
        ]
    }
    panels.append(row)

print(json.dumps(panels, indent=2))

with open('/home/claude/customer360/dashboard/scatter_panels.json', 'w') as f:
    json.dump(panels, f, separators=(',',':'))
print("\nWrote dashboard/scatter_panels.json")
