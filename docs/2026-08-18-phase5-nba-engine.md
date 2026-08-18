# Phase 5 — Next-Best-Action Engine

## Method (locked 2026-08-18)
Priority-ordered rule tree, 10 rules, evaluated top to bottom — first match wins, exactly one action per customer. Every recommendation carries three fields: **evidence** (the specific computed values that triggered it), **rule_name**, and **counterfactual** (which rule would have fired instead if the deciding input crossed its threshold).

## Why return-rate anomaly is peer-adjusted, not raw
Rule 4 uses `peer_return_percentile` — a customer's return rate ranked against other customers with a similar **order count** (same frequency quartile as Phase 4's `F1`-`F4` bands), not their raw return rate. Phase 4 showed directly that raw return rate is not a reliable signal once purchase volume is accounted for (pooled rho=0.39, collapses to 0.05–0.15 within frequency-matched peers). Using the raw number here would have rebuilt the exact confound Phase 4 spent two rounds of testing to identify and reject.

## Rule tree

| # | Condition | Action |
|---|---|---|
| 1 | `lifecycle_segment = Returns-Only` (no purchase in dataset) | No Action — Insufficient Purchase History |
| 2 | `is_guest = 1` | No Individual Action — Guest Segment (Aggregate Marketing Only) |
| 3 | At-Risk AND value tier = High | Win-Back Offer — High-Value At-Risk |
| 4 | `peer_return_percentile >= 75` (top quartile of same-order-count peers) | Fit/Quality Outreach — Anomalous Returns |
| 5 | At-Risk (remaining) | Re-engagement Nudge — Standard At-Risk |
| 6 | Cooling | Light-Touch Reminder — Approaching Normal Reorder Window |
| 7 | One-Time — Past Typical Repeat Window | Second-Purchase Incentive — Lapsed First-Time Buyer |
| 8 | New — Within Normal Repeat Window | Nurture — New Customer, On Track |
| 9 | Active AND value tier = High | Loyalty/Referral Ask — Healthy High-Value Active |
| 10 | Active (remaining) | Standard Retention — Healthy Active Customer |

Value tier: terciles of `net_revenue` among identified customers, computed from the actual distribution (Low < $443.69, Mid $443.69–$1,524.14, High ≥ $1,524.14) — not asserted round numbers.

## Validation
All 5,877 customers received exactly one action (0 unclassified). Action distribution is reasonably balanced (largest bucket: Fit/Quality Outreach at 1,196 customers / 20.4% — consistent with the top-quartile threshold used to define it, after the 319 highest-value at-risk customers were already pulled out by the earlier rule). No single rule dominates or is empty.

## Continuity check — the Phase 4 "what RFM missed" example now gets differentiated treatment
Customers 14598 and 13091 (RFM segment 421, identical R/F/M scores as 19 other customers) both correctly receive **Fit/Quality Outreach — Anomalous Returns** (99th and 100th percentile return rate vs. their order-count peers respectively) — the differentiated action RFM's three inputs cannot produce, since return rate isn't one of them. Customer 12522 (a "clean" peer in the same RFM segment, avg gap of only 12 days between orders) instead receives **Re-engagement Nudge — Standard At-Risk**, because their recency is 3.2x their own unusually fast 12-day cadence — a real risk signal despite the absolute gap being short, only visible because Phase 3's personalized threshold compares each customer to their own history rather than a population constant.

## Files
- `notebooks/phase5_nba_engine.py` — rule engine, evidence/counterfactual generation, validation
- `results/nba_recommendations.csv` — full output, one row per customer
