"""
Phase 0b — resolve the InvoiceNo overlap: is it a true re-export
duplication (same invoices appear in both sheets) or a genuine key
collision (same InvoiceNo, different underlying transactions)?
"""
import pandas as pd

SRC = "/mnt/user-data/uploads/UCI Online retail/online_retail_II.xlsx"
xls = pd.ExcelFile(SRC)
df09 = pd.read_excel(SRC, sheet_name=xls.sheet_names[0])
df10 = pd.read_excel(SRC, sheet_name=xls.sheet_names[1])
df09["source_sheet"] = "2009-2010"
df10["source_sheet"] = "2010-2011"

inv09 = set(df09["Invoice"].astype(str))
inv10 = set(df10["Invoice"].astype(str))
overlap = inv09 & inv10
print(f"Overlapping invoice count: {len(overlap)}")

rows09 = df09[df09["Invoice"].astype(str).isin(overlap)].copy()
rows10 = df10[df10["Invoice"].astype(str).isin(overlap)].copy()
print(f"Rows in sheet1 belonging to overlapping invoices: {len(rows09):,}")
print(f"Rows in sheet2 belonging to overlapping invoices: {len(rows10):,}")

print(f"\nDate range of overlapping invoices in sheet1: {rows09['InvoiceDate'].min()} to {rows09['InvoiceDate'].max()}")
print(f"Date range of overlapping invoices in sheet2: {rows10['InvoiceDate'].min()} to {rows10['InvoiceDate'].max()}")

# Compare line-item sets (ignoring source_sheet col) to see if truly identical
compare_cols = ["Invoice", "StockCode", "Description", "Quantity", "InvoiceDate", "Price", "Customer ID", "Country"]
r09 = rows09[compare_cols].sort_values(compare_cols).reset_index(drop=True)
r10 = rows10[compare_cols].sort_values(compare_cols).reset_index(drop=True)

print(f"\nRow count equal between the two overlap subsets? {len(r09) == len(r10)}")

# Merge to find exact matches
merged = r09.merge(r10, how="outer", indicator=True)
print("\nMerge indicator counts (both = present identically in both sheets):")
print(merged["_merge"].value_counts().to_string())

only_left = merged[merged["_merge"] == "left_only"]
only_right = merged[merged["_merge"] == "right_only"]
print(f"\nRows only in sheet1 version of overlap invoices: {len(only_left)}")
print(f"Rows only in sheet2 version of overlap invoices: {len(only_right)}")
if len(only_left) > 0:
    print("\nSample sheet1-only rows (differ from sheet2):")
    print(only_left.head(10).to_string())
if len(only_right) > 0:
    print("\nSample sheet2-only rows (differ from sheet1):")
    print(only_right.head(10).to_string())

# Revenue exposure if these are double counted
rows09["line_rev"] = rows09["Quantity"] * rows09["Price"]
dup_revenue_exposure = rows09["line_rev"].sum()
print(f"\nIf these {len(rows09):,} sheet1 rows were double-counted via naive concat, revenue overstatement: {dup_revenue_exposure:,.2f}")
