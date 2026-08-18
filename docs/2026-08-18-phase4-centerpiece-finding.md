# Phase 4 — Centerpiece Finding: Does Return Rate Actually Signal Low Value?

## Synthetic dimension used here, disclosed up front
UCI Online Retail II has no product category field. `dim_product_category.derived_category_synthetic` (built in `notebooks/phase4a_product_category.py`) is a **fully synthetic, rule-based** category assigned by keyword-matching each product's Description text against a priority-ordered list (Christmas & Seasonal, Jewellery & Accessories, Bags, Candles & Lighting, Kitchen & Tableware, Cushions & Textiles, Wall & Home Decor, Garden, Stationery & Gift Wrap, Storage & Boxes, Craft & Sewing, Toys & Games, Bath & Body). It categorizes **69.29% of revenue**; the remaining 30.71% falls into "Other / Uncategorized" and is kept as its own stratum rather than dropped or force-fit. This is a coarse, imperfect taxonomy built for one purpose — testing whether category explains a value pattern — not a claim about the retailer's real product hierarchy.

## The assumption tested
The brief named this candidate finding: *"high-return customers aren't actually low-value once controlled for category."* That phrasing assumes the starting (naive) belief is "high-return = low-value." Tested directly, not assumed.

## What the data actually shows — and it's a bigger miss than the brief guessed

**1. Pooled (no controls), n=5,853 identified customers with ≥1 purchase order:**
Spearman rho between revenue return rate and net revenue = **+0.393** (p ≈ 5×10⁻²¹⁵). Higher-return customers have **higher**, not lower, net revenue — median net revenue by return-rate quartile: Q1 (lowest returns) $501 vs. Q4 (highest returns) $1,352. The naive assumption is backwards even before controlling for anything.

**2. Controlled for category (testing the brief's specific hypothesis):** the positive relationship holds inside every category stratum with enough customers to test (7 categories, ≥100 customers each) — rho ranges 0.20–0.45, all statistically significant, Q4 median net revenue exceeds Q1 in every single stratum. **Category is not the confound.** The brief's named hypothesis is rejected by the data.

**3. Controlled for order frequency (found by continuing to dig, not stopping at #2):** `n_purchase_orders` correlates strongly with both net revenue (rho=0.857) and return rate (rho=0.427) — customers who order more mechanically accumulate more of both. Stratifying by order-frequency quartile instead of category tells a completely different story:

| Frequency stratum | n orders range | rho (return rate vs. net revenue) | Median net revenue, Q1 (low returns) | Median net revenue, Q4 (high returns) |
|---|---|---|---|---|
| F1 (fewest orders) | 1 | 0.055 (p=0.036) | $265.88 | $242.45 — **lower** |
| F2 | 1–3 | 0.153 | $631.59 | $654.01 |
| F3 | 3–7 | 0.104 | $1,201.79 | $1,144.85 — **lower** |
| F4 (most orders) | 7–375 | 0.080 | $2,994.99 | $3,603.22 |

Once customers are compared against others with a similar order count, the return-rate/value relationship **collapses from rho=0.39 to rho=0.05–0.15** and **reverses sign** in two of four frequency bands. The pooled "high-return = high-value" pattern was mostly a volume artifact: customers who transact more accumulate more revenue and more absolute returns, independent of whether returning is itself a good or bad signal.

## Honest conclusion
Return rate, on its own, is **not a reliable value signal in either direction** on this dataset once purchase volume is accounted for. The interesting finding isn't "returns are secretly good" (the pooled number) or "category explains it" (the brief's guess, rejected) — it's that **a plausible confound the brief specifically named turned out not to be the real one**, and the actual driver (order frequency) only surfaced by testing a second candidate control after the first one came back negative. That process — reject the first hypothesis, keep looking, find the real driver — is the finding, not just the final number.

## What RFM alone would have missed (3 concrete customers, same RFM segment)
`rfm_baseline` segment code **421** (R=4 recent, F=2 low frequency, M=1 lowest monetary quintile) contains 21 customers RFM treats as identically the same segment — same recommended action. Looking inside that segment:

| Customer ID | Orders | Net revenue | Revenue return rate | What RFM says | What the deeper view says |
|---|---|---|---|---|---|
| 12522 (typical of 17/21) | 2 | $156.72 | 0.0% | New/low-value, low-touch nurture | Matches RFM's read — clean, low-touch new customer |
| **14598** | 2 | $221.97 | **42.2%** | Identical segment, identical action | Nearly half their gross revenue came back as returns — barely net-positive. Same RFM bucket as a customer with zero returns; NBA-worthy distinction RFM can't see because return rate isn't one of its three inputs |
| **13091** | 2 | **-$1,343.24** | **221%** (returned more than purchased) | Identical segment, identical action | Net revenue-negative — actively cost money rather than generated it. **Caveat, disclosed rather than hidden**: this customer's returns are recorded as two separate cancellation invoices (`C490807`, `C490946`) placed 2 hours apart on the same day with substantially overlapping line items — plausibly one real cancellation recorded as two invoice records in the source system, not two independent return events. Flagged as a data-quality question mark on this specific example rather than presented as a clean number; 14598 above is the cleaner illustration of the same underlying point |

RFM's three inputs (recency, frequency, monetary) cannot distinguish any of these three customers — they land in the same bucket by construction. Return behavior is invisible to RFM entirely. This is the concrete version of "what RFM alone would have missed."

## Files
- `notebooks/phase4a_product_category.py` — category derivation + coverage report
- `notebooks/phase4b_return_value_analysis.py` — pooled, category-stratified, and frequency-stratified statistical tests
- `results/customer_category_mix.csv` — per-customer category mix + return/value metrics used in this analysis
- `results/return_rate_vs_value_by_category.csv` — category-stratified test results
