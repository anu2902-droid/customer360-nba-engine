import pandas as pd, json, os

RES = '/home/claude/customer360/results'
OUT = '/home/claude/customer360/dashboard/data.json'

c360 = pd.read_csv(f'{RES}/customer_360.csv')
lc = pd.read_csv(f'{RES}/lifecycle_segments.csv')
nba = pd.read_csv(f'{RES}/nba_recommendations.csv')
monthly = pd.read_csv(f'{RES}/monthly_revenue_trend.csv')
freq = pd.read_csv(f'{RES}/return_rate_vs_value_by_order_frequency.csv')
cat = pd.read_csv(f'{RES}/return_rate_vs_value_by_category.csv')
mlcmp = pd.read_csv(f'{RES}/ml_go_nogo_comparison.csv')

# ---------- KPIs ----------
identified = c360[c360['is_guest']==0]
total_net_rev = round(c360['net_revenue'].sum(), 2)
n_identified = int(len(identified))
at_risk = lc[lc['lifecycle_segment']=='At-Risk']
at_risk_rev = round(c360[c360['customer_key'].isin(at_risk['customer_key'])]['net_revenue'].sum(), 2)
n_at_risk = int(len(at_risk))
n_anomalous = int((nba['rule_name']=='Anomalous Returns vs. Peers').sum())
auc_model = float(mlcmp.loc[mlcmp['method'].str.contains('Logistic'), 'auc'].iloc[0])
auc_rule = float(mlcmp.loc[mlcmp['method'].str.contains('Rule engine'), 'auc'].iloc[0])

kpis = {
    "total_net_revenue": total_net_rev,
    "n_customers": n_identified,
    "at_risk_revenue": at_risk_rev,
    "n_at_risk": n_at_risk,
    "n_anomalous_returns": n_anomalous,
    "auc_model": round(auc_model, 3),
    "auc_rule": round(auc_rule, 3),
}

# ---------- Monthly revenue trend ----------
monthly_out = []
for _, r in monthly.iterrows():
    monthly_out.append({
        "month": r['year_month'],
        "revenue": round(float(r['net_revenue']), 2),
        "rolling": round(float(r['rolling_3mo_avg_revenue']), 2) if pd.notna(r['rolling_3mo_avg_revenue']) else None,
        "orders": int(r['n_orders']),
        "partial": r['year_month'] == '2011-12'
    })

# ---------- Lifecycle segment summary (exclude guest, exclude returns-only? keep, exclude from chart maybe) ----------
lc_merged = lc.merge(c360[['customer_key','net_revenue']], on='customer_key', how='left')
lc_real = lc_merged[lc_merged['lifecycle_segment'] != 'Guest — Not Individually Segmented']
seg_summary = (lc_real.groupby('lifecycle_segment')
               .agg(n=('customer_key','count'), revenue=('net_revenue','sum'))
               .reset_index())
seg_order = ['Active','New — Within Normal Repeat Window','Cooling','At-Risk',
             'One-Time — Past Typical Repeat Window','Returns-Only — No Purchase Visible in Dataset Window']
seg_summary['lifecycle_segment'] = pd.Categorical(seg_summary['lifecycle_segment'], categories=seg_order, ordered=True)
seg_summary = seg_summary.sort_values('lifecycle_segment')
segments_out = [{"segment": r['lifecycle_segment'], "n": int(r['n']), "revenue": round(float(r['revenue']),2)}
                for _, r in seg_summary.iterrows()]

# ---------- Return-rate-vs-value: frequency quartile (the centerpiece) ----------
freq_out = []
for _, r in freq.iterrows():
    freq_out.append({
        "quartile": r['freq_quartile'],
        "range": r['order_count_range'],
        "n": int(r['n']),
        "rho": round(float(r['spearman_rho']), 3),
        "p": float(r['p_value']),
        "q1": round(float(r['median_net_revenue_Q1_lowest_returns']), 2),
        "q4": round(float(r['median_net_revenue_Q4_highest_returns']), 2),
        "q4_higher": bool(r['q4_higher_than_q1'])
    })

# ---------- Return-rate-vs-value: category strata (table, not chart) ----------
cat_out = []
for _, r in cat.iterrows():
    cat_out.append({
        "category": r['dominant_category'],
        "n": int(r['n']),
        "rho": round(float(r['spearman_rho']), 3),
        "q1": round(float(r['median_net_revenue_Q1_lowest_returns']), 2),
        "q4": round(float(r['median_net_revenue_Q4_highest_returns']), 2),
        "q4_higher": bool(r['q4_higher_than_q1'])
    })

# ---------- NBA rule/action summary ----------
nba_real = nba[nba['is_guest']==0]
rule_summary = (nba_real.groupby(['rule_name','action'])
                .agg(n=('customer_key','count'), revenue=('net_revenue','sum'))
                .reset_index()
                .sort_values('n', ascending=False))
nba_out = [{"rule": r['rule_name'], "action": r['action'], "n": int(r['n']), "revenue": round(float(r['revenue']),2)}
           for _, r in rule_summary.iterrows()]

# ---------- ML comparison ----------
ml_out = [{"method": r['method'], "auc": round(float(r['auc']), 3)} for _, r in mlcmp.iterrows()]

# ---------- Customer table (lean) + detail lookup ----------
tbl = nba_real.merge(c360[['customer_key','country']], on='customer_key', how='left')
lean_cols = ['customer_id','country','lifecycle_segment','value_tier','net_revenue','peer_return_percentile','rule_name']
lean = tbl[lean_cols].copy()
lean['customer_id'] = lean['customer_id'].astype(int)
lean['net_revenue'] = lean['net_revenue'].round(2)
lean['peer_return_percentile'] = lean['peer_return_percentile'].round(1)
lean['country'] = lean['country'].fillna('Unknown')
lean['value_tier'] = lean['value_tier'].fillna('Unscored')
customers_out = lean.to_dict(orient='records')

detail_out = {}
for _, r in tbl.iterrows():
    detail_out[str(int(r['customer_id']))] = {"e": r['evidence'], "c": r['counterfactual']}

countries = sorted(lean['country'].unique().tolist())
segments_list = seg_order
rules_list = rule_summary['rule_name'].tolist()

# ---------- Centerpiece small-multiples (cross-validated in prep_scatter.py) ----------
with open('/home/claude/customer360/dashboard/scatter_panels.json') as f:
    centerpiece_panels = json.load(f)

payload = {
    "kpis": kpis,
    "monthly": monthly_out,
    "centerpiece_panels": centerpiece_panels,
    "segments": segments_out,
    "segment_order": segments_list,
    "freq": freq_out,
    "category_strata": cat_out,
    "nba": nba_out,
    "ml": ml_out,
    "customers": customers_out,
    "detail": detail_out,
    "countries": countries,
    "rules_list": rules_list,
    "pooled_rho": 0.393,
}

def clean_nan(obj):
    """Recursively replace float NaN with None so output is strict JSON."""
    if isinstance(obj, float) and obj != obj:  # NaN check
        return None
    if isinstance(obj, dict):
        return {k: clean_nan(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [clean_nan(v) for v in obj]
    return obj

payload = clean_nan(payload)

with open(OUT, 'w') as f:
    json.dump(payload, f, separators=(',',':'), allow_nan=False)

print("Wrote", OUT, os.path.getsize(OUT), "bytes")
print("KPIs:", kpis)
print("Segments:", segments_out)
print("Freq:", freq_out)
