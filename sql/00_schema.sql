-- ============================================================================
-- Customer 360 & Next-Best-Action Engine — Schema
-- UCI Online Retail II
-- Layered design: staging (full audit trail) -> curated star schema
-- ============================================================================

-- ----------------------------------------------------------------------------
-- STAGING LAYER
-- Every raw row from both source sheets, with data-quality flags attached.
-- Nothing is silently dropped here — this table IS the data-quality framework's
-- audit trail. exclusion_reason documents why a row does/doesn't reach curated.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS stg_transactions (
    row_id                          INTEGER PRIMARY KEY,
    invoice_no                      TEXT NOT NULL,
    stock_code                      TEXT NOT NULL,
    description                     TEXT,
    quantity                        INTEGER NOT NULL,
    invoice_date                    TEXT NOT NULL,      -- ISO datetime
    unit_price                      REAL NOT NULL,
    customer_id                     INTEGER,             -- NULL = guest
    country                         TEXT,
    source_sheet                    TEXT NOT NULL,       -- 'Year 2009-2010' | 'Year 2010-2011'
    line_revenue                    REAL NOT NULL,        -- quantity * unit_price

    -- flags: signal detection
    is_c_prefix                     INTEGER NOT NULL,     -- invoice starts with 'C'
    is_negative_qty                 INTEGER NOT NULL,
    is_cancellation                 INTEGER NOT NULL,     -- is_c_prefix AND is_negative_qty (real return)
    is_inventory_adjustment         INTEGER NOT NULL,     -- negative qty, NOT c-prefix, price=0 (warehouse noise)
    is_guest                        INTEGER NOT NULL,     -- customer_id IS NULL

    -- flags: row-level exclusion / dedup audit trail
    is_cross_sheet_duplicate        INTEGER NOT NULL,     -- exact dup of a row in the other sheet (Dec 1-9 2010 re-export)
    is_within_sheet_duplicate       INTEGER NOT NULL,     -- exact dup of an earlier row after cross-sheet dedup
    stockcode_category              TEXT NOT NULL,        -- product | discount | postage | manual_adjustment |
                                                            -- bank_charges | amazon_fee | charity | sample |
                                                            -- bad_debt | gift_immaterial
    is_zero_price_stock_adjustment  INTEGER NOT NULL,      -- price = 0, warehouse annotation, not a sale

    reaches_curated_fact            INTEGER NOT NULL,      -- 1 if this row is represented in fact_order_line or fact_order_charge
    exclusion_reason                TEXT                   -- NULL if reaches_curated_fact=1; else documented reason
);

CREATE INDEX IF NOT EXISTS idx_stg_invoice ON stg_transactions(invoice_no);
CREATE INDEX IF NOT EXISTS idx_stg_customer ON stg_transactions(customer_id);
CREATE INDEX IF NOT EXISTS idx_stg_stockcode ON stg_transactions(stock_code);

-- ----------------------------------------------------------------------------
-- CURATED STAR SCHEMA
-- ----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS dim_date (
    date_key        INTEGER PRIMARY KEY,   -- YYYYMMDD
    full_date       TEXT NOT NULL,
    year            INTEGER NOT NULL,
    month           INTEGER NOT NULL,
    month_name      TEXT NOT NULL,
    quarter         INTEGER NOT NULL,
    day_of_week     TEXT NOT NULL,
    is_weekend      INTEGER NOT NULL,
    hour_of_day     INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_customer (
    customer_key    INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id     INTEGER,               -- NULL for the single GUEST row
    is_guest        INTEGER NOT NULL,
    country         TEXT,                  -- most frequent country for this customer_id
    UNIQUE(customer_id)
);

CREATE TABLE IF NOT EXISTS dim_product (
    stock_code      TEXT PRIMARY KEY,
    description     TEXT,                  -- most frequent description recorded for this code
    n_descriptions  INTEGER                -- count of distinct description variants seen (data-quality signal)
);

-- Grain: one row per invoice line item that is a real product sale/return
-- (stockcode_category = 'product'), post-dedup, post-exclusion.
CREATE TABLE IF NOT EXISTS fact_order_line (
    line_id         INTEGER PRIMARY KEY,
    invoice_no      TEXT NOT NULL,
    date_key        INTEGER NOT NULL REFERENCES dim_date(date_key),
    customer_key    INTEGER NOT NULL REFERENCES dim_customer(customer_key),
    stock_code      TEXT NOT NULL REFERENCES dim_product(stock_code),
    quantity        INTEGER NOT NULL,
    unit_price      REAL NOT NULL,
    line_revenue    REAL NOT NULL,
    is_return       INTEGER NOT NULL       -- 1 = cancellation line (negative qty, C-prefix invoice)
);

CREATE INDEX IF NOT EXISTS idx_fol_customer ON fact_order_line(customer_key);
CREATE INDEX IF NOT EXISTS idx_fol_date ON fact_order_line(date_key);
CREATE INDEX IF NOT EXISTS idx_fol_invoice ON fact_order_line(invoice_no);
CREATE INDEX IF NOT EXISTS idx_fol_product ON fact_order_line(stock_code);

-- Grain: one row per invoice line item that is a non-product order-economics
-- charge (discount or postage only — see data-quality doc for why the other
-- non-product categories are excluded even from this table).
CREATE TABLE IF NOT EXISTS fact_order_charge (
    charge_id               INTEGER PRIMARY KEY,
    invoice_no               TEXT NOT NULL,
    date_key                 INTEGER NOT NULL REFERENCES dim_date(date_key),
    customer_key             INTEGER NOT NULL REFERENCES dim_customer(customer_key),
    charge_type               TEXT NOT NULL,     -- 'discount' | 'postage'
    amount                    REAL NOT NULL,      -- quantity * unit_price
    is_on_cancellation_invoice INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_foc_customer ON fact_order_charge(customer_key);
CREATE INDEX IF NOT EXISTS idx_foc_invoice ON fact_order_charge(invoice_no);
