"""
Phase 4a — Derive a coarse product category from Description text.

UCI Online Retail II has NO category field. This is a fully SYNTHETIC,
rule-based derived dimension (priority-ordered keyword match against
Description), built solely to let the centerpiece analysis control for
product mix. It is disclosed as synthetic everywhere it's used — never
presented as a field that came from the source data.

Coverage (% of revenue actually categorized vs. left in "Other") is
reported explicitly rather than hidden, per the "no fabricated precision"
rule.
"""
import sqlite3
import pandas as pd
import re

DB_PATH = "/home/claude/customer360/data/customer360.db"

# Priority-ordered: first matching category wins. Coarse and imperfect by
# construction (e.g. "CAKE STAND" lands in Kitchen even though it's also
# decorative) — documented as a limitation, not fixed with ever-more rules,
# per "do not overengineer."
CATEGORY_RULES = [
    ("Christmas & Seasonal",   ["CHRISTMAS", "XMAS", "EASTER", "ADVENT", "HALLOWEEN", "VALENTINE"]),
    ("Jewellery & Accessories",["NECKLACE", "BRACELET", "EARRING", "JEWELLERY", "BROOCH"]),
    ("Bags",                   ["BAG"]),
    ("Candles & Lighting",     ["CANDLE", "LANTERN", "LIGHT", "TEALIGHT", "NIGHTLIGHT"]),
    ("Kitchen & Tableware",    ["MUG", "CUP", "BOWL", "PLATE", "TEAPOT", "JAR", "BOTTLE", "KETTLE", "TEASPOON", "TEA TOWEL", "CAKE"]),
    ("Cushions & Textiles",    ["CUSHION", "THROW", "BLANKET", "DOORMAT", "APRON", "RUG"]),
    ("Wall & Home Decor",      ["FRAME", "MIRROR", "SIGN", "CLOCK", "HOOK"]),
    ("Garden",                 ["GARDEN", "WATERING", "FLOWERPOT", "PLANT POT"]),
    ("Stationery & Gift Wrap", ["CARD", "WRAP", "NOTEBOOK", "ENVELOPE", "STICKER"]),
    ("Storage & Boxes",        ["BOX", "TIN", "BASKET", "CRATE"]),
    ("Craft & Sewing",         ["RIBBON", "BUTTON", "FELT", "SEWING"]),
    ("Toys & Games",           ["TOY", "GAME", "PUZZLE", "DOLL", "BLOCK"]),
    ("Bath & Body",            ["BATH", "SOAP", "TOWEL"]),
]


def categorize(description: str) -> str:
    if not description or not isinstance(description, str):
        return "Other / Uncategorized"
    d = description.upper()
    for category, keywords in CATEGORY_RULES:
        for kw in keywords:
            if kw in d:
                return category
    return "Other / Uncategorized"


def main():
    conn = sqlite3.connect(DB_PATH)
    dim_product = pd.read_sql("SELECT stock_code, description FROM dim_product", conn)
    dim_product["derived_category_synthetic"] = dim_product["description"].apply(categorize)

    print(f"Products categorized: {len(dim_product):,}")
    print("\nCategory distribution (product count):")
    print(dim_product["derived_category_synthetic"].value_counts().to_string())

    conn.execute("DROP TABLE IF EXISTS dim_product_category")
    conn.execute("""
        CREATE TABLE dim_product_category (
            stock_code TEXT PRIMARY KEY REFERENCES dim_product(stock_code),
            derived_category_synthetic TEXT NOT NULL
        )
    """)
    dim_product[["stock_code", "derived_category_synthetic"]].to_sql(
        "dim_product_category", conn, if_exists="append", index=False
    )

    # Revenue coverage check — the number that actually matters
    rev_by_cat = pd.read_sql("""
        SELECT dpc.derived_category_synthetic, SUM(f.line_revenue) AS revenue
        FROM fact_order_line f
        JOIN dim_product_category dpc ON f.stock_code = dpc.stock_code
        WHERE f.is_return = 0
        GROUP BY dpc.derived_category_synthetic
        ORDER BY revenue DESC
    """, conn)
    rev_by_cat["pct_of_total"] = (rev_by_cat["revenue"] / rev_by_cat["revenue"].sum() * 100).round(2)
    print("\nRevenue coverage by category (this is the number that matters for the analysis):")
    print(rev_by_cat.to_string())

    other_pct = rev_by_cat.loc[rev_by_cat["derived_category_synthetic"] == "Other / Uncategorized", "pct_of_total"]
    print(f"\n% of revenue left uncategorized: {other_pct.values[0] if len(other_pct) else 0:.2f}%")

    conn.commit()
    conn.close()


if __name__ == "__main__":
    main()
