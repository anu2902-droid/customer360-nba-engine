# Data Dictionary & Entity-Relationship Diagram
Customer 360 & Next-Best-Action Engine — `data/customer360.db` (SQLite)

## ERD

```mermaid
erDiagram
    dim_date ||--o{ fact_order_line : "date_key"
    dim_customer ||--o{ fact_order_line : "customer_key"
    dim_product ||--o{ fact_order_line : "stock_code"
    dim_date ||--o{ fact_order_charge : "date_key"
    dim_customer ||--o{ fact_order_charge : "customer_key"

    dim_date {
        int date_key PK
        text full_date
        int year
        int month
        text month_name
        int quarter
        text day_of_week
        int is_weekend
    }
    dim_customer {
        int customer_key PK
        int customer_id "NULL for guest"
        int is_guest
        text country
    }
    dim_product {
        text stock_code PK
        text description
        int n_descriptions "distinct description variants seen"
    }
    fact_order_line {
        int line_id PK
        text invoice_no
        int date_key FK
        int customer_key FK
        text stock_code FK
        int quantity
        real unit_price
        real line_revenue
        int is_return
    }
    fact_order_charge {
        int charge_id PK
        text invoice_no
        int date_key FK
        int customer_key FK
        text charge_type "discount | postage"
        real amount
        int is_on_cancellation_invoice
    }
    stg_transactions {
        int row_id PK
        text invoice_no
        text stock_code
        text description
        int quantity
        text invoice_date
        real unit_price
        int customer_id
        text country
        text source_sheet
        int is_cancellation
        int is_guest
        int reaches_curated_fact
        text exclusion_reason
    }
```

`stg_transactions` is not joined to the star schema — it is the full 1,067,371-row audit trail (every raw row, every flag) and stands alone as the data-quality framework's source of truth. The star schema (`dim_*` / `fact_*`) is a filtered, curated view of the 96.06% of rows that represent real product sales/returns or real order-economics charges.

## Grain

| Table | Grain (one row = ) |
|---|---|
| `stg_transactions` | one raw source row, exactly as it appeared in either sheet, with quality flags |
| `fact_order_line` | one product line item on one invoice (a SKU sold or returned) |
| `fact_order_charge` | one discount or postage line item on one invoice |
| `dim_customer` | one identified CustomerID, plus exactly one row representing all guest (no-ID) activity |
| `dim_product` | one StockCode |
| `dim_date` | one calendar date present in the curated data |

**Row-multiplication guard**: `fact_order_line` and `fact_order_charge` are kept as two separate fact tables at the same grain (invoice line item) rather than one merged table, specifically so joining either fact to `dim_customer`/`dim_date` never fans out across mismatched granularities. Joining `fact_order_line` to `fact_order_charge` directly (e.g. to ask "how much postage did this order's product lines cost") must go through `invoice_no`, and will fan out to (products × charges) per invoice — aggregate each side to invoice grain first before joining if that question comes up.

## Column notes / definitions

**`dim_customer.customer_key = 1` (or whichever key has `is_guest = 1`) is the single synthetic "Guest" entity.** Every one of the 243,007 raw rows with no CustomerID maps to this one row — it is a segment, not an individual. Any analysis keyed by `customer_key` will treat all guest activity as belonging to one giant "customer." This is intentional and documented per the guest-segment decision (Phase 0 doc, §8 decision 5), but it means:
- Guest RFM/lifecycle metrics are meaningless at the individual level and must never be computed for `customer_key = <guest>`.
- Guest revenue, order counts, and category mix ARE meaningful in aggregate and should be reported as "Guest segment" alongside identified-customer segments.

**`fact_order_line.is_return`**: 1 only when the source row was a C-prefix invoice with negative quantity (Phase 0 §2 — the two signals agreeing). The 3,457 negative-quantity, non-cancellation, $0-price rows are NOT in `fact_order_line` at all — they were inventory adjustments, excluded entirely (see `stg_transactions.exclusion_reason`).

**`fact_order_charge.charge_type = 'discount'`**: sourced from StockCode `D`. Per Phase 0 investigation, 172 of 177 discount rows sit on cancellation invoices — this field measures discounting associated with the cancellation/adjustment workflow, not general promotional discounting across all orders. Do not describe this as "% of orders that received a discount" without that caveat.

**`fact_order_charge.charge_type = 'postage'`**: sourced from StockCodes `POST` (standard postage, 95% tied to identified customers) and `DOT` (dotcom postage, 98.9% guest/unidentified — mapped to the guest `customer_key`).

**`dim_product.n_descriptions`**: some StockCodes have more than one distinct Description recorded (e.g. StockCode `23203` appears as both "JUMBO BAG DOILEY PATTERNS" and "JUMBO BAG VINTAGE DOILY"). `dim_product.description` stores the most frequent variant; `n_descriptions > 1` flags where that collapsing lost information. Check this column before treating `description` as authoritative for a given code.

## Excluded from curated facts (see `stg_transactions.exclusion_reason` for the full row-level audit trail)

| Category | Rows | Reason |
|---|---|---|
| Cross-sheet re-export duplicate | 22,844 | Byte-identical row also present in the other sheet (Dec 1–9, 2010 window) |
| Within-sheet exact duplicate | 11,491 | Byte-identical row repeated within one sheet — treated as export/entry artifact per locked decision |
| Zero-price stock adjustment | 5,992 | Price = 0, no CustomerID in 98.9% of cases, descriptions indicate warehouse annotations ("damaged," "check," "missing") |
| Manual adjustment (M/m/ADJUST) | 1,459 | Administrative correction entries, not sales |
| Sample (S) | 101 | Free samples, not customer purchases |
| Bank charges | 100 | Operating cost, not customer/product behavior |
| Amazon fee | 36 | Platform fee, not customer/product behavior |
| Charity commission (CRUK) | 16 | Operating cost |
| Postage with $0 price | 14 | No economic value to record |
| Bad debt (StockCode B) | 6 | No CustomerID; company-level accounting correction |
| Gift (single row, no description) | 1 | Immaterial, no product signal |
| **Total excluded** | **42,060** | **3.94% of raw rows** |

Nothing here was dropped silently — every excluded row remains in `stg_transactions` with its reason.
