"""
Phase 0 data profiling — UCI Online Retail II
Answers factual questions only. No cleaning decisions made here.
"""
import pandas as pd
import numpy as np

SRC = "/mnt/user-data/uploads/UCI Online retail/online_retail_II.xlsx"

print("Loading sheets...")
xls = pd.ExcelFile(SRC)
print("Sheet names found:", xls.sheet_names)

df09 = pd.read_excel(SRC, sheet_name=xls.sheet_names[0])
df10 = pd.read_excel(SRC, sheet_name=xls.sheet_names[1])

df09["source_sheet"] = xls.sheet_names[0]
df10["source_sheet"] = xls.sheet_names[1]

print(f"\nSheet 1 '{xls.sheet_names[0]}': {len(df09):,} rows, columns: {list(df09.columns)}")
print(f"Sheet 2 '{xls.sheet_names[1]}': {len(df10):,} rows, columns: {list(df10.columns)}")

# ---------------------------------------------------------------
# 1. InvoiceNo overlap check — THE open item flagged as "do first"
# ---------------------------------------------------------------
print("\n" + "=" * 70)
print("1. INVOICE NO OVERLAP CHECK")
print("=" * 70)

inv09 = set(df09["Invoice"].astype(str))
inv10 = set(df10["Invoice"].astype(str))
overlap = inv09 & inv10

print(f"Unique InvoiceNo in sheet 1: {len(inv09):,}")
print(f"Unique InvoiceNo in sheet 2: {len(inv10):,}")
print(f"Overlapping InvoiceNo values: {len(overlap):,}")
if overlap:
    sample = list(overlap)[:10]
    print(f"Sample overlapping values: {sample}")
    # Check if overlapping invoices actually represent different transactions
    # (different customers/dates) or are true duplicates
    check_rows_09 = df09[df09["Invoice"].astype(str).isin(list(overlap)[:5])]
    check_rows_10 = df10[df10["Invoice"].astype(str).isin(list(overlap)[:5])]
    print("\nSample overlapping invoice rows from sheet 1:")
    print(check_rows_09[["Invoice", "InvoiceDate", "Customer ID"]].head(10).to_string())
    print("\nSame invoice numbers, rows from sheet 2:")
    print(check_rows_10[["Invoice", "InvoiceDate", "Customer ID"]].head(10).to_string())

# Min/max invoice numeric ranges (strip C prefix for numeric comparison)
def numeric_invoice(s):
    return pd.to_numeric(s.astype(str).str.replace("C", "", regex=False), errors="coerce")

print(f"\nSheet 1 Invoice numeric range: {numeric_invoice(df09['Invoice']).min():.0f} - {numeric_invoice(df09['Invoice']).max():.0f}")
print(f"Sheet 2 Invoice numeric range: {numeric_invoice(df10['Invoice']).min():.0f} - {numeric_invoice(df10['Invoice']).max():.0f}")

# Date range check to confirm which calendar period each sheet actually covers
print(f"\nSheet 1 date range: {df09['InvoiceDate'].min()} to {df09['InvoiceDate'].max()}")
print(f"Sheet 2 date range: {df10['InvoiceDate'].min()} to {df10['InvoiceDate'].max()}")

# ---------------------------------------------------------------
# Combine for remaining checks
# ---------------------------------------------------------------
df = pd.concat([df09, df10], ignore_index=True)
print(f"\nCombined row count: {len(df):,}")

# ---------------------------------------------------------------
# 2. Cancellation signal agreement: 'C' prefix vs negative Quantity
# ---------------------------------------------------------------
print("\n" + "=" * 70)
print("2. CANCELLATION SIGNAL AGREEMENT (C-prefix vs negative Quantity)")
print("=" * 70)

df["invoice_str"] = df["Invoice"].astype(str)
df["is_c_prefix"] = df["invoice_str"].str.startswith("C")
df["is_negative_qty"] = df["Quantity"] < 0

both = (df["is_c_prefix"] & df["is_negative_qty"]).sum()
c_only = (df["is_c_prefix"] & ~df["is_negative_qty"]).sum()
neg_only = (~df["is_c_prefix"] & df["is_negative_qty"]).sum()
neither = (~df["is_c_prefix"] & ~df["is_negative_qty"]).sum()

print(f"C-prefix AND negative qty (agree):      {both:,}")
print(f"C-prefix but NOT negative qty (disagree): {c_only:,}")
print(f"Negative qty but NOT C-prefix (disagree): {neg_only:,}")
print(f"Neither (normal sale rows):              {neither:,}")

if c_only > 0:
    print("\nSample C-prefix rows with non-negative qty:")
    print(df[df["is_c_prefix"] & ~df["is_negative_qty"]][["Invoice", "StockCode", "Quantity", "Price"]].head(10).to_string())

if neg_only > 0:
    print("\nSample negative-qty rows without C-prefix:")
    print(df[~df["is_c_prefix"] & df["is_negative_qty"]][["Invoice", "StockCode", "Quantity", "Price"]].head(10).to_string())

# ---------------------------------------------------------------
# 3. Non-product StockCode breakdown
# ---------------------------------------------------------------
print("\n" + "=" * 70)
print("3. NON-PRODUCT STOCKCODE BREAKDOWN")
print("=" * 70)

known_nonproduct = ["D", "POST", "DOT", "M", "m", "BANK CHARGES", "AMAZON FEE", "CRUK", "S", "B"]
df["stockcode_str"] = df["StockCode"].astype(str).str.strip()

for code in known_nonproduct:
    match = df[df["stockcode_str"] == code]
    if len(match) > 0:
        print(f"  {code!r:20s}: {len(match):,} rows | qty sum: {match['Quantity'].sum():,} | revenue (qty*price) sum: {(match['Quantity']*match['Price']).sum():,.2f}")

# Look for any other non-numeric-only stockcodes we may have missed
df["stockcode_is_pure_alpha_flag"] = df["stockcode_str"].str.match(r"^[A-Za-z ]+$")
other_alpha = df[df["stockcode_is_pure_alpha_flag"] & ~df["stockcode_str"].isin(known_nonproduct)]
print(f"\nOther pure-alpha StockCodes not in known list: {other_alpha['stockcode_str'].nunique()} unique values")
if len(other_alpha) > 0:
    print(other_alpha["stockcode_str"].value_counts().head(20).to_string())

total_known_nonproduct = df[df["stockcode_str"].isin(known_nonproduct)].shape[0]
print(f"\nTotal rows matching known non-product codes: {total_known_nonproduct:,} ({total_known_nonproduct/len(df)*100:.2f}% of all rows)")

# ---------------------------------------------------------------
# 4. Missing CustomerID
# ---------------------------------------------------------------
print("\n" + "=" * 70)
print("4. MISSING CUSTOMER ID")
print("=" * 70)

missing_cust = df["Customer ID"].isna().sum()
print(f"Missing CustomerID rows: {missing_cust:,} ({missing_cust/len(df)*100:.2f}% of all rows)")

# Revenue represented by missing-customer rows
df["line_revenue"] = df["Quantity"] * df["Price"]
missing_rev = df.loc[df["Customer ID"].isna(), "line_revenue"].sum()
total_rev = df["line_revenue"].sum()
print(f"Revenue (qty*price) in missing-CustomerID rows: {missing_rev:,.2f} ({missing_rev/total_rev*100:.2f}% of total line revenue)")

# Does missing customer correlate with cancellations?
missing_and_cancel = df[df["Customer ID"].isna() & df["is_c_prefix"]].shape[0]
print(f"Missing-CustomerID rows that are also cancellations: {missing_and_cancel:,}")

# Country distribution of missing-CustomerID rows
print("\nTop countries among missing-CustomerID rows:")
print(df[df["Customer ID"].isna()]["Country"].value_counts().head(10).to_string())

# ---------------------------------------------------------------
# 5. 'B' Adjust bad debt rows
# ---------------------------------------------------------------
print("\n" + "=" * 70)
print("5. STOCKCODE 'B' — ADJUST BAD DEBT ROWS")
print("=" * 70)

bad_debt = df[df["stockcode_str"] == "B"]
print(f"Row count: {len(bad_debt):,}")
if len(bad_debt) > 0:
    print(bad_debt[["Invoice", "InvoiceDate", "Description", "Quantity", "Price", "Customer ID", "Country"]].to_string())
    print(f"\nCustomerID values present on these rows: {bad_debt['Customer ID'].unique()}")
    print(f"Total line revenue represented: {(bad_debt['Quantity']*bad_debt['Price']).sum():,.2f}")

# ---------------------------------------------------------------
# 6. General shape checks (nulls, dtypes, duplicates)
# ---------------------------------------------------------------
print("\n" + "=" * 70)
print("6. GENERAL SHAPE / QUALITY CHECKS")
print("=" * 70)
print(df.isna().sum().to_string())
print(f"\nExact duplicate rows (all columns): {df.duplicated().sum():,}")
print(f"\nNegative Price rows: {(df['Price'] < 0).sum():,}")
print(f"Zero Price rows: {(df['Price'] == 0).sum():,}")
if (df['Price'] < 0).sum() > 0:
    print(df[df['Price'] < 0][["Invoice","StockCode","Description","Quantity","Price"]].head(10).to_string())

df["Invoice"] = df["Invoice"].astype(str)
df["StockCode"] = df["StockCode"].astype(str)
df["Description"] = df["Description"].astype(str)
df.to_parquet("/home/claude/customer360/data/combined_raw.parquet", index=False)
print("\nSaved combined raw dataframe to data/combined_raw.parquet for downstream phases.")
