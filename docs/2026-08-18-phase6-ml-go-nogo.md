# Phase 6 — ML Go/No-Go, Decided Empirically

## Design
Question: does a model beat the rule engine's own signal at ranking who's likely to buy again? Not "can we build a model" — whether it earns its place.

- **Cutoff**: T = 2011-09-10 (dataset's last date, 2011-12-09, minus exactly 90 days — a full, untruncated window that avoids the partial-December-2011 issue from Phase 2).
- **Features**: recomputed from scratch using only transactions on or before T (recency, tenure, order/return counts, net revenue, return rate, avg days between orders, peer-adjusted return percentile — all "as of cutoff," not the final `customer_360` values, which would leak future information).
- **Label**: placed ≥1 non-return order in the 90 days after T.
- **Population**: 5,257 identified customers had purchase history before the cutoff; 3,614 had enough order history (≥2 purchases) to compute an average reorder gap and enter the model. Positive rate (repeat-purchased within 90 days): 43.5%.
- **Model**: logistic regression (deliberately simple — this is a go/no-go test, not a model-showcase; a more complex model would make the comparison harder to interpret, not more valid).
- **Split**: 70/30 train/test, stratified on the label.

## Result — not a clean yes, and the honest version matters more than a clean one would

| Method | AUC (held-out test, n=1,085) |
|---|---|
| Logistic regression (7 features) | **0.7619** |
| Naive raw `recency_days` alone | 0.7242 |
| Rule engine's own signal (recency ÷ personal cadence ratio) | **0.6438** |

**The rule engine's personalized ratio — the thing Phase 3 built specifically to fix a flat threshold's flaws — is a *worse* predictor of actual 90-day repeat purchase than just raw days-since-last-order.** That's a real tension worth stating plainly rather than smoothing over:

Phase 3's ratio was built to solve a **fairness/business-actionability problem**: a flat day-count threshold wrongly flags customers whose normal shopping rhythm is naturally slow as "at-risk" the moment they go quiet, even though a long gap is completely normal for them. That's still a valid, tested finding (median customer's own normal gap already exceeds 75 days) and a fine reason to personalize a segmentation *label*. But it is a different question from **"which single number best predicts whether someone buys again in the next 90 days"** — and for pure prediction, raw recency turns out to carry more signal than the ratio does, likely because dividing by a personal average gap (especially for customers with only 2-3 orders) introduces estimation noise that a fairness-motivated business rule can tolerate but a predictive score can't.

Both things are true at once: the ratio is the right choice for *deciding who to flag as at-risk without misclassifying naturally-infrequent shoppers*; raw recency is a better *raw predictor* of near-term repurchase. Conflating the two would have been the mistake.

**A second finding worth carrying forward**: return count and return rate point in opposite directions in the model. `n_return_orders` (raw count) has a small *positive* coefficient — consistent with Phase 4's volume story, more orders overall means more of everything, including returns. `revenue_return_rate_at_cutoff` has a clearly *negative* coefficient (-0.56, the largest-magnitude coefficient in the model) — once volume is accounted for, a customer whose returns eat a large share of their own spending is measurably less likely to buy again in the next 90 days. This is the predictive-modeling version of the Phase 4/5 finding: rate, not raw count, is the real signal, and it points toward risk, not value.

*(Coefficient magnitudes above are on the raw, unstandardized feature scale — directly comparable in sign, not in magnitude, since features range from 0-1 (return rate) to hundreds (days). Not standardized here since the sign comparison is what this test needed; flagged so it isn't over-read.)*

## Decision: conditional go
ML earns a place, but as a **complementary prioritization layer**, not a replacement for the rule engine. The rule engine still determines *which action* a customer gets (transparent, auditable, tied to the tested Phase 3/4 findings). The model's predicted probability (`results/ml_repeat_purchase_scores.csv`, 3,614 customers scored) can rank customers *within* an action bucket — e.g., inside "Win-Back Offer — High-Value At-Risk," spend outreach budget on the highest-predicted-probability customers first. Not built into a full production hybrid system here (would be over-engineering relative to what a go/no-go test calls for) — delivered as the scored output plus this honest writeup, ready to layer in if the Tableau dashboard or a future iteration wants a prioritization column.

## Files
- `notebooks/phase6_ml_go_nogo_test.py` — feature engineering, model, baselines, comparison
- `results/ml_go_nogo_comparison.csv` — the three-way AUC comparison
- `results/ml_model_coefficients.csv` — model coefficients
- `results/ml_repeat_purchase_scores.csv` — per-customer scored probabilities, usable as a prioritization layer
