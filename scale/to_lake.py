"""Turn the five CSV files into a data lake that scale/run_at_scale.py reads.

    .venv/bin/python scale/to_lake.py --out lake                      # the case-study data
    .venv/bin/python scale/to_lake.py --config my_config.json --out lake

Writes the dimensions as Parquet and the sales lines as one folder per day
(sales/sale_date=YYYY-MM-DD/), the layout a chain's point-of-sale feeds land in.
The same config file as run_analysis.py renames files and columns. Stores without a
country or currency get --country and --currency.
"""
import argparse
import json
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", help="JSON settings file, as for run_analysis.py")
    ap.add_argument("--data", help="folder with the five CSV files (overrides the config)")
    ap.add_argument("--out", required=True, help="folder for the data lake")
    ap.add_argument("--country", default="US", help="country for stores without one (default US)")
    ap.add_argument("--currency", default="USD", help="currency for stores without one (default USD)")
    a = ap.parse_args()

    cfg_path = Path(a.config) if a.config else ROOT / "config.json"
    cfg = json.loads(cfg_path.read_text()) if (a.config or not a.data) and cfg_path.exists() else {}
    base = cfg_path.parent if a.config else ROOT
    data = Path(a.data) if a.data else base / cfg.get("data_dir", "data/raw")
    out = Path(a.out)
    (out / "sales").mkdir(parents=True, exist_ok=True)

    con = duckdb.connect()
    for t in ("fact_sales", "dim_customer", "dim_product", "dim_store", "dim_date"):
        f = data / cfg.get("files", {}).get(t, f"{t}.csv")
        con.execute(f"CREATE TABLE {t} AS SELECT * FROM read_csv_auto('{f}')")
        for theirs, ours in cfg.get("columns", {}).get(t, {}).items():
            con.execute(f'ALTER TABLE {t} RENAME COLUMN "{theirs}" TO {ours}')

    def cols(t):
        return {r[0] for r in con.execute(f"DESCRIBE {t}").fetchall()}

    for col, val in (("country", a.country), ("currency", a.currency)):
        if col not in cols("dim_store"):
            con.execute(f"ALTER TABLE dim_store ADD COLUMN {col} VARCHAR DEFAULT '{val}'")
    for t in ("dim_store", "dim_product", "dim_customer"):
        con.execute(f"COPY {t} TO '{out / f'{t}.parquet'}' (FORMAT parquet)")

    keep = [c for c in ("sale_id", "store_key", "customer_key", "product_key", "time_of_day", "category", "quantity",
                        "discount_pct", "unit_price", "revenue") if c in cols("fact_sales")]
    con.execute(f"""CREATE TABLE lines AS SELECT {', '.join('f.' + c for c in keep)}, CAST(d.date AS DATE) AS sale_date
                    FROM fact_sales f JOIN dim_date d USING (date_key)""")
    lost = con.execute("SELECT (SELECT COUNT(*) FROM fact_sales) - (SELECT COUNT(*) FROM lines)").fetchone()[0]
    if lost:
        raise SystemExit(f"{lost} sales lines have a date_key that is not in the calendar")
    con.execute(f"COPY lines TO '{out / 'sales'}' (FORMAT parquet, PARTITION_BY (sale_date), OVERWRITE_OR_IGNORE)")
    n, days = con.execute("SELECT COUNT(*), COUNT(DISTINCT sale_date) FROM lines").fetchone()
    print(f"{n:,} sales lines in {days} day folders, and 3 dimensions, written to {out}")


if __name__ == "__main__":
    main()
