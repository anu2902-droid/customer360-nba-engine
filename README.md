# Customer 360 & Next-Best-Action Engine

A customer analytics project built on the [UCI Online Retail II](https://archive.ics.uci.edu/dataset/502) dataset (1.07M transactions, ~5,900 customers, Dec 2009–Dec 2011) — built to demonstrate tested, prescriptive customer analytics, not another RFM dashboard.

## The business problem

A retailer wants to know who to spend retention budget on and why. The common answer — RFM segmentation — tells you *who looks similar on paper*. It doesn't tell you whether two similarly-scored customers actually need the same treatment, and it doesn't test its own assumptions before acting on them. This project asks: what does a customer's data actually support, and where does a plausible-sounding assumption fail once you check it?

## Headline finding

The common assumption "high-return customers are low-value" doesn't hold on this dataset — even before controlling for anything, higher-return customers have *higher* net revenue (Spearman ρ=0.39). The specific hypothesis this project set out to test — that product category explains the pattern — was **rejected**: the relationship holds inside every product category tested. The real driver, found only by continuing to test after the first hypothesis failed, is **order frequency**: customers who transact more accumulate more of both revenue and returns, independent of whether returning is a good or bad signal. Once frequency-matched, the relationship collapses from ρ=0.39 to ρ=0.05–0.15 and reverses sign in two of four frequency bands.

Full writeup, including a concrete example of three customers RFM scores identically but a deeper model treats differently: [`docs/2026-08-18-phase4-centerpiece-finding.md`](docs/2026-08-18-phase4-centerpiece-finding.md).

## What this project demonstrates

- **Data modeling**: staging + curated star schema (SQLite), full audit trail, no silent row drops — [`docs/2026-08-18-data-dictionary-and-erd.md`](docs/2026-08-18-data-dictionary-and-erd.md)
- **Advanced SQL**: CTEs, window functions, cohort retention, rolling/period-over-period metrics, RFM, Pareto ranking — [`sql/`](sql/)
- **Tested, not asserted, analysis**: a lifecycle-threshold assumption tested against the real distribution and found wrong — [`docs/2026-08-18-phase3-lifecycle-thresholds.md`](docs/2026-08-18-phase3-lifecycle-thresholds.md) — and the centerpiece finding above
- **Transparent decisioning**: a rule-based Next-Best-Action engine where every recommendation carries evidence and a counterfactual, not a black-box score — [`docs/2026-08-18-phase5-nba-engine.md`](docs/2026-08-18-phase5-nba-engine.md)
- **ML used only where it earns its place**: an empirical go/no-go test, with an honest (mixed) result reported rather than a clean story manufactured after the fact — [`docs/2026-08-18-phase6-ml-go-nogo.md`](docs/2026-08-18-phase6-ml-go-nogo.md)
- **Engineering discipline**: two real bugs (a `GROUP BY` column collision, a flawed duplicate-detection pass) caught by validation checks built into the pipeline, not just "ran once and looked fine" — documented in `docs/phase1_output.txt` and `docs/2026-08-18-phase2-customer360-and-sql-layer.md`

## Business recommendations, traceable to the data

- **$2.2M in net revenue sits with 1,145 "At-Risk" customers** (personalized threshold: recency > 2x their own normal reorder gap) — 319 of them are also high-value, and get a distinct win-back recommendation from the NBA engine rather than being lumped with the rest.
- **1,196 customers show a return rate that's anomalous relative to peers with a similar order count** (top quartile within their frequency band) — a fit/quality outreach signal invisible to RFM, since return rate isn't one of its three inputs.
- **Guest checkout (22.77% of transactions, 13.68% of revenue, $2.57M net) is modeled as its own segment**, not discarded — it's real, disclosed revenue that a customer-ID-only view would silently drop from every report.

## Architecture

See [`docs/2026-08-18-architecture.md`](docs/2026-08-18-architecture.md) for the full diagram. Short version: raw `.xlsx` → profiled and flagged → SQLite staging table (full audit trail) → curated star schema → SQL analysis layer → lifecycle segmentation + centerpiece finding → NBA engine → ML prioritization layer → a self-contained HTML dashboard.

## Tech stack

SQLite, SQL (CTEs, window functions), Python (pandas, scipy, scikit-learn), and a self-contained interactive HTML/JS dashboard (Chart.js) — no BI tool license or server required to open it.

## Data & AI honesty — what's real vs. synthetic in this project

- **Returns**: real, from the source data (cancellation invoices).
- **Discounts**: real, but scoped — 172 of 177 discount line items sit on cancellation invoices, not completed sales. See the metric dictionary.
- **Product category**: fully synthetic (no category field exists in the source data), rule-based from product descriptions, covers 69.29% of revenue, disclosed everywhere it's used.
- **Support tickets, browsing/event data**: not built. The original project scope considered a synthetic support-ticket layer optional; it wasn't included, since a fabricated data source without a specific question it needed to answer would have added false-feeling depth rather than real depth.
- **No business-impact number in this repo was invented.** Every dollar figure traces to `results/*.csv`, computed by the scripts in `notebooks/`.

Full breakdown: [`docs/2026-08-18-metric-dictionary.md`](docs/2026-08-18-metric-dictionary.md).

## Limitations

Full list: [`docs/2026-08-18-limitations.md`](docs/2026-08-18-limitations.md). The two most important: the dataset's last month (Dec 2011) is a 9-day partial month and any trend touching it needs that caveat; and the guest segment is one synthetic entity representing 243K rows from unidentified shoppers, not an individual customer.

## How to run this project

Requires Python 3.11+, `pandas`, `openpyxl`, `pyarrow`, `scipy`, `scikit-learn`.

```bash
pip install pandas openpyxl pyarrow scipy scikit-learn

# 1. Download the source file from https://archive.ics.uci.edu/dataset/502
#    and place online_retail_II.xlsx under data/ (gitignored — not committed, ~45MB)

# 2. Run the pipeline in order
python3 notebooks/phase0_profiling.py
python3 notebooks/phase0b_overlap_detail.py
python3 notebooks/phase1_build_pipeline.py          # builds data/customer360.db
python3 notebooks/phase2_customer360_and_sql_layer.py
python3 notebooks/phase3_lifecycle_segmentation.py
python3 notebooks/phase4a_product_category.py
python3 notebooks/phase4b_return_value_analysis.py
python3 notebooks/phase5_nba_engine.py
python3 notebooks/phase6_ml_go_nogo_test.py

# 3. Build the dashboard (embeds results/*.csv as JSON into a single HTML file)
python3 dashboard/prep_scatter.py    # cross-validates against phase4b's saved output
python3 dashboard/prep_data.py       # writes dashboard/data.json
python3 dashboard/build.py           # merges data.json into template.html -> dashboard/dashboard.html
# then open dashboard/dashboard.html directly in a browser — no server needed
```

`data/customer360.db` and `data/combined_raw.parquet` are gitignored (see [`docs/phase1_output.txt`](docs/phase1_output.txt) for why — the full database is 301MB, too large to commit; every meaningful output is exported to `results/*.csv` instead, which are small and directly usable).

## Example questions this project can answer

- Which customers are at-risk of churning, and how much revenue is exposed? → `results/lifecycle_segments.csv` + `results/nba_recommendations.csv`, or the "Lifecycle segments" and "Customer explorer" sections of `dashboard/dashboard.html`
- Does a customer's return behavior actually predict their value? → `docs/2026-08-18-phase4-centerpiece-finding.md`
- What should we do about a specific customer, and why? → `results/nba_recommendations.csv` (`evidence` + `counterfactual` columns)
- Is a machine learning model worth building here? → `docs/2026-08-18-phase6-ml-go-nogo.md`

## Documentation index

| Doc | What it covers |
|---|---|
| [`docs/2026-08-14-phase0-data-profiling.md`](docs/2026-08-14-phase0-data-profiling.md) | Raw data quality findings and locked cleaning decisions |
| [`docs/2026-08-18-data-dictionary-and-erd.md`](docs/2026-08-18-data-dictionary-and-erd.md) | Schema, grain, ERD |
| [`docs/2026-08-18-phase2-customer360-and-sql-layer.md`](docs/2026-08-18-phase2-customer360-and-sql-layer.md) | Customer 360 table, SQL analysis layer, a caught SQL bug |
| [`docs/2026-08-18-phase3-lifecycle-thresholds.md`](docs/2026-08-18-phase3-lifecycle-thresholds.md) | Tested-and-rejected flat threshold, personalized alternative |
| [`docs/2026-08-18-phase4-centerpiece-finding.md`](docs/2026-08-18-phase4-centerpiece-finding.md) | The centerpiece finding |
| [`docs/2026-08-18-phase5-nba-engine.md`](docs/2026-08-18-phase5-nba-engine.md) | NBA rule tree |
| [`docs/2026-08-18-phase6-ml-go-nogo.md`](docs/2026-08-18-phase6-ml-go-nogo.md) | ML empirical test and honest result |
| [`docs/2026-08-18-architecture.md`](docs/2026-08-18-architecture.md) | Pipeline architecture diagram |
| [`docs/2026-08-18-metric-dictionary.md`](docs/2026-08-18-metric-dictionary.md) | Every metric, formula, real-vs-synthetic flag |
| [`docs/2026-08-18-limitations.md`](docs/2026-08-18-limitations.md) | Consolidated limitations |
| [`docs/2026-08-18-resume-and-linkedin.md`](docs/2026-08-18-resume-and-linkedin.md) | Resume bullets, LinkedIn description |
| [`dashboard/dashboard.html`](dashboard/dashboard.html) | The interactive dashboard — self-contained HTML/Chart.js, open directly in a browser |

## Future improvements

Not built, and disclosed as such rather than implied: browsing/event-level data (no source found that joins cleanly to this customer base); a fully productionized ML pipeline with cross-validation and hyperparameter search (Phase 6 deliberately stayed simple, since its purpose was a go/no-go test, not a model showcase); a synthetic support-ticket layer (considered, not built — see the data honesty section above).
