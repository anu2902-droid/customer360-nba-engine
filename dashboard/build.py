"""
Assembles the final dashboard.html by embedding data.json into template.html.

Run after prep_scatter.py and prep_data.py (which produce scatter_panels.json
and data.json respectively). Kept as a separate, explicit step rather than
folded into prep_data.py so the "prepare data" and "render HTML" concerns
stay independent and each is independently re-runnable.
"""
import os

DASHBOARD_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(DASHBOARD_DIR, "template.html")
DATA_JSON = os.path.join(DASHBOARD_DIR, "data.json")
OUT = os.path.join(DASHBOARD_DIR, "dashboard.html")

with open(TEMPLATE, "r", encoding="utf-8") as f:
    tpl = f.read()
with open(DATA_JSON, "r", encoding="utf-8") as f:
    data = f.read()

placeholder = "/*__DATA__*/"
assert placeholder in tpl, f"template.html is missing the {placeholder} placeholder"

out = tpl.replace(placeholder, data)

with open(OUT, "w", encoding="utf-8") as f:
    f.write(out)

print(f"Wrote {OUT} ({len(out):,} bytes)")
