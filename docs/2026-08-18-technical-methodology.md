# Technical Methodology

This is the engineering-audience entry point — what a technical reviewer or interviewer would want to check first. `README.md` is the business-facing version; the phase docs linked from it are the full depth on any one piece.

## Environment
Python 3.11, SQLite 3.45.1. Dependencies: `pandas`, `openpyxl`, `pyarrow` (parquet caching between phases), `scipy` (hypothesis testing), `scikit-learn` (logistic regression). No ORM, no web framework, no orchestration tool — a sequence of numbered scripts (`notebooks/phase*.py`) run in order, each reading/writing SQLite and CSV. Chosen deliberately over a heavier stack (Airflow, dbt, etc.) — the pipeline runs in minutes on a laptop-scale dataset, and introducing an orchestrator would add operational surface area with no corresponding benefit at this scale.

## Testing and validation approach
Every phase script ends with explicit checks, not just "ran without an exception":
- **Row-count reconciliation**: `customer_360` row count checked against `dim_customer`; every mismatch investigated and explained (1 postage-only customer, 23 returns-only customers), never silently accepted.
- **Revenue reconciliation**: aggregated table totals checked against fact-table totals, with an explicit, justified tolerance for floating-point rounding rather than either an exact-match assertion (would false-positive) or no check at all (would miss real drift).
- **Foreign-key orphan checks**: every fact table's foreign keys checked against their dimension tables after each build.
- **Segment coverage**: every classification (lifecycle segment, NBA action) checked for unclassified rows (`NULL` / catch-all) after each build — this caught a real bug (23 customers with no matching CASE branch, `docs/2026-08-18-phase3-lifecycle-thresholds.md`).

Two real defects were caught this way, not found by chance:
1. A `GROUP BY`/`ORDER BY` column-name collision (an output alias named `month` shadowed by `dim_date`'s real `month` column) that silently collapsed 25 calendar months into 12 — caught because the monthly trend query's row count didn't match the expected 25 (`docs/2026-08-18-phase2-customer360-and-sql-layer.md`).
2. A duplicate-detection pass that conflated cross-sheet and within-sheet duplicates into one bucket because it didn't check which sheet(s) a content-identical row group spanned — caught by comparing the pipeline's output against an independently-computed Phase 0 estimate and finding they didn't match (`docs/phase1_output.txt`).

## Reproducibility
`data/customer360.db` and `data/combined_raw.parquet` are gitignored (301MB and regenerable in under two minutes from the source `.xlsx`) — not committed, per standard practice for large binary build artifacts. Every meaningful analytical output is exported to `results/*.csv` (small, git-friendly, human-inspectable) so the repo is useful without requiring a rebuild. Running `notebooks/phase1_build_pipeline.py` through `phase6_ml_go_nogo_test.py` in order reproduces every number in this README from the raw source file — no manual steps, no notebook cells run out of order. `dashboard/prep_data.py` and `prep_scatter.py` then build the HTML dashboard from `results/*.csv`.

## Statistical methodology (Phase 4 centerpiece finding)
Spearman correlation (not Pearson) throughout, since `net_revenue` is heavily right-skewed (mean $2,797 vs. median $840 across identified customers — a >3x gap). Mann-Whitney U used for the pooled quartile comparison rather than a t-test, for the same reason. The confound-testing structure follows the classic Simpson's-paradox check pattern from the `data:statistical-analysis` methodology: test the hypothesized confound (category) by stratifying and checking whether the pooled relationship survives within each stratum; when it did, test the next candidate (order frequency) the same way. Both the rejected hypothesis and the confirmed one are reported, not just the one that worked — a negative result (category doesn't explain it) is treated as a real finding, not a dead end to hide.

## ML methodology (Phase 6)
Deliberately a single train/test split (70/30, stratified), not k-fold cross-validation — appropriate for a go/no-go comparison against two simple baselines, not for a model being tuned toward a deployment target. Feature engineering strictly respects a temporal cutoff (T = 2011-09-10): every feature is recomputed from only pre-cutoff transactions in a dedicated feature-as-of-date pipeline, not read from the final `customer_360` table, which is computed as of the dataset's actual end date and would leak post-cutoff information into the model. This separation (a distinct as-of-cutoff aggregation in `phase6_ml_go_nogo_test.py`, rather than reusing `customer_360`) is the single most important correctness property of the test.

## Known engineering debt (disclosed, not hidden)
- Coefficient magnitudes in the Phase 6 logistic regression are not on a standardized scale — sign is reliable, magnitude comparison across features isn't, and the doc says so rather than implying otherwise.
- The product-category keyword rules (`notebooks/phase4a_product_category.py`) are intentionally coarse (single-keyword, priority-ordered match) — good enough to test one confound, not a claim of a precise product taxonomy.
- No automated test suite (pytest, etc.) — validation lives inline in each phase script as assertions and printed checks. Reasonable at this project's scale (a sequence of ETL/analysis scripts run in order, not a long-lived service); would be worth adding if this pipeline needed to run unattended on a schedule against changing data.
