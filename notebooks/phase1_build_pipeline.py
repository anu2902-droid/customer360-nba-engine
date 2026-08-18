"""
Phase 1 — Build SQLite database from raw combined data.

Encodes the Phase 0 decisions exactly as documented in
docs/2026-08-14-phase0-data-profiling.md section 8:
  1. Drop cross-sheet re-export duplicates (Dec 1-9 2010 window)
  2. Non-product StockCode classification (corrected list)
  3. StockCode B (bad debt) excluded from customer/product revenue
  4. Zero-price rows excluded from customer/product revenue
  5. Missing CustomerID -> modeled as anonymous "guest" segment
  6. Within-sheet exact-duplicate line items -> dropped
  7. Cancellation-signal disagreement (neg qty, non-C, $0 price) -> inventory adjustment, not a return

No row is ever silently deleted from the audit trail: stg_transactions keeps
every raw row with flags; only the curated fact tables filter.
"""
import sqlite3
import pandas as pd
import numpy as np

RAW_PARQUET = "/home/claude/customer360/data/combined_raw.parquet"
DB_PATH = "/home/claude/customer360/data/customer360.db"
SCHEMA_SQL = "/home/claude/customer360/sql/00_schema.sql"

NON_PRODUCT_CATEGORY_MAP = {
    "D": "discount",
    "POST": "postage",
    "DOT": "postage",
    "M": "manual_adjustment",
    "m": "manual_adjustment",
    "ADJUST": "manual_adjustment",
    "BANK CHARGES": "bank_charges",
    "AMAZONFEE": "amazon_fee",
    "CRUK": "charity",
    "S": "sample",
    "B": "bad_debt",
    "GIFT": "gift_immaterial",
}
# Verified real products despite alpha-only codes (Phase 0 §3) — must NOT be
# swept into a non-product bucket by any future alpha-code heuristic.
CONFIRMED_REAL_PRODUCT_CODES = {"DCGSSGIRL", "DCGSSBOY", "DCGSLBOY", "DCGSLGIRL", "PADS"}

FACT_CHARGE_CATEGORIES = {"discount", "postage"}  # only these reach fact_order_charge


def classify_stockcode(code: str) -> str:
    if code in NON_PRODUCT_CATEGORY_MAP:
        return NON_PRODUCT_CATEGORY_MAP[code]
    return "product"


def main():
    print("Loading combined raw data...")
    df = pd.read_parquet(RAW_PARQUET)
    df = df.rename(columns={"Customer ID": "customer_id_raw"})
    print(f"Rows loaded: {len(df):,}")

    # ------------------------------------------------------------------
    # 1 & 2. Duplicate detection — a single pass that correctly separates
    #    cross-sheet duplicates (content-identical group spans both sheets)
    #    from within-sheet duplicates (content-identical group sits in one
    #    sheet only). Doing this in two independent passes without checking
    #    which sheet(s) a group spans double-counts rows that are part of a
    #    group with 3+ occurrences — fixed here to match the counts reported
    #    in the Phase 0 profiling doc.
    #    First occurrence (by original concat row order, sheet1 then sheet2)
    #    is always kept; all others in the same content-group are flagged.
    # ------------------------------------------------------------------
    compare_cols = ["Invoice", "StockCode", "Description", "Quantity",
                     "InvoiceDate", "Price", "customer_id_raw", "Country"]
    group_id = df.groupby(compare_cols, dropna=False).ngroup()
    df["_group_id"] = group_id
    sheets_per_group = df.groupby("_group_id")["source_sheet"].transform("nunique")
    df["_is_cross_sheet_group"] = sheets_per_group > 1
    df["_occurrence_in_group"] = df.groupby("_group_id").cumcount()

    df["is_cross_sheet_duplicate"] = (df["_is_cross_sheet_group"] & (df["_occurrence_in_group"] > 0)).astype(int)
    df["is_within_sheet_duplicate"] = (~df["_is_cross_sheet_group"] & (df["_occurrence_in_group"] > 0)).astype(int)
    df = df.drop(columns=["_group_id", "_is_cross_sheet_group", "_occurrence_in_group"])

    n_cross_dup = df["is_cross_sheet_duplicate"].sum()
    n_within_dup = df["is_within_sheet_duplicate"].sum()
    print(f"Cross-sheet duplicate rows flagged for exclusion: {n_cross_dup:,}")
    print(f"Within-sheet duplicate rows flagged for exclusion: {n_within_dup:,}")

    # ------------------------------------------------------------------
    # 3. Cancellation / inventory-adjustment signals
    # ------------------------------------------------------------------
    df["is_cancellation"] = (df["is_c_prefix"] & df["is_negative_qty"]).astype(int)
    df["is_inventory_adjustment"] = (df["is_negative_qty"] & ~df["is_c_prefix"] & (df["Price"] == 0)).astype(int)

    # ------------------------------------------------------------------
    # 4. Guest flag
    # ------------------------------------------------------------------
    df["is_guest"] = df["customer_id_raw"].isna().astype(int)

    # ------------------------------------------------------------------
    # 5. StockCode classification (corrected — verified real products kept)
    # ------------------------------------------------------------------
    def classify_row(code):
        c = str(code).strip()
        if c in CONFIRMED_REAL_PRODUCT_CODES:
            return "product"
        return classify_stockcode(c)

    df["stockcode_category"] = df["StockCode"].astype(str).str.strip().apply(classify_row)

    # ------------------------------------------------------------------
    # 6. Zero-price stock adjustment flag (warehouse annotations)
    # ------------------------------------------------------------------
    df["is_zero_price_stock_adjustment"] = (df["Price"] == 0).astype(int)

    # ------------------------------------------------------------------
    # 7. Composite: does this row reach the curated fact layer?
    # ------------------------------------------------------------------
    def determine_exclusion(row):
        if row["is_cross_sheet_duplicate"]:
            return False, "cross-sheet re-export duplicate (Dec 1-9 2010 window, byte-identical)"
        if row["is_within_sheet_duplicate"]:
            return False, "within-sheet exact duplicate line item (export/entry artifact)"
        if row["stockcode_category"] == "bad_debt":
            return False, "StockCode B — company-level bad-debt accounting adjustment, no CustomerID"
        if row["stockcode_category"] == "gift_immaterial":
            return False, "StockCode GIFT — single row, no description, no product signal"
        if row["is_zero_price_stock_adjustment"] and row["stockcode_category"] == "product":
            return False, "price = 0, warehouse/stock annotation (checked, damaged, missing, etc.), not a sale"
        if row["is_inventory_adjustment"]:
            return False, "negative qty, non-cancellation invoice, $0 price — inventory adjustment, not a customer return"
        if row["stockcode_category"] == "product":
            return True, None
        if row["stockcode_category"] in FACT_CHARGE_CATEGORIES:
            # discount/postage lines still excluded if zero price (rare) — else reach fact_order_charge
            if row["Price"] == 0:
                return False, f"{row['stockcode_category']} line with $0 price — no economic value to record"
            return True, None
        # manual_adjustment, bank_charges, amazon_fee, charity, sample -> documented, excluded from both facts
        return False, f"StockCode category '{row['stockcode_category']}' — operational/administrative, <0.5% of data, excluded from curated facts per data-quality framework"

    results = df.apply(determine_exclusion, axis=1, result_type="expand")
    df["reaches_curated_fact"] = results[0]
    df["exclusion_reason"] = results[1]

    print(f"\nRows reaching curated fact layer: {df['reaches_curated_fact'].sum():,} of {len(df):,} "
          f"({df['reaches_curated_fact'].mean()*100:.2f}%)")
    print("\nExclusion reason breakdown:")
    print(df.loc[~df["reaches_curated_fact"], "exclusion_reason"].value_counts().to_string())

    # ------------------------------------------------------------------
    # Build SQLite database
    # ------------------------------------------------------------------
    print(f"\nBuilding SQLite DB at {DB_PATH}...")
    conn = sqlite3.connect(DB_PATH)
    with open(SCHEMA_SQL) as f:
        conn.executescript(f.read())

    # --- stg_transactions ---
    stg = pd.DataFrame({
        "invoice_no": df["Invoice"].astype(str),
        "stock_code": df["StockCode"].astype(str),
        "description": df["Description"].astype(str),
        "quantity": df["Quantity"].astype(int),
        "invoice_date": df["InvoiceDate"].astype(str),
        "unit_price": df["Price"].astype(float),
        "customer_id": df["customer_id_raw"],
        "country": df["Country"].astype(str),
        "source_sheet": df["source_sheet"].astype(str),
        "line_revenue": (df["Quantity"] * df["Price"]).astype(float),
        "is_c_prefix": df["is_c_prefix"].astype(int),
        "is_negative_qty": df["is_negative_qty"].astype(int),
        "is_cancellation": df["is_cancellation"].astype(int),
        "is_inventory_adjustment": df["is_inventory_adjustment"].astype(int),
        "is_guest": df["is_guest"].astype(int),
        "is_cross_sheet_duplicate": df["is_cross_sheet_duplicate"].astype(int),
        "is_within_sheet_duplicate": df["is_within_sheet_duplicate"].astype(int),
        "stockcode_category": df["stockcode_category"],
        "is_zero_price_stock_adjustment": df["is_zero_price_stock_adjustment"].astype(int),
        "reaches_curated_fact": df["reaches_curated_fact"].astype(int),
        "exclusion_reason": df["exclusion_reason"],
    })
    stg.to_sql("stg_transactions", conn, if_exists="append", index_label="row_id")
    print(f"stg_transactions: {len(stg):,} rows loaded")

    # --- curated subset ---
    curated = df[df["reaches_curated_fact"]].copy()

    # dim_date
    curated["_date"] = pd.to_datetime(curated["InvoiceDate"])
    dates = curated["_date"].dt.date.unique()
    dim_date_rows = []
    for d in dates:
        ts = pd.Timestamp(d)
        dim_date_rows.append({
            "date_key": int(ts.strftime("%Y%m%d")),
            "full_date": str(d),
            "year": ts.year,
            "month": ts.month,
            "month_name": ts.strftime("%B"),
            "quarter": (ts.month - 1) // 3 + 1,
            "day_of_week": ts.strftime("%A"),
            "is_weekend": int(ts.dayofweek >= 5),
            "hour_of_day": 0,  # placeholder; real hour captured at line level below if needed
        })
    dim_date_df = pd.DataFrame(dim_date_rows).drop_duplicates(subset="date_key")
    dim_date_df.to_sql("dim_date", conn, if_exists="append", index=False)
    print(f"dim_date: {len(dim_date_df):,} rows")

    curated["date_key"] = curated["_date"].dt.strftime("%Y%m%d").astype(int)

    # dim_customer — one row per real customer_id, plus exactly one guest row
    real_customers = curated.loc[~curated["is_guest"].astype(bool), ["customer_id_raw", "Country"]].copy()
    cust_country = (
        real_customers.groupby("customer_id_raw")["Country"]
        .agg(lambda s: s.value_counts().idxmax())
        .reset_index()
    )
    dim_customer_rows = [{"customer_id": None, "is_guest": 1, "country": None}]
    for _, r in cust_country.iterrows():
        dim_customer_rows.append({
            "customer_id": int(r["customer_id_raw"]),
            "is_guest": 0,
            "country": r["Country"],
        })
    dim_customer_df = pd.DataFrame(dim_customer_rows)
    dim_customer_df.to_sql("dim_customer", conn, if_exists="append", index=False)
    print(f"dim_customer: {len(dim_customer_df):,} rows (1 guest + {len(dim_customer_df)-1:,} identified customers)")

    cust_key_map = pd.read_sql("SELECT customer_key, customer_id FROM dim_customer", conn)
    guest_key = int(cust_key_map.loc[cust_key_map["customer_id"].isna(), "customer_key"].iloc[0])
    id_to_key = dict(zip(cust_key_map.dropna(subset=["customer_id"])["customer_id"], cust_key_map.dropna(subset=["customer_id"])["customer_key"]))

    def map_customer_key(row):
        if row["is_guest"]:
            return guest_key
        return int(id_to_key[row["customer_id_raw"]])

    curated["customer_key"] = curated.apply(map_customer_key, axis=1)

    # dim_product — only product-category codes
    product_rows = curated[curated["stockcode_category"] == "product"]
    desc_mode = (
        product_rows.groupby("StockCode")["Description"]
        .agg(lambda s: s.value_counts().idxmax())
        .reset_index()
    )
    desc_nunique = product_rows.groupby("StockCode")["Description"].nunique().reset_index(name="n_descriptions")
    dim_product_df = desc_mode.merge(desc_nunique, on="StockCode").rename(
        columns={"StockCode": "stock_code", "Description": "description"}
    )
    dim_product_df.to_sql("dim_product", conn, if_exists="append", index=False)
    print(f"dim_product: {len(dim_product_df):,} unique product codes")

    # fact_order_line
    fol = product_rows.copy()
    fact_order_line_df = pd.DataFrame({
        "invoice_no": fol["Invoice"].astype(str),
        "date_key": fol["date_key"],
        "customer_key": fol["customer_key"],
        "stock_code": fol["StockCode"].astype(str),
        "quantity": fol["Quantity"].astype(int),
        "unit_price": fol["Price"].astype(float),
        "line_revenue": (fol["Quantity"] * fol["Price"]).astype(float),
        "is_return": fol["is_cancellation"].astype(int),
    })
    fact_order_line_df.to_sql("fact_order_line", conn, if_exists="append", index_label="line_id")
    print(f"fact_order_line: {len(fact_order_line_df):,} rows")

    # fact_order_charge — discount + postage only
    charge_rows = curated[curated["stockcode_category"].isin(FACT_CHARGE_CATEGORIES)].copy()
    fact_order_charge_df = pd.DataFrame({
        "invoice_no": charge_rows["Invoice"].astype(str),
        "date_key": charge_rows["date_key"],
        "customer_key": charge_rows["customer_key"],
        "charge_type": charge_rows["stockcode_category"],
        "amount": (charge_rows["Quantity"] * charge_rows["Price"]).astype(float),
        "is_on_cancellation_invoice": charge_rows["is_c_prefix"].astype(int),
    })
    fact_order_charge_df.to_sql("fact_order_charge", conn, if_exists="append", index_label="charge_id")
    print(f"fact_order_charge: {len(fact_order_charge_df):,} rows "
          f"({(fact_order_charge_df['charge_type']=='discount').sum():,} discount, "
          f"{(fact_order_charge_df['charge_type']=='postage').sum():,} postage)")

    conn.commit()

    # ------------------------------------------------------------------
    # Sanity checks — run before declaring Phase 1 done
    # ------------------------------------------------------------------
    print("\n" + "=" * 70)
    print("SANITY CHECKS")
    print("=" * 70)
    total_fact_revenue = pd.read_sql("SELECT SUM(line_revenue) as r FROM fact_order_line", conn)["r"].iloc[0]
    print(f"Total fact_order_line revenue: {total_fact_revenue:,.2f}")

    n_orphan_customer = pd.read_sql(
        "SELECT COUNT(*) as n FROM fact_order_line f LEFT JOIN dim_customer d ON f.customer_key=d.customer_key WHERE d.customer_key IS NULL",
        conn)["n"].iloc[0]
    n_orphan_product = pd.read_sql(
        "SELECT COUNT(*) as n FROM fact_order_line f LEFT JOIN dim_product d ON f.stock_code=d.stock_code WHERE d.stock_code IS NULL",
        conn)["n"].iloc[0]
    n_orphan_date = pd.read_sql(
        "SELECT COUNT(*) as n FROM fact_order_line f LEFT JOIN dim_date d ON f.date_key=d.date_key WHERE d.date_key IS NULL",
        conn)["n"].iloc[0]
    print(f"Orphan FK checks (should all be 0) -> customer: {n_orphan_customer}, product: {n_orphan_product}, date: {n_orphan_date}")

    dup_check = pd.read_sql(
        "SELECT invoice_no, stock_code, quantity, unit_price, date_key, customer_key, COUNT(*) c FROM fact_order_line GROUP BY invoice_no, stock_code, quantity, unit_price, date_key, customer_key HAVING c > 1",
        conn)
    print(f"Remaining exact-duplicate line combos in fact_order_line (should be 0): {len(dup_check)}")

    row_count_check = pd.read_sql("SELECT COUNT(*) as n FROM stg_transactions", conn)["n"].iloc[0]
    print(f"stg_transactions row count == raw combined row count? {row_count_check == len(df)} ({row_count_check:,} vs {len(df):,})")

    conn.close()
    print("\nPhase 1 build complete.")


if __name__ == "__main__":
    main()
