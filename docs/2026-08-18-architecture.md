# Architecture

```mermaid
flowchart TD
    A["UCI Online Retail II (.xlsx)\n2 sheets, 1,067,371 raw rows"] --> B["Phase 0: Profiling\nphase0_profiling.py"]
    B --> C["Phase 1: ETL\nphase1_build_pipeline.py"]
    C --> D[("stg_transactions\nfull audit trail, all flags")]
    C --> E[("Star schema\ndim_date, dim_customer, dim_product,\nfact_order_line, fact_order_charge")]
    E --> F["Phase 2: SQL analysis layer\ncustomer_360, rfm_baseline,\ncohort/rolling/Pareto queries"]
    F --> G["Phase 3: Lifecycle segmentation\npersonalized ratio thresholds"]
    F --> H["Phase 4: Centerpiece finding\ncategory derivation + confound testing"]
    G --> I["Phase 5: NBA engine\npriority rule tree + evidence/counterfactual"]
    H --> I
    F --> J["Phase 6: ML go/no-go\nlogistic regression vs. rule-engine baseline"]
    I --> K["dashboard/prep_data.py + prep_scatter.py\nembeds results/*.csv as JSON"]
    J --> K
    K --> L["Self-contained HTML dashboard\nChart.js, single file, no server"]

    style D fill:#f5f5f5,stroke:#999
    style E fill:#e8f0fe,stroke:#4a86c8
```

## Layer responsibilities
- **Staging** (`stg_transactions`): every raw row survives here with quality flags. This is the data-quality framework's audit trail — nothing is silently dropped, every exclusion has a documented `exclusion_reason`.
- **Curated star schema**: filtered to the 96.06% of rows representing real product sales/returns or real order-economics charges (discount, postage). Two fact tables at consistent grain (`fact_order_line`, `fact_order_charge`) rather than one merged table, specifically to avoid row-multiplication when joining to dimensions at different granularities.
- **SQL analysis layer**: all analytical logic that's naturally a SQL problem (aggregation, window functions, cohorting, ranking) lives here as inspectable `.sql` files, not buried inside Python.
- **Python layer**: used only where SQL isn't the right tool — statistical testing (Spearman correlation, Mann-Whitney U), the category-derivation keyword rules, and the ML model.
- **Dashboard**: `dashboard/prep_data.py` and `prep_scatter.py` read directly from `results/*.csv`, aggregate/derive what the dashboard needs, and embed it as JSON in a single self-contained HTML file (Chart.js) — no server, no external data fetch, no BI tool required to open it.

## Why two fact tables, not one
`fact_order_line` (product lines) and `fact_order_charge` (discount/postage lines) are kept separate because they're genuinely different grains of "thing that happened on an invoice." Merging them into one fact table would force a choice between losing the distinction or padding rows with nulls, and — more importantly — would make it easy to accidentally join `fact_order_charge` to something at product grain and fan out rows silently. Any question spanning both (e.g. "postage as % of product revenue per order") aggregates each to invoice grain first, then joins on `invoice_no` — documented in the data dictionary's row-multiplication guard note.
