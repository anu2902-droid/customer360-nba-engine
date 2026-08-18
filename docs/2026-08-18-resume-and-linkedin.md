# Resume Bullets & LinkedIn Project Description

Every number below is traceable to a file in `results/` or `docs/` — no figure here was invented for the writeup. Pick/trim to fit space; these are written slightly long so you can cut rather than pad.

## Resume bullets (2-3, BA/DA framing)

**Option set A — data quality + SQL emphasis:**
- Built a relational data warehouse (SQLite, staging + curated star schema) from 1.07M raw e-commerce transactions, resolving 5 distinct data-quality issues via SQL/Python — including a mis-assumed key collision and a duplicate-export bug the source data itself didn't disclose — to reach 96.1% curated coverage with a fully auditable exclusion trail.
- Wrote advanced SQL (CTEs, window functions, cohort retention, rolling and period-over-period metrics, RFM scoring) to build a customer-360 analytical layer across 5,876 customers and $18.9M in net revenue.

**Option set B — analytical rigor / centerpiece finding emphasis:**
- Tested and rejected a stated hypothesis about customer-return behavior using Spearman correlation and stratified analysis in Python/SQL; identified the true confound (order frequency, not product category) driving an apparent value pattern — surfacing $2.2M in revenue tied to 1,145 at-risk customers a standard RFM model would not flag differently from healthy customers.
- Designed a transparent, rule-based Next-Best-Action engine (10-rule priority tree) that assigns 5,877 customers a specific action with supporting evidence and a stated counterfactual, then empirically tested a machine learning layer against it (logistic regression, AUC 0.76 vs. 0.64 baseline) rather than including ML by default.

**Single condensed bullet, if space is tight:**
- Built an end-to-end customer analytics pipeline (SQLite, advanced SQL, Python) on 1M+ e-commerce transactions; disproved a stated hypothesis about return behavior via statistical testing, then built a rule-based Next-Best-Action engine covering 5,877 customers with per-customer evidence and a validated (not assumed) ML prioritization layer.

## LinkedIn project description

**Customer 360 & Next-Best-Action Engine**
End-to-end analytics project on the UCI Online Retail II dataset (1.07M transactions, ~5,900 customers) — built to go beyond descriptive RFM segmentation into tested, prescriptive customer analytics.

Built a staging + curated star-schema warehouse in SQLite with a full data-quality audit trail (96.1% of raw rows reach the curated layer; every exclusion documented). Wrote advanced SQL — CTEs, window functions, cohort retention, rolling and period-over-period revenue analysis, Pareto/ranking — to build a customer-360 table across the full customer base.

The core finding: a common assumption ("high-return customers are low-value") doesn't hold on this data at all — return-rate customers are actually higher-value in raw terms, and testing the specific confound this project set out to check (product category) rejected it outright. The real driver, found by continuing to test after the first hypothesis failed, was order-frequency: once customers are compared to others with a similar purchase volume, the relationship nearly disappears. That process — test, reject, keep looking, find the real driver — became the project's centerpiece rather than a single asserted number.

Built a transparent, rule-based Next-Best-Action engine (not a black-box model) that assigns every customer a specific recommended action with the evidence behind it and a stated counterfactual. Then tested — empirically, not by default — whether a machine learning layer improves on the rule engine's own signal; it does (AUC 0.76 vs. 0.64), but the honest result also surfaced that the rule engine's fairness-motivated personalized threshold is actually a *weaker* raw predictor than simple recency — a real tension the project states plainly rather than smoothing over.

Stack: SQLite, SQL (CTEs, window functions), Python (pandas, scipy, scikit-learn), a self-contained interactive HTML/JS dashboard (Chart.js).

This project sits alongside an earlier RFM/churn analysis (Olist dataset) on my portfolio as a deliberate progression — descriptive segmentation → tested, prescriptive decisioning.
