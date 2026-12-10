"""Retail Sales Analysis: runs every query in sql/, saves the results and draws the charts.

Works on any retail data in the same five-table shape, for any number of stores, customers,
products, categories and years. Run from the project root:

    .venv/bin/python run_analysis.py                                  # the case-study data
    .venv/bin/python run_analysis.py --data my_data --out my_outputs  # your own CSVs
    .venv/bin/python run_analysis.py --config my_config.json          # other file or column names, rules

The config file is optional. config.json describes the case-study data; config.example.json
lists every setting.
"""
import argparse
import csv
import json
import sys
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter, PercentFormatter

ROOT = Path(__file__).parent
SQL = ROOT / "sql"
TABLES_ = ("fact_sales", "dim_customer", "dim_product", "dim_store", "dim_date")

ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
ap.add_argument("--config", help="JSON settings file (default: config.json if present)")
ap.add_argument("--data", help="folder with the five CSV files (overrides the config)")
ap.add_argument("--out", help="folder for tables and charts (default: outputs)")
args = ap.parse_args()

# config.json describes the case study, so it applies only when neither --config nor --data is given
cfg_path = Path(args.config) if args.config else ROOT / "config.json"
cfg = json.loads(cfg_path.read_text()) if (args.config or not args.data) and cfg_path.exists() else {}
base = cfg_path.parent if args.config else ROOT
data_dir = Path(args.data) if args.data else base / cfg.get("data_dir", "data/raw")
out = Path(args.out) if args.out else ROOT / "outputs"
TABLES, CHARTS = out / "tables", out / "charts"
TABLES.mkdir(parents=True, exist_ok=True)
CHARTS.mkdir(parents=True, exist_ok=True)
rules = cfg.get("rules", {})

# ---- load ----------------------------------------------------------------------
con = duckdb.connect()
con.execute("SET VARIABLE data_dir = ?", [str(data_dir.resolve())])
for t, name in cfg.get("files", {}).items():
    con.execute(f"SET VARIABLE file_{t} = ?", [name])
if "max_discount" in rules:
    con.execute("SET VARIABLE max_discount = ?", [float(rules["max_discount"])])
if "opening_hours" in rules:
    a, b = rules["opening_hours"]
    con.execute(f"SET VARIABLE open_from = TIME '{a}'")
    con.execute(f"SET VARIABLE open_to = TIME '{b}'")
con.execute((SQL / "00_load.sql").read_text())

# your column names -> the names the queries use
for t, mapping in cfg.get("columns", {}).items():
    for theirs, ours in mapping.items():
        con.execute(f'ALTER TABLE {t} RENAME COLUMN "{theirs}" TO {ours}')


def cols(t):
    return {r[0] for r in con.execute(f"DESCRIBE {t}").fetchall()}


REQUIRED = {
    "fact_sales": ["customer_key", "store_key", "product_key", "date_key", "quantity", "revenue"],
    "dim_product": ["product_key", "category", "unit_cost"],
    "dim_customer": ["customer_key"],
    "dim_store": ["store_key"],
    "dim_date": ["date_key", "date"],
}
missing = [f"{t}.{c}" for t, need in REQUIRED.items() for c in need if c not in cols(t)]
if missing:
    sys.exit("Missing required columns: " + ", ".join(missing) +
             "\nRename yours to these names with \"columns\" in the config (see config.example.json).")

# optional columns: derive or fill them so every query runs on any dataset
OPTIONAL = {
    "dim_date": [("year", "INTEGER", "YEAR(date)"), ("month", "INTEGER", "MONTH(date)"),
                 ("day_of_week", "INTEGER", "ISODOW(date)"), ("day_name", "VARCHAR", "DAYNAME(date)"),
                 ("is_weekend", "BOOLEAN", "ISODOW(date) >= 6"), ("is_holiday", "BOOLEAN", "FALSE")],
    "dim_product": [("product_name", "VARCHAR", "'Product ' || product_key"), ("subcategory", "VARCHAR", "category"),
                    ("brand", "VARCHAR", "'Unknown'"), ("list_price", "DOUBLE", "NULL")],
    "dim_customer": [("customer_name", "VARCHAR", "'Customer ' || customer_key"), ("segment", "VARCHAR", "'All'"),
                     ("city", "VARCHAR", "'Unknown'"), ("region", "VARCHAR", "'Unknown'"), ("joined_on", "DATE", "NULL")],
    "dim_store": [("store_name", "VARCHAR", "'Store ' || store_key"), ("store_type", "VARCHAR", "'Store'"),
                  ("city", "VARCHAR", "'Unknown'"), ("region", "VARCHAR", "'Unknown'"), ("opened_on", "DATE", "NULL")],
    "fact_sales": [("sale_id", "BIGINT", "rowid + 1"), ("discount_pct", "DOUBLE", "0"),
                   ("unit_price", "DOUBLE", "revenue / NULLIF(quantity * (1 - discount_pct), 0)"),
                   ("time_of_day", "TIME", "NULL"),
                   ("category", "VARCHAR", "(SELECT p.category FROM dim_product p WHERE p.product_key = fact_sales.product_key)")],
}
filled = []
for t, specs in OPTIONAL.items():
    for col, typ, expr in specs:
        if col not in cols(t):
            con.execute(f"ALTER TABLE {t} ADD COLUMN {col} {typ}")
            con.execute(f"UPDATE {t} SET {col} = {expr}")
            filled.append(f"{t}.{col}")
if filled:
    print("Filled optional columns not in the data: " + ", ".join(filled))
HAS_TIME = con.execute("SELECT COUNT(time_of_day) > 0 FROM fact_sales").fetchone()[0]

con.execute((SQL / "02_sales_view.sql").read_text())


def run(name):
    """Run one query file, save it as CSV, and return its rows as dicts."""
    cur = con.execute((SQL / f"{name}.sql").read_text())
    names = [d[0] for d in cur.description]
    rows = [dict(zip(names, r)) for r in cur.fetchall()]
    with open(TABLES / f"{name}.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(names)
        w.writerows([[r[c] for c in names] for r in rows])
    return rows


# 1. Integrity: every check must return zero before any KPI is trusted
checks = run("01_integrity_checks")
failed = [c for c in checks if c["bad_rows"] != 0]
print(f"Integrity: {len(checks) - len(failed)}/{len(checks)} checks returned 0")
if failed:
    sys.exit("Fix these before trusting any number:\n" + "\n".join(f"  {c['check_name']}: {c['bad_rows']} rows" for c in failed))

kpis = run("03_headline_kpis")
two_ways = run("04_kpi_two_ways")
cats = run("05_category_profit")
disc = run("06_discount_profit")
conc = run("07_customer_concentration")[0]
growth = run("08_growth")
drivers = run("09_growth_drivers")
when = run("10_when_people_shop")
stores = run("11_stores")

# Cross-check against totals the data's publisher declares, when the config lists them
exp = cfg.get("expected")
if exp:
    share = {c["category"]: c["revenue_share_pct"] for c in cats}
    assert share == exp["category_revenue_share_pct"], share
    assert growth[0]["revenue_prev_year"] == exp["first_month_revenue"], growth[0]
    assert growth[-1]["revenue_latest_year"] == exp["last_month_revenue"], growth[-1]
    print("Publisher's declared category shares and month totals reproduced")

# ---- charts: one finding per chart, the title states the finding --------------
INK, MUTED, GRID = "#1f2328", "#6e7781", "#d0d7de"
C24, C25, ACCENT, NEUTRAL = "#9ab4d8", "#1f5fa8", "#c2410c", "#b6bcc4"
plt.rcParams.update({
    "font.family": ["Helvetica Neue", "Arial", "DejaVu Sans"], "font.size": 10, "axes.edgecolor": GRID,
    "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False,
    "axes.spines.right": False, "axes.titleweight": "bold", "axes.titlesize": 12, "axes.titlelocation": "left",
    "axes.titlepad": 22,
})
money_k = FuncFormatter(lambda v, _: f"${v / 1000:,.0f}k" if abs(v) >= 10000 or v == 0 else f"${v / 1000:,.1f}k")
years = sorted(r["year"] for r in kpis if r["year"] is not None)
source = f"Source: {cfg.get('name', data_dir.name)}, {years[0]}" + (f"-{years[-1]}" if len(years) > 1 else "")
MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def subtitle(ax, text):
    ax.text(0, 1.02, text, transform=ax.transAxes, color=MUTED, fontsize=9.5, va="bottom")


def save(fig, name):
    fig.text(0.01, -0.04, source, color=MUTED, fontsize=7.5)
    fig.savefig(CHARTS / name, dpi=200, bbox_inches="tight")
    plt.close(fig)


def join(items):
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def last_point(key):
    r = [r for r in growth if r[key] is not None][-1]
    return r["month"], r[key]


def pct_word(v):
    return "Half" if 45 <= v <= 55 else f"{v:.0f}%"


# Chart 1: growth, latest year against the year before (months present in both)
fig, ax = plt.subplots(figsize=(8, 4.2))
months = [r["month"] for r in growth]
latest, prev = growth[0]["latest_year"], growth[0]["prev_year"]
both = [r for r in growth if r["revenue_prev_year"] is not None and r["revenue_latest_year"] is not None]
ax.plot(months, [r["revenue_latest_year"] for r in growth], color=C25, lw=2.6, marker="o", ms=4)
mx, my = last_point("revenue_latest_year")
ax.text(mx + 0.15, my, str(latest), color=C25, va="center", fontweight="bold")
if both:
    ax.plot(months, [r["revenue_prev_year"] for r in growth], color=C24, lw=2.2, marker="o", ms=4)
    mx, my = last_point("revenue_prev_year")
    ax.text(mx + 0.15, my, str(prev), color=C24, va="center", fontweight="bold")
    yoy = 100 * (sum(r["revenue_latest_year"] for r in both) / sum(r["revenue_prev_year"] for r in both) - 1)
    widened = len(both) > 2 and all(b["yoy_pct"] > a["yoy_pct"] for a, b in zip(both, both[1:]))
    ax.set_title(f"Revenue {'grew' if yoy >= 0 else 'fell'} {abs(yoy):.1f}% in {latest}"
                 + (", and the gap widened every month" if widened else ""))
    subtitle(ax, f"Monthly net revenue. Year-over-year growth went from {both[0]['yoy_pct']}% in {MON[both[0]['month'] - 1]} "
                 f"to {both[-1]['yoy_pct']}% in {MON[both[-1]['month'] - 1]}.")
else:
    ax.set_title(f"Monthly net revenue, {latest}")
    subtitle(ax, "Only one year in the data, so there is no year-over-year comparison.")
ax.set_xticks(months, [MON[m - 1] for m in months])
ax.yaxis.set_major_formatter(money_k)
top = max(v for r in growth for v in (r["revenue_prev_year"], r["revenue_latest_year"]) if v is not None)
ax.set_ylim(0, top * 1.08)
ax.grid(axis="y", color=GRID, lw=0.6)
ax.set_xlim(months[0] - 0.4, months[-1] + 0.8)
save(fig, "1_revenue_growth.png")

# Chart 2: revenue share vs profit share; highlight the category whose profit lags its revenue most
order = [c["category"] for c in cats]
by = {c["category"]: c for c in cats}
# label from exact values: rounding the already-rounded table figures can be off by one (32.53 -> 32.5 -> 32)
gp_total = sum(c["gross_profit"] for c in cats)
exact = {c["category"]: (100 * c["gross_profit"] / gp_total, 100 * c["gross_profit"] / c["revenue"]) for c in cats}
lag = max(order, key=lambda c: by[c]["revenue_share_pct"] - by[c]["profit_share_pct"])
gap = by[lag]["revenue_share_pct"] - by[lag]["profit_share_pct"]
hi = lag if gap >= 5 else None
fig, ax = plt.subplots(figsize=(8, max(3.2, 0.9 * len(order) + 0.6)))
y = range(len(order))
ax.barh([i + 0.2 for i in y], [by[c]["revenue_share_pct"] for c in order], height=0.38, color=NEUTRAL, label="Share of revenue")
ax.barh([i - 0.2 for i in y], [by[c]["profit_share_pct"] for c in order], height=0.38,
        color=[ACCENT if c == hi else C25 for c in order], label="Share of gross profit")
for i, c in enumerate(order):
    ax.text(by[c]["revenue_share_pct"] + 0.6, i + 0.2, f"{by[c]['revenue_share_pct']:.0f}% of revenue", va="center", color=MUTED, fontsize=9)
    ax.text(by[c]["profit_share_pct"] + 0.6, i - 0.2, f"{round(exact[c][0])}% of profit  ·  {round(exact[c][1])}% margin",
            va="center", color=INK, fontsize=9)
ax.set_yticks(list(y), order)
ax.invert_yaxis()
ax.set_xlim(0, max(max(by[c]["revenue_share_pct"], by[c]["profit_share_pct"]) for c in order) * 1.48)
ax.xaxis.set_major_formatter(PercentFormatter(decimals=0))
if hi:
    ax.set_title(f"{hi} brings {by[hi]['revenue_share_pct']:.0f}% of revenue but only {round(exact[hi][0])}% of gross profit")
    better = [c for c in order if by[c]["revenue"] < by[hi]["revenue"] and by[c]["gross_profit"] > by[hi]["gross_profit"]]
    subtitle(ax, (f"{join(better)} earn{'s' if len(better) == 1 else ''} more profit than {hi} on less revenue."
                  if better else f"{hi} has the lowest margin: {round(exact[hi][1])}%."))
else:
    ax.set_title("Each category's share of profit is close to its share of revenue")
    subtitle(ax, "Margins are similar across categories.")
ax.tick_params(axis="y", length=0)
save(fig, "2_revenue_vs_profit.png")

# Chart 3: discount depth vs margin; highlight the category with the worst margin at the deepest discount
fig, ax = plt.subplots(figsize=(8, 4.2))
levels = sorted({r["discount_pct"] for r in disc})
deep = levels[-1]
at_deep = [r for r in disc if r["discount_pct"] == deep]
worst = min(at_deep, key=lambda r: r["gross_margin_pct"])
hi3 = worst["category"] if len(levels) > 1 else None
for c in order:
    rows = sorted([r for r in disc if r["category"] == c], key=lambda r: r["discount_pct"])
    col = ACCENT if c == hi3 else NEUTRAL
    ax.plot([r["discount_pct"] * 100 for r in rows], [r["gross_margin_pct"] for r in rows], color=col,
            lw=2.6 if c == hi3 else 1.8, marker="o", ms=4)
    ax.text(deep * 100 + 1, rows[-1]["gross_margin_pct"], c, color=ACCENT if c == hi3 else MUTED, va="center", fontsize=9,
            fontweight="bold" if c == hi3 else "normal")
ax.axhline(0, color=INK, lw=0.8)
ax.set_xticks([l * 100 for l in levels], [f"{l * 100:.0f}%" for l in levels])
ax.yaxis.set_major_formatter(PercentFormatter(decimals=0))
ax.set_xlabel("Discount on the line")
ax.set_ylabel("Gross margin")
ax.set_xlim(-1, max(deep * 100, 1) * 1.27)
ax.grid(axis="y", color=GRID, lw=0.6)
if len(levels) == 1:
    ax.set_title("No discounts in this data")
elif worst["gross_profit"] < 0:
    ax.set_title(f"A {deep * 100:.0f}% discount turns {hi3} into a loss")
    subtitle(ax, f"Gross margin by discount depth. {worst['sales_lines']:,} {hi3} lines at {deep * 100:.0f}% off lost "
                 f"${-worst['gross_profit']:,.0f} in total.")
else:
    ax.set_title(f"Every category stays profitable even at {deep * 100:.0f}% off")
    subtitle(ax, f"Gross margin by discount depth. The thinnest is {hi3} at {worst['gross_margin_pct']}%.")
save(fig, "3_discount_vs_margin.png")

# Chart 4: customer concentration (Lorenz-style)
rev = sorted([r[0] for r in con.execute("SELECT SUM(revenue) FROM sales GROUP BY customer_key").fetchall()], reverse=True)
total, run_sum, xs, ys = sum(rev), 0, [0], [0]
for i, v in enumerate(rev, 1):
    run_sum += v
    xs.append(100 * i / len(rev))
    ys.append(100 * run_sum / total)
n_all = conc["customers"]
fig, ax = plt.subplots(figsize=(8, 4.2))
ax.plot(xs, ys, color=C25, lw=2.6)
ax.plot([0, 100], [0, 100], color=GRID, lw=1, ls="--")
ax.scatter([10], [conc["top_10pct_share"]], color=ACCENT, zorder=3)
ax.annotate(f"Top 10% of customers = {conc['top_10pct_share']}% of revenue", (10, conc["top_10pct_share"]),
            xytext=(22, conc["top_10pct_share"] - 16), color=INK, fontsize=9.5, arrowprops=dict(arrowstyle="-", color=MUTED))
if int(n_all * 0.01) >= 1:
    ax.scatter([1], [conc["top_1pct_share"]], color=ACCENT, zorder=3)
    ax.annotate(f"Top 1% ({int(n_all * 0.01):,} customers) = {conc['top_1pct_share']}%", (1, conc["top_1pct_share"]),
                xytext=(8, conc["top_1pct_share"] - 4), color=INK, fontsize=9.5, arrowprops=dict(arrowstyle="-", color=MUTED))
ax.xaxis.set_major_formatter(PercentFormatter(decimals=0))
ax.yaxis.set_major_formatter(PercentFormatter(decimals=0))
ax.set_xlabel("Customers, ranked by revenue")
ax.set_ylabel("Cumulative share of revenue")
ax.set_xlim(0, 100)
ax.set_ylim(0, 102)
ax.grid(color=GRID, lw=0.6)
ax.set_title(f"{pct_word(conc['top_10pct_share'])} of all revenue comes from {int(n_all * 0.10):,} of {n_all:,} customers")
subtitle(ax, f"The bottom half of customers bring {conc['bottom_50pct_share']}% of revenue.")
save(fig, "4_customer_concentration.png")

# Chart 5: when people shop (day x hour heatmap, or by day when the data has no times)
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
day_rev = [sum(r["revenue"] for r in when if r["day_of_week"] == d) for d in range(1, 8)]
busiest = max(range(7), key=lambda i: day_rev[i])
DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
if busiest >= 4:  # a Friday or weekend peak, measured against an ordinary weekday
    lift = 100 * (day_rev[busiest] / (sum(day_rev[:4]) / 4) - 1)
    first = f"{DAY_NAMES[busiest]} takes {lift:.0f}% more than an average Monday–Thursday"
else:
    others = [day_rev[i] for i in range(7) if i != busiest]
    lift = 100 * (day_rev[busiest] / (sum(others) / len(others)) - 1)
    first = f"{DAY_NAMES[busiest]} is the busiest day, {lift:.0f}% above the average of the other six"
note = rules.get("hours_note", "")
if HAS_TIME:
    hrs = sorted({r["hour"] for r in when if r["hour"] is not None})
    hours = list(range(hrs[0], hrs[-1] + 1))
    grid = [[0] * len(hours) for _ in DAYS]
    for r in when:
        if r["hour"] is not None:
            grid[r["day_of_week"] - 1][r["hour"] - hours[0]] = r["revenue"]
    fig, ax = plt.subplots(figsize=(8, 3.8))
    im = ax.imshow(grid, cmap="Blues", aspect="auto")
    ax.set_xticks(range(len(hours)), [f"{h}:00" for h in hours], fontsize=8.5 if len(hours) <= 14 else 7)
    ax.set_yticks(range(len(DAYS)), DAYS)
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    cb = fig.colorbar(im, ax=ax, fraction=0.03, pad=0.02, format=money_k)
    cb.outline.set_visible(False)
    cb.ax.tick_params(labelsize=8, colors=MUTED)
    wk = con.execute("""SELECT AVG(revenue) FILTER (WHERE HOUR(time_of_day) BETWEEN 17 AND 19),
                              AVG(revenue) FILTER (WHERE HOUR(time_of_day) BETWEEN 11 AND 16)
                       FROM sales WHERE day_of_week <= 5""").fetchone()
    evening = wk[0] is not None and wk[1] is not None and wk[0] > wk[1]
    ax.set_title(first + ("; weekday evenings sell bigger" if evening else ""), pad=40)
    line = (f"A weekday line at 5-8pm averages \\${wk[0]:.0f}, against \\${wk[1]:.0f} at 11am-5pm."
            if wk[0] is not None and wk[1] is not None else "")
    subtitle(ax, f"Net revenue by day and hour, all years. {line}" + (f"\n{note}" if note else ""))
else:
    fig, ax = plt.subplots(figsize=(8, 3.8))
    ax.bar(DAYS, day_rev, color=[ACCENT if i == busiest else C25 for i in range(7)])
    ax.yaxis.set_major_formatter(money_k)
    ax.grid(axis="y", color=GRID, lw=0.6)
    ax.set_title(first)
    subtitle(ax, "Net revenue by day of week, all years. The data has no sale times, so there is no hourly view.")
save(fig, "5_when_people_shop.png")

print(f"Tables in {TABLES}, charts in {CHARTS}")
for r in two_ways:
    print(f"  {r['kpi']:<70} {r['value']}")
