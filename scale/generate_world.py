"""Generate a synthetic worldwide store chain as a partitioned data lake.

    .venv/bin/python scale/generate_world.py --stores 1000000 --days 7 --out world_lake

Writes, for N stores spread over 33 countries and 6 continents:

    dim_store.parquet     store, type, country, continent, currency, time zone, opening hours
    dim_product.parquet   400 products in 4 categories, standard unit cost in US dollars
    dim_customer.parquet  30 regular customers per store
    fx_rates.parquet      a daily exchange rate for every currency, 2024-2025
    sales/sale_date=YYYY-MM-DD/part-0.parquet   one folder per store business day

Sales lines, with the cost of each line, are in each store's own currency. The same N days are generated at the end of 2024
and again 364 days later, so both years cover the same weekdays. Between the two, some
stores open and a few close, every country grows at its own rate, and some currencies fall
against the dollar. --dirty sets the share of lines that are broken on purpose (unknown
store, zero quantity, wrong total, sold at 3am), as real feeds always carry some.

Everything is made up. The countries and currency codes are real, but store counts,
prices, growth and exchange rates are illustrative, not market data.
"""
import argparse
import time
from datetime import date, timedelta
from pathlib import Path

import duckdb

# country, name, continent, currency, time zone, USD per unit (mid 2024), change by mid 2025,
# price level against the US, share of stores (weight), like-for-like growth, local price rise
COUNTRIES = [
    ("US", "United States", "North America", "USD", "America/New_York", 1.0, 0.0, 1.00, 10, 0.04, 0.03),
    ("CA", "Canada", "North America", "CAD", "America/Toronto", 0.73, -0.03, 1.05, 2, 0.03, 0.03),
    ("MX", "Mexico", "North America", "MXN", "America/Mexico_City", 0.055, -0.12, 0.65, 4, 0.06, 0.05),
    ("BR", "Brazil", "South America", "BRL", "America/Sao_Paulo", 0.19, -0.14, 0.70, 5, 0.05, 0.05),
    ("AR", "Argentina", "South America", "ARS", "America/Argentina/Buenos_Aires", 0.0011, -0.30, 0.60, 1.5, 0.02, 0.35),
    ("CL", "Chile", "South America", "CLP", "America/Santiago", 0.0011, -0.05, 0.75, 1, 0.04, 0.04),
    ("CO", "Colombia", "South America", "COP", "America/Bogota", 0.00025, -0.04, 0.55, 2, 0.05, 0.06),
    ("GB", "United Kingdom", "Europe", "GBP", "Europe/London", 1.27, 0.02, 1.10, 3, 0.02, 0.03),
    ("DE", "Germany", "Europe", "EUR", "Europe/Berlin", 1.08, 0.03, 1.05, 3, 0.01, 0.02),
    ("FR", "France", "Europe", "EUR", "Europe/Paris", 1.08, 0.03, 1.08, 2.5, 0.01, 0.02),
    ("ES", "Spain", "Europe", "EUR", "Europe/Madrid", 1.08, 0.03, 0.90, 2, 0.03, 0.03),
    ("IT", "Italy", "Europe", "EUR", "Europe/Rome", 1.08, 0.03, 0.95, 2, 0.01, 0.02),
    ("NL", "Netherlands", "Europe", "EUR", "Europe/Amsterdam", 1.08, 0.03, 1.08, 1, 0.02, 0.03),
    ("PL", "Poland", "Europe", "PLN", "Europe/Warsaw", 0.25, 0.04, 0.70, 2, 0.05, 0.04),
    ("SE", "Sweden", "Europe", "SEK", "Europe/Stockholm", 0.095, 0.02, 1.15, 1, 0.02, 0.02),
    ("TR", "Turkey", "Europe", "TRY", "Europe/Istanbul", 0.031, -0.25, 0.55, 2.5, 0.06, 0.30),
    ("NG", "Nigeria", "Africa", "NGN", "Africa/Lagos", 0.00065, -0.40, 0.45, 3, 0.07, 0.30),
    ("ZA", "South Africa", "Africa", "ZAR", "Africa/Johannesburg", 0.054, 0.01, 0.60, 1.5, 0.03, 0.05),
    ("EG", "Egypt", "Africa", "EGP", "Africa/Cairo", 0.020, -0.35, 0.40, 2.5, 0.06, 0.25),
    ("KE", "Kenya", "Africa", "KES", "Africa/Nairobi", 0.0077, 0.05, 0.50, 1, 0.07, 0.06),
    ("AE", "United Arab Emirates", "Asia", "AED", "Asia/Dubai", 0.272, 0.0, 1.10, 0.8, 0.05, 0.02),
    ("SA", "Saudi Arabia", "Asia", "SAR", "Asia/Riyadh", 0.267, 0.0, 0.95, 1.5, 0.05, 0.02),
    ("IN", "India", "Asia", "INR", "Asia/Kolkata", 0.012, -0.03, 0.40, 12, 0.09, 0.05),
    ("PK", "Pakistan", "Asia", "PKR", "Asia/Karachi", 0.0036, 0.0, 0.35, 3, 0.06, 0.12),
    ("CN", "China", "Asia", "CNY", "Asia/Shanghai", 0.14, 0.0, 0.65, 13, 0.03, 0.01),
    ("JP", "Japan", "Asia", "JPY", "Asia/Tokyo", 0.0067, -0.06, 0.90, 4, 0.01, 0.02),
    ("KR", "South Korea", "Asia", "KRW", "Asia/Seoul", 0.00075, -0.06, 0.95, 2, 0.02, 0.02),
    ("ID", "Indonesia", "Asia", "IDR", "Asia/Jakarta", 0.000064, -0.04, 0.45, 5, 0.07, 0.03),
    ("VN", "Vietnam", "Asia", "VND", "Asia/Ho_Chi_Minh", 0.00004, -0.03, 0.40, 2, 0.08, 0.04),
    ("PH", "Philippines", "Asia", "PHP", "Asia/Manila", 0.018, -0.02, 0.50, 2.5, 0.06, 0.04),
    ("TH", "Thailand", "Asia", "THB", "Asia/Bangkok", 0.028, 0.02, 0.55, 2, 0.03, 0.01),
    ("AU", "Australia", "Oceania", "AUD", "Australia/Sydney", 0.66, -0.02, 1.10, 1.5, 0.03, 0.03),
    ("NZ", "New Zealand", "Oceania", "NZD", "Pacific/Auckland", 0.61, -0.03, 1.10, 0.4, 0.02, 0.03),
]
# store type: share of stores, average visits per day
TYPES = [("Flagship", 0.03, 22), ("Standard", 0.67, 6), ("Express", 0.15, 4), ("Outlet", 0.15, 3)]
# category: product keys, list price range in USD, margin at list price, share of lines, largest quantity
CATEGORIES = [("Grocery", 1, (2, 15), 0.28, 0.45, 4), ("Apparel", 101, (10, 80), 0.52, 0.20, 2),
              ("Home", 201, (15, 120), 0.42, 0.20, 2), ("Electronics", 301, (40, 400), 0.22, 0.15, 2)]
CUSTOMERS_PER_STORE = 30


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--stores", type=int, default=1_000_000)
    ap.add_argument("--days", type=int, default=7, help="days per year (default 7: one week in each year)")
    ap.add_argument("--end", default="2025-12-14", help="last day of the latest year (default 2025-12-14, a Sunday)")
    ap.add_argument("--dirty", type=float, default=0.0001, help="share of lines broken on purpose (default 0.0001)")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", required=True, help="folder for the data lake")
    a = ap.parse_args()

    out = Path(a.out)
    (out / "sales").mkdir(parents=True, exist_ok=True)
    end = date.fromisoformat(a.end)
    days_25 = [end - timedelta(d) for d in range(a.days - 1, -1, -1)]
    days_24 = [d - timedelta(364) for d in days_25]
    t0 = time.time()

    con = duckdb.connect()
    con.execute(f"CREATE MACRO r(a, b) AS (hash(a, b, {a.seed}) % 1000000) / 1000000.0")
    con.execute("CREATE TABLE countries (country VARCHAR, country_name VARCHAR, continent VARCHAR, currency VARCHAR, "
                "timezone VARCHAR, fx DOUBLE, fx_change DOUBLE, price_level DOUBLE, weight DOUBLE, growth DOUBLE, inflation DOUBLE)")
    con.executemany("INSERT INTO countries VALUES (?,?,?,?,?,?,?,?,?,?,?)", COUNTRIES)
    con.execute("""CREATE TABLE cw AS SELECT *, (SUM(weight) OVER w - weight) / SUM(weight) OVER () AS lo,
                   SUM(weight) OVER w / SUM(weight) OVER () AS hi FROM countries WINDOW w AS (ORDER BY country)""")
    lo, rows = 0.0, []
    for name, share, visits in TYPES:
        rows.append((name, lo, lo + share, visits))
        lo += share
    con.execute("CREATE TABLE types (store_type VARCHAR, lo DOUBLE, hi DOUBLE, visits DOUBLE)")
    con.executemany("INSERT INTO types VALUES (?,?,?,?)", rows)

    # stores: 8% open during 2025 (no sales a year earlier), 2% close between the two weeks
    first_24, last_24, first_25 = days_24[0], days_24[-1], days_25[0]
    con.execute(f"""
    CREATE TABLE stores AS
    WITH b AS (SELECT i + 1 AS store_key, r(i, 1) AS uc, r(i, 2) AS ut, r(i, 3) AS uo, r(i, 4) AS ud,
                      r(i, 5) AS uh, r(i, 6) AS ux FROM range({a.stores}) t(i))
    SELECT b.store_key,
           c.country || '-' || t.store_type || '-' || lpad(b.store_key::VARCHAR, 7, '0') AS store_name,
           t.store_type, c.country, c.country_name, c.continent, c.currency, c.timezone,
           CASE WHEN b.uo < 0.08 THEN DATE '2025-01-01' + CAST(b.ud * (DATE '{first_25}' - DATE '2025-01-01') AS INTEGER)
                ELSE DATE '2005-01-01' + CAST(b.ud * (DATE '{first_24}' - DATE '2005-01-01' - 1) AS INTEGER) END AS opened_on,
           CASE WHEN b.uo >= 0.08 AND b.uo < 0.10
                THEN DATE '{last_24}' + 1 + CAST(b.ud * (DATE '{first_25}' - DATE '{last_24}' - 1) AS INTEGER) END AS closed_on,
           TIME '07:00:00' + INTERVAL (CAST(FLOOR(b.uh * 3) AS INTEGER)) HOUR AS opens_at,
           TIME '20:00:00' + INTERVAL (CAST(FLOOR(b.ux * 3) AS INTEGER)) HOUR AS closes_at,
           t.visits AS base_visits
    FROM b JOIN cw c ON b.uc >= c.lo AND b.uc < c.hi
           JOIN types t ON b.ut >= t.lo AND b.ut < t.hi""")

    cat_rows = []
    for name, base, (p_lo, p_hi), margin, _, max_q in CATEGORIES:
        cat_rows.append((name, base, p_lo, p_hi, margin, max_q))
    con.execute("CREATE TABLE cats (category VARCHAR, base INTEGER, p_lo DOUBLE, p_hi DOUBLE, margin DOUBLE, max_q INTEGER)")
    con.executemany("INSERT INTO cats VALUES (?,?,?,?,?,?)", cat_rows)
    con.execute("""
    CREATE TABLE products AS
    SELECT c.base + i AS product_key, c.category || ' item ' || (i + 1) AS product_name, c.category,
           ROUND(c.p_lo + (c.p_hi - c.p_lo) * r(c.base + i, 11), 2) AS list_usd,
           ROUND((c.p_lo + (c.p_hi - c.p_lo) * r(c.base + i, 11)) * (1 - c.margin) * (0.85 + 0.3 * r(c.base + i, 12)), 2) AS unit_cost,
           c.max_q
    FROM cats c, range(100) t(i)""")

    # daily exchange rates, units of US dollars per unit of local currency
    con.execute("""
    CREATE TABLE fx_rates AS
    SELECT d::DATE AS date, c.currency,
           CASE WHEN c.currency = 'USD' THEN 1.0
                ELSE c.fx * (1 + c.fx_change * (d::DATE - DATE '2024-06-30') / 365.0)
                          * (1 + 0.004 * sin((d::DATE - DATE '2024-01-01') / 9.0 + hash(c.currency) % 7)) END AS rate
    FROM (SELECT DISTINCT currency, fx, fx_change FROM countries) c,
         range(DATE '2024-01-01', DATE '2026-01-01', INTERVAL 1 DAY) t(d)""")

    con.execute(f"""COPY (SELECT store_key, store_name, store_type, country, country_name, continent, currency, timezone,
                                 opened_on, closed_on, opens_at, closes_at FROM stores ORDER BY store_key)
                    TO '{out / "dim_store.parquet"}' (FORMAT parquet, COMPRESSION zstd)""")
    con.execute(f"COPY (SELECT product_key, product_name, category, unit_cost FROM products ORDER BY 1) "
                f"TO '{out / 'dim_product.parquet'}' (FORMAT parquet)")
    con.execute(f"""COPY (SELECT s.store_key * {CUSTOMERS_PER_STORE} + i AS customer_key, s.store_key AS home_store_key,
                                 DATE '2015-01-01' + CAST(r(s.store_key * 100 + i, 21) * 3200 AS INTEGER) AS joined_on
                          FROM stores s, range({CUSTOMERS_PER_STORE}) t(i) ORDER BY 1)
                    TO '{out / "dim_customer.parquet"}' (FORMAT parquet, COMPRESSION zstd)""")
    con.execute(f"COPY fx_rates TO '{out / 'fx_rates.parquet'}' (FORMAT parquet)")

    # sales, one store business day at a time
    total = 0
    weekday = {1: 0.9, 2: 0.9, 3: 0.9, 4: 0.95, 5: 1.15, 6: 1.4, 7: 1.1}
    for n, d in enumerate(days_24 + days_25):
        later = d.year == days_25[0].year
        folder = out / "sales" / f"sale_date={d}"
        folder.mkdir(parents=True, exist_ok=True)
        dn = (d - date(2024, 1, 1)).days
        con.execute(f"""
        COPY (
        WITH s AS (
          SELECT st.*, c.growth, c.inflation, c.price_level, c.fx
          FROM stores st JOIN countries c USING (country)
          WHERE opened_on <= DATE '{d}' AND (closed_on IS NULL OR closed_on > DATE '{d}')),
        v AS (
          SELECT s.*, unnest(range(GREATEST(1, CAST(ROUND(base_visits * (1 + {'growth' if later else '0'})
                   * {weekday[d.isoweekday()]} * (0.6 + 0.8 * r(store_key, {dn}))) AS BIGINT)))) AS visit_no FROM s),
        l AS (
          SELECT v.*, unnest(range(1 + (r(store_key * 1000 + visit_no, {dn * 8 + 1}) < 0.25)::INT
                                     + (r(store_key * 1000 + visit_no, {dn * 8 + 2}) < 0.08)::INT)) AS line_no,
                 store_key * {CUSTOMERS_PER_STORE} + CAST(FLOOR(r(store_key * 1000 + visit_no, {dn * 8 + 3}) * {CUSTOMERS_PER_STORE}) AS BIGINT) AS customer_key,
                 opens_at + INTERVAL (CAST(SQRT(r(store_key * 1000 + visit_no, {dn * 8 + 4}))
                                      * (EPOCH(closes_at) - EPOCH(opens_at) - 1) AS INTEGER)) SECOND AS time_of_day
          FROM v),
        p AS (
          SELECT l.*, r(store_key * 100000 + visit_no * 10 + line_no, {dn * 8 + 5}) AS uc,
                      r(store_key * 100000 + visit_no * 10 + line_no, {dn * 8 + 6}) AS ud,
                      r(store_key * 100000 + visit_no * 10 + line_no, {dn * 8 + 7}) AS uq,
                      r(store_key * 100000 + visit_no * 10 + line_no, {dn * 8 + 8}) AS ux
          FROM l),
        q AS (
          SELECT p.*, CASE WHEN uc < 0.45 THEN 1 WHEN uc < 0.65 THEN 101 WHEN uc < 0.85 THEN 201 ELSE 301 END
                      + (CAST(FLOOR(r(store_key * 1000 + visit_no, {dn * 8 + 9}) * 100) AS INTEGER) + line_no * 37) % 100 AS product_key,
                 CASE WHEN ud < 0.6 THEN 0.0 WHEN ud < 0.8 THEN 0.1 WHEN ud < 0.92 THEN 0.2 ELSE 0.3 END::DOUBLE AS discount_pct
          FROM p),
        x AS (
          SELECT q.*, pr.category, 1 + CAST(FLOOR(uq * pr.max_q) AS INTEGER) AS quantity,
                 ROUND(pr.list_usd * q.price_level * (1 + {'q.inflation' if later else '0'})
                       * (0.92 + 0.16 * r(product_key, store_key)) / q.fx, 2) AS unit_price,
                 -- cost in local currency: imported electronics follow the dollar, the rest local prices
                 ROUND(pr.unit_cost * q.price_level * CASE WHEN pr.category = 'Electronics' THEN 1 / fd.rate
                       ELSE (1 + {'q.inflation' if later else '0'}) / q.fx END, 4) AS unit_cost
          FROM q JOIN products pr USING (product_key)
                 JOIN fx_rates fd ON fd.currency = q.currency AND fd.date = DATE '{d}')
        SELECT {n}::BIGINT * 1000000000 + ROW_NUMBER() OVER () AS sale_id,
               CASE WHEN ux < {a.dirty} / 4 THEN -store_key ELSE store_key END AS store_key,
               customer_key, product_key, category,
               CASE WHEN ux >= {a.dirty} * 3 / 4 AND ux < {a.dirty} THEN TIME '03:00:00' ELSE time_of_day END AS time_of_day,
               CASE WHEN ux >= {a.dirty} / 4 AND ux < {a.dirty} / 2 THEN 0 ELSE quantity END AS quantity,
               discount_pct, unit_price, unit_cost,
               ROUND(quantity * unit_price * (1 - discount_pct), 2)
                 + CASE WHEN ux >= {a.dirty} / 2 AND ux < {a.dirty} * 3 / 4 THEN 1 ELSE 0 END AS revenue
        FROM x)
        TO '{folder / "part-0.parquet"}' (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE 1000000)""")
        rows = con.execute(f"SELECT COUNT(*) FROM '{folder / 'part-0.parquet'}'").fetchone()[0]
        total += rows
        print(f"  {d}: {rows:,} lines")

    size = sum(f.stat().st_size for f in out.rglob("*.parquet"))
    n_c = len(COUNTRIES)
    n_cur = len({c[3] for c in COUNTRIES})
    print(f"{a.stores:,} stores in {n_c} countries ({n_cur} currencies), {len(days_24) * 2} days, "
          f"{total:,} sales lines, {size / 1e9:.2f} GB in {out}, {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
