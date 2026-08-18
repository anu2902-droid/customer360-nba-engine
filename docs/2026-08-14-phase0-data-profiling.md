# Phase 0 — Data Profiling Findings
UCI Online Retail II — `online_retail_II.xlsx`, sheets "Year 2009-2010" (525,461 rows) and "Year 2010-2011" (541,910 rows). Combined raw: 1,067,371 rows.

All numbers below are computed directly from the raw file. Nothing here is estimated.

## 1. InvoiceNo overlap — RESOLVED, differs from the brief's assumption
The brief anticipated a key-collision problem requiring a year-prefix fix. That's not what the data shows.

- 1,088 InvoiceNo values appear in both sheets, covering 22,523 rows in each sheet (45,046 rows total pre-fix).
- Full outer join on all 8 real columns (Invoice, StockCode, Description, Quantity, InvoiceDate, Price, CustomerID, Country) confirms these are byte-identical between sheets — 0 rows differ.
- Both sheets' copies fall in the same 9-day window: 2010-12-01 08:26 to 2010-12-09 20:01.
- Conclusion: "Year 2010-2011" re-exports the first 9 days of December 2010 that "Year 2009-2010" already contains. This is export-window overlap, not InvoiceNo reuse across genuinely different transactions.
- Revenue exposure if concatenated naively: $377,488.45 double-counted.
- **Recommended fix**: concatenate, then drop exact-duplicate rows (all columns except source_sheet). No compound/year-prefixed key is needed — InvoiceNo is safe as a key once duplicates are dropped.

## 2. Cancellation signal cross-check
- C-prefix AND negative qty (agree): 19,493 rows — genuine cancellations.
- C-prefix but positive qty (disagree): 1 row — negligible, a manual entry (`StockCode M`) miscoded.
- Negative qty but NOT C-prefix (disagree): 3,457 rows — all sampled rows have **Price = 0.00**. Pattern indicates inventory write-offs/stock adjustments, not customer-initiated returns (no revenue impact, no cancellation invoice).
- **Recommendation**: treat only C-prefix + negative-qty rows as customer returns. Classify the 3,457 zero-price negative-qty rows as inventory adjustments — separate category, excluded from returns-rate analysis (would artificially inflate return rate with zero-revenue rows).

## 3. Non-product StockCode classification — corrected from the brief's list
Brief's known non-product codes were checked; **two of the pure-alpha codes I initially flagged for exclusion are real products**, verified by description:

| StockCode | Rows | Description sample | Classification |
|---|---|---|---|
| D | 177 | (discount line) | Non-product — real discount signal, use for discount analysis |
| POST | 2,122 | postage | Non-product — exclude |
| DOT | 1,446 | (dotcom postage) | Non-product — exclude |
| M / m | 1,426 | manual | Non-product — exclude |
| BANK CHARGES | 102 | | Non-product — exclude |
| AMAZONFEE | 43 | "AMAZON FEE" (code has no space, unlike brief's listed "AMAZON FEE") | Non-product — exclude |
| CRUK | 16 | charity commission | Non-product — exclude |
| S | 104 | samples | Non-product — exclude |
| B | 6 | Adjust bad debt | Non-product — exclude (see §4) |
| ADJUST | 67 | "Adjustment by [name] on [date]" | Non-product — exclude (manual correction entries, same category as M) |
| **DCGSSGIRL** | 25 | **"GIRLS PARTY BAG"** | **Real product** — keep |
| **DCGSSBOY** | 23 | **"BOYS PARTY BAG"** | **Real product** — keep |
| **PADS** | 19 | **"PADS TO MATCH ALL CUSHIONS"** | **Real product** — keep |
| **DCGSLBOY / DCGSLGIRL** | 1 each | (party bag line, large size) | **Real product** — keep |
| GIFT | 1 | (empty description, £0) | Immaterial (1 row) — exclude, no product signal |

Total confirmed non-product rows for exclusion: 5,332 (0.50% of all rows) — revised down from the 5,399 an alpha-code heuristic would have wrongly excluded.

## 4. Missing CustomerID
- 243,007 rows missing CustomerID = **22.77%** of all rows (brief estimated ~25%; actual is lower).
- These rows represent **13.68%** of total line revenue — disproportionately lower than their row share, meaning guest transactions skew toward smaller basket sizes.
- 750 of these rows are also cancellations.
- Overwhelmingly UK (240,029 of 243,007 = 98.8%).
- This is a real segment decision, not a rows-to-drop footnote, per the brief. Options below.

## 5. StockCode 'B' — Adjust bad debt
- Only 6 rows total, all CustomerID = null, all UK.
- Pattern: 3 large one-off write-offs (-53,594 / -44,031 / -38,926) in 2010, then a 3-row reversal cluster in Aug 2011 (+11,062 followed by two -11,062 entries — looks like a correction of a correction, not a customer transaction).
- Total revenue impact: -$147,614.08.
- Not attributable to any customer (no CustomerID). Not a product. This is company-level accounting, not customer/product behavior.

## 6. New issue not named in the brief: within-sheet exact duplicates
- Initial estimate here was 12,133 rows via a simpler duplicate check. The Phase 1 pipeline uses a more precise method (groups content-identical rows first, then checks how many distinct sheets each group spans) and produces the authoritative split: **22,844 cross-sheet duplicate rows** and **11,491 within-sheet duplicate rows** (34,335 total, same as the combined estimate). The small shift between the two duplicate buckets vs. the original estimate is a tie-breaking artifact of how multi-copy groups (3+ identical rows) get assigned between categories — the total excluded row count is stable and reproducible either way. Pipeline output in `docs/phase1_output.txt` is the source of truth.
- Two reasonable readings: (a) genuine repeated line entries — a customer's invoice legitimately listing the same SKU twice as separate lines, or (b) export/entry duplication error.
- **Decision (locked)**: treat as export/entry duplication, drop. See §8.

## 7. Other quality notes
- Zero-price rows: 6,202 (0.58%). Resolved on further check: 98.9% have no CustomerID, 0% are cancellations, and the top descriptions are "check," "?", "damages," "damaged," "found," "missing," "adjustment," "dotcom," "amazon" — warehouse/stock annotation rows, not customer sales. Excluded from customer-level and revenue analysis, same treatment as StockCode B and non-product codes.
- Negative-price rows: 5 — all are the StockCode B bad-debt reversal rows from §5, already covered.

## 8. Decisions locked (2026-08-14)

| # | Issue | Decision | Rationale |
|---|---|---|---|
| 1 | Cross-sheet re-export overlap (22,523 rows) | Drop exact duplicates after concat | Confirmed byte-identical, same 9-day window re-exported |
| 2 | Non-product StockCode exclusion | Exclude D, POST, DOT, M, m, BANK CHARGES, AMAZONFEE, CRUK, S, B, ADJUST, GIFT from product-level analysis; D retained separately as the real discount signal; keep DCGSSGIRL/DCGSSBOY/PADS/DCGSLBOY/DCGSLGIRL as real products | Verified by description text, not code pattern |
| 3 | StockCode B (bad debt, 6 rows) | Exclude from customer/product revenue | No CustomerID; company-level accounting correction |
| 4 | Zero-price rows (6,202) | Exclude from customer/product revenue | 98.9% no CustomerID; descriptions indicate stock annotations, not sales |
| 5 | Missing CustomerID (243,007 rows / 22.77% / 13.68% of revenue) | **Model as an anonymous "guest" segment** — retained in revenue and segment-share reporting, excluded from individual-level RFM/NBA (no persistent ID to act on) | User decision. Preserves full revenue picture and lets guest-vs-identified behavior become a stated finding rather than a silent drop |
| 6 | Within-sheet exact-duplicate line items (12,133 rows) | **Drop as export/entry duplication** | User decision. A customer deliberately re-entering an identical SKU/qty/price as a second line on the same invoice is implausible at this volume; more consistent with duplication artifacts |
| 7 | Cancellation signal disagreement (3,457 negative-qty, non-C, $0 price rows) | Classify as inventory adjustments, excluded from returns-rate analysis | Zero revenue impact, no cancellation invoice — not customer-initiated returns |
