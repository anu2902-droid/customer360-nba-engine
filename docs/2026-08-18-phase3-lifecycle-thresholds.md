# Phase 3 — Lifecycle Threshold: Tested Assumption That Turned Out Wrong

## The claim being tested
A common, plausible-sounding rule: "if a customer hasn't ordered in 75 days, flag them at-risk." This is the kind of round-number threshold that shows up in tutorials and generic RFM writeups without ever being checked against the actual data.

## What the data shows
Computed from `customer_360` (5,876 identified customers, 4,179 with 2+ orders so a personal reorder cadence is defined):

| Metric | Value |
|---|---|
| Median repeat customer's own avg days between orders | **79.9 days** |
| % of repeat customers with a NORMAL cadence ≥ 75 days | **52.4%** |
| % of identified customers who are one-time purchasers (no cadence to compare against) | **27.6%** |
| % of customers whose last order falls within 30 days of the dataset's end | 29.1% |

**The 75-day rule fails its own premise.** The median customer's routine reorder gap is already longer than the proposed "at-risk" threshold. Applying it as written would flag the majority of perfectly healthy repeat customers as at-risk purely because their normal shopping rhythm is slower than the assumed value — not because anything changed in their behavior.

## Threshold comparison actually tested (not asserted)

| Flat cutoff (days) | % of repeat customers whose NORMAL cadence already exceeds it (false-positive risk) |
|---|---|
| 30 | 84.5% |
| 45 | 73.5% |
| 60 | 62.3% |
| 75 | 52.4% |
| 90 | 43.6% |
| 120 | 31.1% |
| 150 | 22.6% |

No single flat number solves this — the underlying problem is comparing everyone to one constant when individual reorder cadence varies by more than 700x (avg gap ranges from 1 day to 714 days across the customer base, std dev 102 days vs. a mean of 111).

## Decision (locked 2026-08-18)
Threshold made **personalized**: compare each customer's current recency to their own historical average gap, not to a population constant.

**Repeat customers (n_purchase_orders ≥ 2):** `ratio = recency_days / avg_days_between_orders`

| k (At-Risk cutoff) | Active (ratio ≤ 1.0) | Cooling (1.0 < ratio ≤ k) | At-Risk (ratio > k) |
|---|---|---|---|
| 1.5 | 60.3% | 7.4% | 31.0% |
| 1.75 | 60.3% | 10.4% | 28.0% |
| **2.0 (chosen)** | **60.3%** | **12.7%** | **25.7%** |

k=2.0 chosen: "at-risk" means a customer has gone at least twice as long as their own normal reorder gap without a repeat order — an intuitive, defensible rule of thumb that produces a reasonably sized at-risk population (~1 in 4 repeat customers) rather than an extreme skew at the tighter values. This parameter is a judgment call within the already-approved personalized-threshold method; flagged here explicitly so it can be revisited if a different balance is wanted.

**One-time purchasers (n_purchase_orders = 1):** have no personal cadence, so calibrated instead against the population's actual first-to-second-order gap distribution (median 63 days, 75th percentile 141 days, computed across all repeat customers' first two orders). A one-time buyer who hasn't returned within 141 days has already gone longer than 75% of customers who do eventually come back — so 141 days is the cutoff between "New — Within Normal Repeat Window" and "One-Time — Past Typical Repeat Window."

**Guests:** excluded from individual lifecycle scoring (single synthetic entity, not an individual — see data dictionary).

## Second edge case caught by validation
23 identified customers (0.4%) have `n_purchase_orders = 0` in `customer_360` — they appear in the curated fact table only via a return/cancellation line, with no matching purchase anywhere in the dataset. Checked directly: e.g. customer 12896's entire record is one line, `C491037`, a cancellation of "NOEL WOODEN BLOCK LETTERS," dated 2009-12-09. There is no earlier purchase in the data at all — their original order falls before the dataset's 2009-12-01 start date, so only the return was captured. This is a dataset-boundary artifact, not a data-quality defect to fix: labeled explicitly as `Returns-Only — No Purchase Visible in Dataset Window` rather than left as an unhandled NULL (which the first version of the segmentation query did — caught because the validation script checks for null segments and found 23).

## Known limitation, disclosed rather than engineered around
Recency is measured against the dataset's last recorded date (2011-12-09), not "today." Customers whose last order sits very close to that boundary haven't had as much time to reorder as customers earlier in the window — a form of right-censoring inherent to using a fixed historical extract. The personalized ratio method substantially mitigates this in practice (a customer with a short gap since their last order will have a low ratio regardless of where in the window that fell), but it is not eliminated for customers whose typical cadence is itself long. Documented as a limitation in the README rather than papered over with additional model complexity.
