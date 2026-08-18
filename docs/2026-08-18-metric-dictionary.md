# Metric Dictionary

Every metric used across the project, its formula, and whether it's a direct measurement, a computed aggregate, or a synthetic/derived construct. Anything not marked "real, source data" involved a judgment call — see the referenced doc for the reasoning.

## Customer 360 (`customer_360` / `sql/01_customer_360.sql`)

| Metric | Formula | Type |
|---|---|---|
| `recency_days` | days between dataset's max date and customer's last order | Real, computed |
| `tenure_days` | days between customer's first and last order | Real, computed |
| `avg_days_between_orders` | mean gap between consecutive distinct purchase dates (`LAG` window function) | Real, computed |
| `net_revenue` | sum of all line revenue (purchases positive, returns negative) | Real, computed |
| `order_return_rate` | return orders ÷ (purchase orders + return orders) | Real, computed |
| `revenue_return_rate` | returned revenue ÷ gross revenue | Real, computed |
| `discount_amount` | sum of `fact_order_charge` where `charge_type='discount'` | Real, but **scoped** — see below |
| `postage_amount` | sum of `fact_order_charge` where `charge_type='postage'` | Real, source data |

**Discount scope caveat**: 172 of 177 discount (`StockCode D`) rows sit on cancellation invoices, not completed sales. `discount_amount` measures discounting associated with the cancellation workflow, not general promotional discounting. Full detail: `docs/2026-08-18-phase4-centerpiece-finding.md`.

## RFM baseline (`rfm_baseline` / `sql/02_rfm_baseline.sql`)
Classic `NTILE(5)` quintile scoring on recency, frequency (`n_purchase_orders`), monetary (`net_revenue`). Real, computed — but a **deliberately naive baseline**, kept unchanged specifically to show what it misses (see Phase 4 doc's "what RFM missed" table). Not the project's recommended segmentation.

## Lifecycle segment (`lifecycle_segments` / `sql/07_lifecycle_segmentation.sql`)
`ratio_recency_to_avg_gap = recency_days / avg_days_between_orders`. Personalized threshold (k=2.0 for At-Risk, tested against three candidate values — see `docs/2026-08-18-phase3-lifecycle-thresholds.md`), not an asserted round number. One-time purchasers use a population-calibrated cutoff (141 days, the 75th percentile of first-to-second-order gaps among repeat customers) instead, since they have no personal cadence.

## Product category (`dim_product_category.derived_category_synthetic`)
**Fully synthetic.** Rule-based keyword match against product Description text — no category field exists in the source data. Covers 69.29% of revenue; the rest is "Other / Uncategorized," kept as its own stratum rather than dropped. Full rule list and coverage report: `docs/2026-08-18-phase4-centerpiece-finding.md`.

## Peer-adjusted return percentile (`nba_recommendations.peer_return_percentile`)
Percentile rank of `revenue_return_rate` within a customer's own order-frequency quartile (F1-F4), not against the full population. Built this way specifically because Phase 4 proved raw return rate isn't a reliable signal once volume is accounted for — using the raw number in the NBA engine would have repeated the exact mistake that phase disproved.

## Value tier (`nba_recommendations.value_tier`)
Terciles of `net_revenue` among identified customers, computed from the actual distribution at build time: Low < $443.69, Mid $443.69–$1,524.14, High ≥ $1,524.14. Recomputed automatically if the underlying data changes — not hardcoded thresholds.

## ML repeat-purchase probability (`ml_repeat_purchase_scores.ml_repeat_purchase_probability`)
Logistic regression output — probability of placing ≥1 non-return order in the 90 days following a fixed cutoff (2011-09-10), trained only on features computable as of that cutoff. **A prioritization signal, not a segment label** — see `docs/2026-08-18-phase6-ml-go-nogo.md` for why it's scoped this way (it improves on the rule engine's ranking, but the rule engine still determines the recommended action).

## NBA action (`nba_recommendations.action`)
Output of a 10-rule priority-ordered tree (first match wins), each with an `evidence` field (the specific values that triggered it) and a `counterfactual` field (which rule would have fired if the deciding input crossed its threshold). Full rule table: `docs/2026-08-18-phase5-nba-engine.md`.
