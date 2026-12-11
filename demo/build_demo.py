"""Builds demo/index.html: an interactive walk-through of the project.

Every number comes from data/raw, outputs/tables, sql/ and the live test run, so the
page can't drift from the analysis. Run from the project root after run_analysis.py:
    .venv/bin/python demo/build_demo.py
"""
import csv
import json
import re
import subprocess
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent
TABLES = ROOT / "outputs" / "tables"


def rows(name):
    with open(TABLES / f"{name}.csv", newline="") as fh:
        return list(csv.DictReader(fh))


def num(v):
    try:
        f = float(v)
        return int(f) if f.is_integer() and "." not in v else f
    except (TypeError, ValueError):
        return v


con = duckdb.connect()
con_dir = str(ROOT / "data" / "raw")
con.execute("SET VARIABLE data_dir = ?", [con_dir])
con.execute((ROOT / "sql" / "00_load.sql").read_text())
con.execute((ROOT / "sql" / "02_sales_view.sql").read_text())

monthly = {}
for cat, year, month, rev in con.execute(
        "SELECT category, year, month, SUM(revenue) FROM sales GROUP BY ALL").fetchall():
    monthly.setdefault(cat, {}).setdefault(str(year), [0] * 12)[month - 1] = round(rev, 2)
monthly["All"] = {y: [round(sum(monthly[c][y][m] for c in list(monthly)), 2) for m in range(12)] for y in ("2024", "2025")}

rev = sorted([r[0] for r in con.execute("SELECT SUM(revenue) FROM sales GROUP BY customer_key").fetchall()], reverse=True)
tot, acc, lorenz = sum(rev), 0, [0]
for i, v in enumerate(rev, 1):
    acc += v
    if i % 20 == 0:
        lorenz.append(round(100 * acc / tot, 2))

schema = {}
for t in ("fact_sales", "dim_customer", "dim_product", "dim_store", "dim_date"):
    cols = [c[0] for c in con.execute(f"DESCRIBE {t}").fetchall()]
    schema[t] = {"rows": con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0], "cols": cols}
disc = [dict(category=c, discount_pct=d, sales_lines=n, revenue=r, gross_profit=g) for c, d, n, r, g in con.execute(
    "SELECT category, discount_pct, COUNT(*), SUM(revenue), SUM(gross_profit) FROM sales GROUP BY ALL ORDER BY 1, 2").fetchall()]
sample = [list(map(str, r)) for r in con.execute("SELECT * FROM fact_sales ORDER BY sale_id LIMIT 6").fetchall()]

log = []
for line in (ROOT / "docs" / "cleaning_log.md").read_text().splitlines():
    cells = [c.strip() for c in line.strip().strip("|").split("|")]
    if len(cells) == 5 and cells[0].isdigit():
        log.append([re.sub(r"[`*]", "", c) for c in cells[1:]])

tests = subprocess.run([sys.executable, "-m", "unittest", "-v"], cwd=ROOT, capture_output=True, text=True)
assert tests.returncode == 0, tests.stderr
test_lines = [l for l in tests.stderr.splitlines() if " ... " in l or l.startswith(("Ran ", "OK"))]

sql = {f.stem: f.read_text() for f in sorted((ROOT / "sql").glob("*.sql"))}
results = {f.stem: [{k: num(v) for k, v in r.items()} for r in rows(f.stem)] for f in sorted(TABLES.glob("*.csv"))}

# the million-store run (scale/run_at_scale.py), when its outputs are in the repository
WORLD = ROOT / "outputs" / "world"
world = None
if (WORLD / "run_log.json").exists():
    world = dict(log=json.loads((WORLD / "run_log.json").read_text()),
                 tables={p.stem: [{k: num(v) for k, v in r.items()} for r in csv.DictReader(open(p, newline=""))]
                         for p in sorted((WORLD / "tables").glob("*.csv"))},
                 sql={f.stem: f.read_text() for f in sorted((ROOT / "scale" / "sql" / "report").glob("*.sql"))})

DATA = dict(disc=disc, monthly=monthly, lorenz=lorenz, schema=schema, sample=sample, log=log, tests=test_lines, sql=sql,
            results=results, world=world)
blob = json.dumps(DATA, separators=(",", ":")).replace("</", "<\\/")
html = (ROOT / "demo" / "template.html").read_text().replace("__DATA__", blob)
(ROOT / "demo" / "index.html").write_text(html)
print(f"demo/index.html written: {len(html) / 1024:.0f} KB, {len(test_lines) - 2} tests embedded")
