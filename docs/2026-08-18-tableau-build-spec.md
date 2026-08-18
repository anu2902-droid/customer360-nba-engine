# Tableau Build Spec

Tableau Desktop isn't available in the build environment this project was developed in — every layer under the dashboard (schema, Customer 360, SQL analysis, segmentation, NBA, ML) is built and validated; this spec is the mechanical translation into dashboard pages. Data sources are the CSVs in `results/`, sized for direct Tableau import (no live DB connection needed, though `data/customer360.db` also works as a source once rebuilt locally via `notebooks/phase1_build_pipeline.py`).

## Data sources to connect
- `results/tableau_customer_master.csv` — customer grain (5,877 rows), the primary source for every customer-level view
- `results/monthly_revenue_trend.csv` — time grain (25 months), for the executive trend page
- `results/product_pareto.csv` — product grain (4,907 rows), for product concentration
- `results/cohort_retention.csv` — cohort × month-offset grain, for the retention heatmap
- `results/return_rate_vs_value_by_category.csv` and `results/return_rate_vs_value_by_order_frequency.csv` — the centerpiece finding's supporting data

## Page 1 — Executive Overview
- KPI tiles: total net revenue, active customer count (`lifecycle_segment = Active`), guest revenue share, at-risk revenue exposure (sum of `net_revenue` where `lifecycle_segment = At-Risk`)
- Monthly revenue trend line with 3-month rolling average overlay (`monthly_revenue_trend.csv`) — **annotate December 2011 as partial (9 days of data)**, exclude or visually break it rather than let it read as a 69% collapse
- Lifecycle segment distribution (bar or donut) from `tableau_customer_master.csv`

## Page 2 — Segmentation: RFM vs. the Deeper Model
- Side-by-side: RFM label distribution vs. lifecycle segment distribution
- Scatter: `net_revenue` (log scale, it's heavily right-skewed) vs. `peer_return_percentile`, colored by `lifecycle_segment`, to make the "peer-adjusted return rate, not raw" point visually
- Table, filterable to `rfm_segment_code = 421`: the three named customers (12522, 14598, 13091) side by side with their `action` and `evidence` fields — this is the "what RFM missed" visual

## Page 3 — Centerpiece Finding: Return Rate vs. Value
- Bar chart: Spearman rho by category stratum (`return_rate_vs_value_by_category.csv`) vs. rho by frequency stratum (`return_rate_vs_value_by_order_frequency.csv`) — visually shows category holding steady (~0.2-0.45) while frequency collapses the relationship (~0.05-0.15)
- Annotate directly on the chart: "category tested and rejected as the confound; order frequency is the real driver"

## Page 4 — Next-Best-Action
- Action distribution (bar), from `tableau_customer_master.csv`'s `action` column
- Drill-down table: click an action bucket → see `evidence` and `counterfactual` text per customer (Tableau's native tooltip/detail-on-demand fits this without extra tooling)
- `ml_repeat_purchase_probability` as a secondary sort/color within each action bucket, framed explicitly as a prioritization layer, not a replacement for the action itself

## Page 5 — Product & Category
- Pareto chart (`product_pareto.csv`): cumulative revenue % vs. product rank, with a reference line at 80%
- Category revenue bar (`customer_category_mix.csv` aggregated), with "Other / Uncategorized" visually distinguished (different color/pattern) since it's 30.71% of revenue and shouldn't blend in as if it were a real category

## Filters (apply globally where relevant)
- `is_guest` toggle (default: include, since guest is a real 13.68%-of-revenue segment, not noise)
- `country` (Page 1, 5)
- `lifecycle_segment` and `action` (Page 4)

## What NOT to build
No chart without a decision-relevant question behind it, per the brief's own instruction — skip anything that would just be "another cut of the same numbers" (e.g., a country-by-country RFM breakdown wasn't built because it doesn't change any recommendation in this project's findings).
