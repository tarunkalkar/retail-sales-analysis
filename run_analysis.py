"""Retail Sales Analysis: runs every query in sql/, saves the results and draws the charts.

Run from the project root:  .venv/bin/python run_analysis.py
Data: Misata Studio "Retail star schema" (synthetic, CC0), in data/raw/.
"""
import csv
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter, PercentFormatter

ROOT = Path(__file__).parent
SQL, TABLES, CHARTS = ROOT / "sql", ROOT / "outputs" / "tables", ROOT / "outputs" / "charts"
TABLES.mkdir(parents=True, exist_ok=True)
CHARTS.mkdir(parents=True, exist_ok=True)

con = duckdb.connect()
con.execute((SQL / "00_load.sql").read_text())
con.execute((SQL / "02_sales_view.sql").read_text())


def run(name):
    """Run one query file, save it as CSV, and return its rows as dicts."""
    cur = con.execute((SQL / f"{name}.sql").read_text())
    cols = [d[0] for d in cur.description]
    rows = [dict(zip(cols, r)) for r in cur.fetchall()]
    with open(TABLES / f"{name}.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        w.writerows([[r[c] for c in cols] for r in rows])
    return rows


# 1. Integrity: every check must return zero before any KPI is trusted
checks = run("01_integrity_checks")
failed = [c for c in checks if c["bad_rows"] != 0]
print(f"Integrity: {len(checks) - len(failed)}/{len(checks)} checks returned 0")
assert not failed, failed

kpis = run("03_headline_kpis")
two_ways = run("04_kpi_two_ways")
cats = run("05_category_profit")
disc = run("06_discount_profit")
conc = run("07_customer_concentration")[0]
growth = run("08_growth")
drivers = run("09_growth_drivers")
when = run("10_when_people_shop")
stores = run("11_stores")

# Cross-check against the totals the publisher declares (Misata dataset page)
share = {c["category"]: c["revenue_share_pct"] for c in cats}
assert share == {"Electronics": 42.0, "Home": 26.0, "Apparel": 20.0, "Grocery": 12.0}, share
assert growth[0]["revenue_2024"] == 82000 and growth[11]["revenue_2025"] == 148000
print("Publisher's declared category shares and month totals reproduced")

# ---- charts: one finding per chart, the title states the finding --------------
INK, MUTED, GRID = "#1f2328", "#6e7781", "#d0d7de"
C24, C25, ACCENT, NEUTRAL = "#9ab4d8", "#1f5fa8", "#c2410c", "#b6bcc4"
plt.rcParams.update({
    "font.family": "Helvetica Neue", "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": MUTED,
    "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False,
    "axes.titleweight": "bold", "axes.titlesize": 12, "axes.titlelocation": "left", "axes.titlepad": 22,
})
money_k = FuncFormatter(lambda v, _: f"${v / 1000:,.0f}k")


def subtitle(ax, text):
    ax.text(0, 1.02, text, transform=ax.transAxes, color=MUTED, fontsize=9.5, va="bottom")


def save(fig, name):
    fig.text(0.01, -0.04, "Source: Misata Studio retail star schema (synthetic data), 2024-2025",
             color=MUTED, fontsize=7.5)
    fig.savefig(CHARTS / name, dpi=200, bbox_inches="tight")
    plt.close(fig)


# Chart 1: growth
tot = {r["year"]: r for r in kpis}
yoy = 100 * (tot[2025]["net_revenue"] / tot[2024]["net_revenue"] - 1)
fig, ax = plt.subplots(figsize=(8, 4.2))
months = [r["month"] for r in growth]
ax.plot(months, [r["revenue_2024"] for r in growth], color=C24, lw=2.2, marker="o", ms=4, label="2024")
ax.plot(months, [r["revenue_2025"] for r in growth], color=C25, lw=2.6, marker="o", ms=4, label="2025")
ax.set_xticks(months, ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"])
ax.yaxis.set_major_formatter(money_k)
ax.set_ylim(0, 160000)
ax.grid(axis="y", color=GRID, lw=0.6)
ax.set_title(f"Revenue grew {yoy:.1f}% in 2025, and the gap widened every month")
subtitle(ax, f"Monthly net revenue. Year-over-year growth rose from {growth[0]['yoy_pct']}% in January "
             f"to {growth[11]['yoy_pct']}% in December.")
ax.text(12.15, growth[11]["revenue_2025"], "2025", color=C25, va="center", fontweight="bold")
ax.text(12.15, growth[11]["revenue_2024"], "2024", color=C24, va="center", fontweight="bold")
ax.set_xlim(0.6, 12.8)
save(fig, "1_revenue_growth.png")

# Chart 2: revenue share vs profit share
order = ["Electronics", "Home", "Apparel", "Grocery"]
by = {c["category"]: c for c in cats}
# label from exact values: rounding the already-rounded table figures can be off by one (32.53 -> 32.5 -> 32)
gp_total = sum(c["gross_profit"] for c in cats)
exact = {c["category"]: (100 * c["gross_profit"] / gp_total, 100 * c["gross_profit"] / c["revenue"]) for c in cats}
fig, ax = plt.subplots(figsize=(8, 4.2))
y = range(len(order))
ax.barh([i + 0.2 for i in y], [by[c]["revenue_share_pct"] for c in order], height=0.38, color=NEUTRAL, label="Share of revenue")
ax.barh([i - 0.2 for i in y], [by[c]["profit_share_pct"] for c in order], height=0.38,
        color=[ACCENT if c == "Electronics" else C25 for c in order], label="Share of gross profit")
for i, c in enumerate(order):
    ax.text(by[c]["revenue_share_pct"] + 0.6, i + 0.2, f"{by[c]['revenue_share_pct']:.0f}% of revenue", va="center", color=MUTED, fontsize=9)
    ax.text(by[c]["profit_share_pct"] + 0.6, i - 0.2, f"{round(exact[c][0])}% of profit  ·  {round(exact[c][1])}% margin",
            va="center", color=INK, fontsize=9)
ax.set_yticks(list(y), order)
ax.invert_yaxis()
ax.set_xlim(0, 62)
ax.xaxis.set_major_formatter(PercentFormatter(decimals=0))
ax.set_title("Electronics brings 42% of revenue but only 26% of gross profit")
subtitle(ax, "Home and Apparel earn more profit than Electronics on less revenue.")
ax.tick_params(axis="y", length=0)
save(fig, "2_revenue_vs_profit.png")

# Chart 3: discount depth vs margin
fig, ax = plt.subplots(figsize=(8, 4.2))
levels = sorted({r["discount_pct"] for r in disc})
for c in order:
    rows = sorted([r for r in disc if r["category"] == c], key=lambda r: r["discount_pct"])
    col = ACCENT if c == "Electronics" else NEUTRAL
    ax.plot([r["discount_pct"] * 100 for r in rows], [r["gross_margin_pct"] for r in rows], color=col,
            lw=2.6 if c == "Electronics" else 1.8, marker="o", ms=4)
    ax.text(31, rows[-1]["gross_margin_pct"], c, color=ACCENT if c == "Electronics" else MUTED, va="center", fontsize=9,
            fontweight="bold" if c == "Electronics" else "normal")
ax.axhline(0, color=INK, lw=0.8)
ax.set_xticks([l * 100 for l in levels], [f"{l * 100:.0f}%" for l in levels])
ax.yaxis.set_major_formatter(PercentFormatter(decimals=0))
ax.set_xlabel("Discount on the line")
ax.set_ylabel("Gross margin")
ax.set_xlim(-1, 38)
ax.grid(axis="y", color=GRID, lw=0.6)
e30 = next(r for r in disc if r["category"] == "Electronics" and r["discount_pct"] == 0.3)
ax.set_title("A 30% discount turns Electronics into a loss")
subtitle(ax, f"Gross margin by discount depth. {e30['sales_lines']} Electronics lines at 30% off lost "
             f"${-e30['gross_profit']:,.0f} in total.")
save(fig, "3_discount_vs_margin.png")

# Chart 4: customer concentration (Lorenz-style)
rev = sorted([r[0] for r in con.execute("SELECT SUM(revenue) FROM sales GROUP BY customer_key").fetchall()], reverse=True)
total, run_sum, xs, ys = sum(rev), 0, [0], [0]
for i, v in enumerate(rev, 1):
    run_sum += v
    xs.append(100 * i / len(rev))
    ys.append(100 * run_sum / total)
fig, ax = plt.subplots(figsize=(8, 4.2))
ax.plot(xs, ys, color=C25, lw=2.6)
ax.plot([0, 100], [0, 100], color=GRID, lw=1, ls="--")
ax.scatter([10], [conc["top_10pct_share"]], color=ACCENT, zorder=3)
ax.annotate(f"Top 10% of customers = {conc['top_10pct_share']}% of revenue", (10, conc["top_10pct_share"]),
            xytext=(22, conc["top_10pct_share"] - 16), color=INK, fontsize=9.5, arrowprops=dict(arrowstyle="-", color=MUTED))
ax.scatter([1], [conc["top_1pct_share"]], color=ACCENT, zorder=3)
ax.annotate(f"Top 1% (20 customers) = {conc['top_1pct_share']}%", (1, conc["top_1pct_share"]),
            xytext=(8, conc["top_1pct_share"] - 4), color=INK, fontsize=9.5, arrowprops=dict(arrowstyle="-", color=MUTED))
ax.xaxis.set_major_formatter(PercentFormatter(decimals=0))
ax.yaxis.set_major_formatter(PercentFormatter(decimals=0))
ax.set_xlabel("Customers, ranked by revenue")
ax.set_ylabel("Cumulative share of revenue")
ax.set_xlim(0, 100)
ax.set_ylim(0, 102)
ax.grid(color=GRID, lw=0.6)
ax.set_title("Half of all revenue comes from 200 of 2,000 customers")
subtitle(ax, f"The bottom half of customers bring {conc['bottom_50pct_share']}% of revenue.")
save(fig, "4_customer_concentration.png")

# Chart 5: day x hour heatmap
days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
hours = list(range(9, 21))
grid = [[0] * len(hours) for _ in days]
for r in when:
    grid[r["day_of_week"] - 1][r["hour"] - 9] = r["revenue"]
fig, ax = plt.subplots(figsize=(8, 3.8))
im = ax.imshow(grid, cmap="Blues", aspect="auto")
ax.set_xticks(range(len(hours)), [f"{h}:00" for h in hours], fontsize=8.5)
ax.set_yticks(range(len(days)), days)
ax.tick_params(length=0)
for s in ax.spines.values():
    s.set_visible(False)
cb = fig.colorbar(im, ax=ax, fraction=0.03, pad=0.02, format=money_k)
cb.outline.set_visible(False)
cb.ax.tick_params(labelsize=8, colors=MUTED)
sat = sum(grid[5])
avg_weekday = sum(sum(grid[i]) for i in range(4)) / 4
wk = con.execute("""SELECT AVG(revenue) FILTER (WHERE HOUR(time_of_day) BETWEEN 17 AND 19),
                          AVG(revenue) FILTER (WHERE HOUR(time_of_day) BETWEEN 11 AND 16)
                   FROM sales WHERE day_of_week <= 5""").fetchone()
ax.set_title(f"Saturday takes {100 * (sat / avg_weekday - 1):.0f}% more than a Monday-Thursday; weekday evenings sell bigger", pad=40)
subtitle(ax, f"Net revenue by day and hour, both years. A weekday line at 5-8pm averages \\${wk[0]:.0f}, "
             f"against \\${wk[1]:.0f} at 11am-5pm.\nStores open 09:00-21:00; Sundays 10:00-18:00.")
save(fig, "5_when_people_shop.png")

print("Tables in outputs/tables, charts in outputs/charts")
for r in two_ways:
    print(f"  {r['kpi']:<52} {r['value']}")
