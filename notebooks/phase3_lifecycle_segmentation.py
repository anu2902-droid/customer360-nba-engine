"""
Phase 3 — Build lifecycle_segments table, validate, export CSV.
"""
import sqlite3
import pandas as pd

DB_PATH = "/home/claude/customer360/data/customer360.db"
SQL_DIR = "/home/claude/customer360/sql"
RESULTS_DIR = "/home/claude/customer360/results"

conn = sqlite3.connect(DB_PATH)
with open(f"{SQL_DIR}/07_lifecycle_segmentation.sql") as f:
    conn.executescript(f.read())
conn.commit()

seg = pd.read_sql("SELECT * FROM lifecycle_segments", conn)
print(f"lifecycle_segments: {len(seg):,} rows")

n_c360 = pd.read_sql("SELECT COUNT(*) n FROM customer_360", conn)["n"].iloc[0]
print(f"Row count matches customer_360 ({n_c360:,})? {'OK' if len(seg) == n_c360 else 'MISMATCH'}")

print("\nSegment distribution:")
print(seg["lifecycle_segment"].value_counts().to_string())

null_segment = seg["lifecycle_segment"].isna().sum()
print(f"\nRows with no segment assigned (should be 0): {null_segment}")
if null_segment:
    print(seg[seg["lifecycle_segment"].isna()].to_string())

seg.to_csv(f"{RESULTS_DIR}/lifecycle_segments.csv", index=False)
print(f"\nExported to results/lifecycle_segments.csv")
conn.close()
