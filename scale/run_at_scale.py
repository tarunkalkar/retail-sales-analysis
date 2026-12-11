"""Retail Sales Analysis at scale: the same questions for up to a million stores worldwide.

run_analysis.py reads every sales line into memory and checks the whole dataset at once.
That suits one shop or a few hundred stores. This script is the same analysis for a chain
of any size, in any number of countries and currencies:

  1. The sales lines live in a data lake: Parquet files, one folder per store business day
     (sales/sale_date=YYYY-MM-DD/). Each store's day is in its own local time and currency.
  2. Each day is read once. Its lines are checked one by one; a bad line is set aside with
     its reasons instead of stopping the run. The clean lines are folded into five small
     daily summaries (scale/sql/day_summaries.sql), converted to one reporting currency.
  3. Every question is answered from the summaries (scale/sql/report/), never from the raw
     lines again. A rerun only processes days that are new or whose files changed.

    .venv/bin/python scale/run_at_scale.py --lake world_lake --out outputs/world

The lake holds dim_store.parquet, dim_product.parquet, dim_customer.parquet, an optional
fx_rates.parquet and the sales/ folders; scale/to_lake.py builds one from the five CSVs
and scale/generate_world.py makes a synthetic one of any size.
"""
import argparse
import csv
import hashlib
import json
import re
import shutil
import sys
import time
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

HERE = Path(__file__).resolve().parent
SQL = HERE / "sql"
SUMMARIES = ("store_day", "store_visits", "discounts", "hours", "customer_day")


def fingerprint(paths):
    """Name, size and modified time of each file: changes when a file is replaced or rewritten."""
    h = hashlib.sha256()
    for p in sorted(paths):
        st = p.stat()
        h.update(f"{p.name}:{st.st_size}:{st.st_mtime_ns};".encode())
    return h.hexdigest()[:16]


def summary_blocks():
    blocks, name = {}, None
    for line in (SQL / "day_summaries.sql").read_text().splitlines():
        m = re.match(r"-- summary: (\w+)", line)
        if m:
            name = m.group(1)
            blocks[name] = []
        elif name:
            blocks[name].append(line)
    return {k: "\n".join(v).strip().rstrip(";") for k, v in blocks.items()}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--lake", required=True, help="the data lake folder")
    ap.add_argument("--out", required=True, help="folder for tables, charts and the run log")
    ap.add_argument("--work", help="folder for the daily summaries (default: <out>/state)")
    ap.add_argument("--currency", default="USD", help="reporting currency (default USD)")
    ap.add_argument("--max-discount", type=float, help="deepest discount allowed, such as 0.3")
    ap.add_argument("--opening-hours", nargs=2, metavar=("FROM", "TO"),
                    help="opening hours for stores without their own, such as 09:00 21:00")
    ap.add_argument("--max-reject-pct", type=float, default=0.5,
                    help="hold back a day when more than this share of its lines is rejected (default 0.5)")
    ap.add_argument("--top-stores", type=int, default=50, help="rows in the store league table (default 50)")
    ap.add_argument("--threads", type=int, help="DuckDB threads (default: all cores)")
    ap.add_argument("--memory-limit", help="DuckDB memory limit, such as 8GB")
    ap.add_argument("--rebuild", action="store_true", help="process every day again")
    ap.add_argument("--name", default="", help="data name for chart source lines")
    a = ap.parse_args()

    lake, out = Path(a.lake), Path(a.out)
    work = Path(a.work) if a.work else out / "state"
    tables, charts = out / "tables", out / "charts"
    for d in (tables, charts, work):
        d.mkdir(parents=True, exist_ok=True)
    t_start = time.time()

    con = duckdb.connect()
    if a.threads:
        con.execute(f"SET threads = {a.threads}")
    if a.memory_limit:
        con.execute(f"SET memory_limit = '{a.memory_limit}'")
    con.execute("SET preserve_insertion_order = false")
    con.execute("SET VARIABLE currency = ?", [a.currency])
    if a.max_discount is not None:
        con.execute("SET VARIABLE max_discount = ?", [a.max_discount])
    if a.opening_hours:
        con.execute(f"SET VARIABLE open_from = TIME '{a.opening_hours[0]}'")
        con.execute(f"SET VARIABLE open_to = TIME '{a.opening_hours[1]}'")
    con.execute("SET VARIABLE top_stores = ?", [a.top_stores])

    # ---- dimensions: load once, fill optional columns, refuse duplicate keys -------------
    dims = {t: lake / f"{t}.parquet" for t in ("dim_store", "dim_product", "dim_customer")}
    missing = [p.name for p in dims.values() if not p.exists()]
    if missing:
        sys.exit(f"Missing in {lake}: {', '.join(missing)}")
    for t, p in dims.items():
        con.execute(f"CREATE TABLE {t} AS SELECT * FROM read_parquet('{p}')")
    fx_file = lake / "fx_rates.parquet"
    if fx_file.exists():
        con.execute(f"CREATE TABLE fx_rates AS SELECT CAST(date AS DATE) AS date, currency, rate FROM read_parquet('{fx_file}')")
    else:
        con.execute("CREATE TABLE fx_rates (date DATE, currency VARCHAR, rate DOUBLE)")

    def cols(t):
        return {r[0] for r in con.execute(f"DESCRIBE {t}").fetchall()}

    required = {"dim_store": ["store_key"], "dim_product": ["product_key", "category", "unit_cost"],
                "dim_customer": ["customer_key"]}
    miss = [f"{t}.{c}" for t, need in required.items() for c in need if c not in cols(t)]
    if miss:
        sys.exit("Missing required columns: " + ", ".join(miss))
    optional = {
        "dim_store": [("store_name", "VARCHAR", "'Store ' || store_key"), ("store_type", "VARCHAR", "'Store'"),
                      ("country", "VARCHAR", "'Unknown'"), ("country_name", "VARCHAR", "country"),
                      ("continent", "VARCHAR", "'Unknown'"), ("currency", "VARCHAR", f"'{a.currency}'"),
                      ("timezone", "VARCHAR", "NULL"), ("opened_on", "DATE", "NULL"), ("closed_on", "DATE", "NULL"),
                      ("opens_at", "TIME", "NULL"), ("closes_at", "TIME", "NULL")],
        "dim_customer": [("joined_on", "DATE", "NULL")],
    }
    for t, specs in optional.items():
        for col, typ, expr in specs:
            if col not in cols(t):
                con.execute(f"ALTER TABLE {t} ADD COLUMN {col} {typ}")
                con.execute(f"UPDATE {t} SET {col} = {expr}")
    con.execute(f"UPDATE dim_store SET currency = '{a.currency}' WHERE currency IS NULL")
    dup = con.execute("""SELECT 'dim_store' FROM dim_store GROUP BY store_key HAVING COUNT(*) > 1
                         UNION ALL SELECT 'dim_product' FROM dim_product GROUP BY product_key HAVING COUNT(*) > 1
                         UNION ALL SELECT 'dim_customer' FROM dim_customer GROUP BY customer_key HAVING COUNT(*) > 1
                         UNION ALL SELECT 'fx_rates' FROM fx_rates GROUP BY date, currency HAVING COUNT(*) > 1
                         LIMIT 1""").fetchall()
    if dup:
        sys.exit(f"{dup[0][0]} has duplicated keys. Fix the dimension before any day is processed.")
    n_stores, n_countries, n_currencies = con.execute(
        "SELECT COUNT(*), COUNT(DISTINCT country), COUNT(DISTINCT currency) FROM dim_store").fetchone()

    # ---- which days are new or changed ----------------------------------------------------
    manifest_path = work / "manifest.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {"dims": None, "days": {}}
    dims_fp = fingerprint([*dims.values(), *([fx_file] if fx_file.exists() else [])])
    if manifest["dims"] != dims_fp or a.rebuild:
        if manifest["days"]:
            print("Dimensions or exchange rates changed: every day is processed again" if not a.rebuild else "Rebuilding every day")
        manifest = {"dims": dims_fp, "days": {}}
        for s in (*SUMMARIES, "rejects"):
            shutil.rmtree(work / s, ignore_errors=True)
    days = {}
    for folder in sorted((lake / "sales").glob("sale_date=*")):
        files = sorted(folder.glob("*.parquet"))
        if files:
            days[folder.name.split("=", 1)[1]] = (files, fingerprint(files))
    gone = [d for d in manifest["days"] if d not in days]
    for d in gone:
        for s in (*SUMMARIES, "rejects"):
            shutil.rmtree(work / s / f"sale_date={d}", ignore_errors=True)
        del manifest["days"][d]
    todo = [d for d, (_, fp) in days.items() if manifest["days"].get(d, {}).get("files") != fp]
    print(f"{n_stores:,} stores, {n_countries} countries, {n_currencies} currencies; "
          f"{len(days)} days in the lake, {len(todo)} to process, {len(days) - len(todo)} unchanged"
          + (f", {len(gone)} removed" if gone else ""))

    # ---- process each day once --------------------------------------------------------------
    checks_sql = (SQL / "day_checks.sql").read_text()
    blocks = summary_blocks()
    for d in todo:
        t0 = time.time()
        files, fp = days[d]
        src = "[" + ", ".join(f"'{f}'" for f in files) + "]"
        # filename and file_row_number say where each line arrived, so a resent line keeps its first copy
        con.execute(f"CREATE OR REPLACE TEMP VIEW day_src AS SELECT * FROM read_parquet({src}, union_by_name = true, "
                    f"filename = true, file_row_number = true)")
        have = {r[0] for r in con.execute("DESCRIBE day_src").fetchall()}
        need = ["store_key", "customer_key", "product_key", "quantity", "revenue"]
        lost = [c for c in need if c not in have]
        if lost:
            sys.exit(f"{d}: the sales files lack {', '.join(lost)}")
        disc = "discount_pct" if "discount_pct" in have else "0.0"
        fill = {
            "sale_id": "sale_id" if "sale_id" in have else "ROW_NUMBER() OVER ()",
            "time_of_day": "CAST(time_of_day AS TIME)" if "time_of_day" in have else "NULL::TIME",
            "discount_pct": f"CAST({disc} AS DOUBLE)",
            "unit_price": "unit_price" if "unit_price" in have else f"revenue / NULLIF(quantity * (1 - {disc}), 0)",
            "category": "category" if "category" in have else "NULL::VARCHAR",
            "unit_cost": "CAST(unit_cost AS DOUBLE)" if "unit_cost" in have else "NULL::DOUBLE",
        }
        con.execute(f"""CREATE OR REPLACE TEMP TABLE day_raw AS
                        SELECT struct_pack(f := filename, r := file_row_number) AS _row, store_key, customer_key, product_key, quantity, revenue,
                               {', '.join(f'{v} AS {k}' for k, v in fill.items())} FROM day_src""")
        con.execute(f"SET VARIABLE sale_date = DATE '{d}'")
        con.execute(checks_sql)
        n, bad = con.execute("SELECT COUNT(*), COUNT(*) FILTER (WHERE len(reasons) > 0) FROM day_checked").fetchone()
        for s in (*SUMMARIES, "rejects"):
            shutil.rmtree(work / s / f"sale_date={d}", ignore_errors=True)
        held = n > 0 and 100 * bad / n > a.max_reject_pct
        if bad:
            (work / "rejects" / f"sale_date={d}").mkdir(parents=True, exist_ok=True)
            con.execute(f"COPY (SELECT * FROM day_checked WHERE len(reasons) > 0) "
                        f"TO '{work / 'rejects' / f'sale_date={d}' / 'part.parquet'}' (FORMAT parquet)")
        if not held:
            for s in SUMMARIES:
                (work / s / f"sale_date={d}").mkdir(parents=True, exist_ok=True)
                con.execute(f"COPY ({blocks[s]}) TO '{work / s / f'sale_date={d}' / 'part.parquet'}' (FORMAT parquet)")
        secs = time.time() - t0
        manifest["days"][d] = {"files": fp, "lines": n, "rejected": bad, "status": "held back" if held else "ok",
                               "seconds": round(secs, 2)}
        manifest_path.write_text(json.dumps(manifest, indent=1))
        print(f"  {d}: {n:,} lines, {bad:,} rejected, {'HELD BACK' if held else 'summarised'} in {secs:.1f}s")

    ok = [d for d, m in manifest["days"].items() if m["status"] == "ok"]
    held_days = [d for d, m in manifest["days"].items() if m["status"] != "ok"]
    if not ok:
        sys.exit("No day passed its checks, so there is nothing to report.")
    if held_days:
        print(f"Held back (too many rejected lines, see rejects/): {', '.join(held_days)}")

    # ---- answer every question from the summaries ------------------------------------------
    t_rep = time.time()
    for s in SUMMARIES:
        con.execute(f"CREATE OR REPLACE VIEW {s} AS SELECT * FROM read_parquet('{work / s}/*/*.parquet', "
                    f"hive_partitioning = true, hive_types = {{'sale_date': DATE}})")
    rej = list((work / "rejects").glob("*/*.parquet"))
    if rej:
        con.execute(f"CREATE OR REPLACE VIEW rejects AS SELECT * FROM read_parquet('{work / 'rejects'}/*/*.parquet', "
                    f"hive_partitioning = true, hive_types = {{'sale_date': DATE}})")
    else:
        con.execute("CREATE OR REPLACE VIEW rejects AS SELECT []::VARCHAR[] AS reasons WHERE FALSE")

    def save(name, cur):
        names = [x[0] for x in cur.description]
        rows = [dict(zip(names, r)) for r in cur.fetchall()]
        with open(tables / f"{name}.csv", "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(names)
            w.writerows([[r[c] for c in names] for r in rows])
        return rows

    day_rows = [(d, m["lines"], m["rejected"], m["status"]) for d, m in sorted(manifest["days"].items())]
    with open(tables / "00_days.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["sale_date", "lines", "rejected_lines", "status"])
        w.writerows(day_rows)
    res = {}
    for f in sorted((SQL / "report").glob("*.sql")):
        res[f.stem] = save(f.stem, con.execute(f.read_text()))
    rep_secs = time.time() - t_rep

    draw_charts(res, charts, a.currency, a.name or lake.name)

    lines = sum(m["lines"] for m in manifest["days"].values())
    rejected = sum(m["rejected"] for m in manifest["days"].values())
    lake_bytes = sum(p.stat().st_size for p in (lake / "sales").rglob("*.parquet"))
    work_bytes = sum(p.stat().st_size for s in SUMMARIES for p in (work / s).rglob("*.parquet"))
    day_secs = [manifest["days"][d]["seconds"] for d in todo]
    log = {
        "stores": n_stores, "countries": n_countries, "currencies": n_currencies, "reporting_currency": a.currency,
        "days": len(days), "days_processed_this_run": len(todo), "days_held_back": held_days,
        "sales_lines": lines, "rejected_lines": rejected,
        "lake_sales_mb": round(lake_bytes / 1e6, 1), "summaries_mb": round(work_bytes / 1e6, 1),
        "seconds_per_day_processed": round(sum(day_secs) / len(day_secs), 1) if day_secs else None,
        "report_seconds": round(rep_secs, 1), "total_seconds": round(time.time() - t_start, 1),
    }
    (out / "run_log.json").write_text(json.dumps(log, indent=1) + "\n")
    print(f"{lines:,} lines in {len(days)} days, {rejected:,} rejected; report from the summaries in {rep_secs:.1f}s")
    print(f"Tables in {tables}, charts in {charts}")


def draw_charts(res, charts, currency, name):
    INK, MUTED, GRID = "#1f2328", "#6e7781", "#d0d7de"
    C25, ACCENT, NEUTRAL, GOOD = "#1f5fa8", "#c2410c", "#b6bcc4", "#2f855a"
    plt.rcParams.update({
        "font.family": ["Helvetica Neue", "Arial", "DejaVu Sans"], "font.size": 10, "axes.edgecolor": GRID,
        "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False,
        "axes.spines.right": False, "axes.titleweight": "bold", "axes.titlesize": 12, "axes.titlelocation": "left",
        "axes.titlepad": 22,
    })
    sym = "\\$" if currency == "USD" else currency + " "

    def money(v):
        a = abs(v)
        if a == 0:
            return sym + "0"
        s = (f"{a / 1e9:,.2f}bn" if a >= 1e9 else f"{a / 1e6:,.0f}m" if a >= 1e8 else f"{a / 1e6:,.1f}m" if a >= 1e6
             else f"{a / 1e3:,.0f}k")
        return ("−" if v < 0 else "") + sym + s

    def finish(fig, ax, file, subtitle):
        ax.text(0, 1.02, subtitle, transform=ax.transAxes, color=MUTED, fontsize=9.5, va="bottom")
        fig.text(0.01, -0.04, f"Source: {name}. Amounts in {currency}.", color=MUTED, fontsize=7.5)
        fig.savefig(charts / file, dpi=200, bbox_inches="tight")
        plt.close(fig)

    # Chart 1: the growth bridge, as a waterfall
    b = {r["step"]: r for r in res["13_growth_bridge"]}
    if b[1]["revenue"]:
        labels = ["Previous\nyear", "Like-for-like\nstores", "New\nstores", "Closed\nstores", "Exchange\nrates", "Latest\nyear"]
        vals = [b[i]["revenue"] for i in range(1, 7)]
        fig, ax = plt.subplots(figsize=(8, 4.2))
        level = 0
        for i, v in enumerate(vals):
            if i in (0, 5):
                ax.bar(i, v, color=C25, width=0.62)
                ax.text(i, v, money(v), ha="center", va="bottom", fontsize=9, color=INK, fontweight="bold")
                level = v
            else:
                bottom = level if v >= 0 else level + v
                ax.bar(i, abs(v), bottom=bottom, color=GOOD if v >= 0 else ACCENT, width=0.62)
                ax.text(i, max(level, level + v), ("+" if v >= 0 else "") + money(v), ha="center", va="bottom", fontsize=9,
                        color=GOOD if v >= 0 else ACCENT)
                level += v
        ax.set_xticks(range(6), labels)
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: money(v)))
        ax.grid(axis="y", color=GRID, lw=0.6)
        ax.set_ylim(0, max(level, vals[0]) * 1.15)
        prev, latest = vals[0], vals[5]
        reported = 100 * (latest / prev - 1)
        cc = 100 * ((latest - vals[4]) / prev - 1)
        lfl = 100 * vals[1] / prev
        if abs(vals[4]) >= 0.005 * prev:
            title = f"Sales grew {cc:.1f}% at constant currency, but {reported:.1f}% in {currency}"
            sub = (f"Like-for-like stores added {lfl:.1f}%, new stores {100 * vals[2] / prev:.1f}%; "
                   f"exchange rates took {abs(100 * vals[4] / prev):.1f} points " + ("off." if vals[4] < 0 else "on."))
        else:
            title = f"Revenue {'grew' if reported >= 0 else 'fell'} {abs(reported):.1f}%"
            sub = f"Like-for-like stores {lfl:+.1f}%, new stores {100 * vals[2] / prev:+.1f}%, closed stores {100 * vals[3] / prev:+.1f}%."
        ax.set_title(title)
        finish(fig, ax, "1_growth_bridge.png", sub)

    # Chart 2: reported against constant-currency growth, the 15 biggest countries
    rows = [r for r in res["12_countries"] if r["growth_reported_pct"] is not None][:15]
    if len(rows) >= 2:
        fig, ax = plt.subplots(figsize=(8, max(3.2, 0.36 * len(rows) + 1.2)))
        for i, r in enumerate(rows):
            g1, g2 = r["growth_constant_currency_pct"], r["growth_reported_pct"]
            ax.plot([g1, g2], [i, i], color=NEUTRAL, lw=2, zorder=1)
            ax.scatter([g1], [i], color=C25, s=36, zorder=2, label="At constant currency" if i == 0 else None)
            ax.scatter([g2], [i], color=ACCENT, s=36, zorder=2, label=f"Reported in {currency}" if i == 0 else None)
        ax.set_yticks(range(len(rows)), [r["country_name"] for r in rows])
        ax.invert_yaxis()
        ax.axvline(0, color=INK, lw=0.8)
        ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:+.0f}%"))
        ax.grid(axis="x", color=GRID, lw=0.6)
        ax.tick_params(axis="y", length=0)
        ax.legend(frameon=False, loc="lower right", fontsize=9)
        worst = min(rows, key=lambda r: r["growth_reported_pct"] - r["growth_constant_currency_pct"])
        gap = worst["growth_reported_pct"] - worst["growth_constant_currency_pct"]
        if gap < -1:
            ax.set_title(f"In {worst['country_name']}, {worst['growth_constant_currency_pct']:+.1f}% growth in local terms "
                         f"is {worst['growth_reported_pct']:+.1f}% in {currency}".replace("-", "−"))
        else:
            ax.set_title("Exchange rates barely moved growth in the biggest countries")
        finish(fig, ax, "2_country_growth.png",
               f"Revenue growth, latest year against the year before, the {len(rows)} biggest countries by revenue.")


if __name__ == "__main__":
    main()
