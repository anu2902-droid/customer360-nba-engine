# Limitations

Consolidated from every phase — nothing here is new, each is documented in more depth in its phase doc, linked below.

**Fixed historical extract, not live data.** The dataset ends 2011-12-09, and December 2011 is a 9-day partial month. Any month-over-month or year-over-year figure touching Dec 2011 needs that caveat or should exclude it — the raw trend shows a misleading -69% MoM "collapse" that is a data-boundary artifact, not a real event. (`docs/2026-08-18-phase2-customer360-and-sql-layer.md`)

**Right-censoring in recency-based metrics.** Customers whose last order sits near the dataset's end date haven't had as much time to reorder as customers earlier in the window. The personalized lifecycle-ratio approach substantially mitigates this for customers with short cadences, but doesn't eliminate it for customers with naturally long reorder cycles. (`docs/2026-08-18-phase3-lifecycle-thresholds.md`)

**Guest segment is a single aggregate entity, not individuals.** 243,007 rows (22.77%) have no CustomerID and are modeled as one synthetic "guest" customer representing 13.68% of revenue. Guest revenue and category mix are meaningful in aggregate; guest RFM, lifecycle, or NBA scoring at an individual level is not computed and would be meaningless if it were. (`docs/2026-08-18-data-dictionary-and-erd.md`)

**Product category is synthetic and partial.** No category field exists in the source data. The keyword-derived category covers 69.29% of revenue; 30.71% is "Other / Uncategorized." Used only to test one confound (Phase 4) — not presented as the retailer's real product hierarchy. (`docs/2026-08-18-phase4-centerpiece-finding.md`)

**Discount signal is scoped to the cancellation workflow.** 172 of 177 discount line items sit on cancellation invoices, not completed sales. `discount_amount` should not be read as "this customer received a discount on their purchase" in the general sense. (`docs/2026-08-18-phase4-centerpiece-finding.md`)

**23 customers have no visible purchase in the dataset.** Their only curated activity is a return/cancellation with no matching purchase — their original order almost certainly predates the dataset's 2009-12-01 start. Labeled explicitly rather than silently dropped or miscategorized. (`docs/2026-08-18-phase3-lifecycle-thresholds.md`)

**The rule engine's personalized threshold is a business-fairness choice, not the best raw predictor.** Empirically, raw `recency_days` predicts 90-day repeat purchase better (AUC 0.724) than the ratio-to-personal-cadence metric (AUC 0.644) that the lifecycle segmentation is built on. The ratio is still the right choice for the *segmentation label* — it avoids misclassifying customers with naturally slow cadences — but it is not the best pure predictor, and the project treats these as two different questions rather than assuming one method wins at both. (`docs/2026-08-18-phase6-ml-go-nogo.md`)

**ML component is a prioritization layer, tested empirically, not a full production model.** Logistic regression on 7 features, 3,614 customers with enough order history to score, AUC 0.762 on a held-out test set. Not hyperparameter-tuned or cross-validated beyond a single train/test split — proportionate to what a go/no-go test needs, not a claim of production-readiness. (`docs/2026-08-18-phase6-ml-go-nogo.md`)

**No browsing/event-level data.** Out of scope — no source was found that joins cleanly to this customer base. Any behavioral analysis here is built entirely from transaction records, not clickstream or site behavior.

**Support ticket data does not exist in this project.** The original brief scoped a synthetic support-ticket layer as optional; it was not built, since it would have added a fully fabricated data source without a corresponding analytical question this project needed it to answer. Noted here so its absence is a stated decision, not an oversight.
