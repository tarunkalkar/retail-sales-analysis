"""Tests for the scale path (scale/), the same analysis for up to a million stores worldwide.

1. Same answers: the case study, run through the daily summaries instead of the raw lines,
   gives the tables run_analysis.py gives, to the last rounded digit.
2. Worldwide: a generated chain in 33 countries and 29 currencies. Every broken line the
   generator planted is caught, the growth bridge adds up, exchange rates are applied.
3. Incremental: a rerun only processes new or changed days; a removed day drops out; a day
   with too many bad lines is held back; changed dimensions rebuild every day.

Run from the project root:  .venv/bin/python -m unittest -v
"""
import csv
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable


def sh(*args):
    return subprocess.run([PY, *map(str, args)], cwd=ROOT, capture_output=True, text=True)


def read(path):
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def same(a, b):
    """Equal, except that a rounded number may differ by one unit in its last digit: summing
    in parallel adds the same lines in another order, which can tip a total sitting exactly
    on a half (80,685.5) either way."""
    if a == b:
        return True
    try:
        x, y = float(a), float(b)
    except ValueError:
        return False
    decimals = a.split(".")[1] if "." in a else ""
    unit = 1 if decimals in ("", "0") else 10 ** -len(decimals)  # 80685.0 was rounded to a whole number
    return abs(x - y) <= unit + 1e-9


def assert_same_table(tc, got, want, name):
    tc.assertEqual(len(got), len(want), name)
    for g, w in zip(got, want):
        tc.assertEqual(list(g), list(w), name)
        for col in w:
            tc.assertTrue(same(g[col], w[col]), f"{name}.{col}: {g[col]} != {w[col]}")


class CaseStudyAtScale(unittest.TestCase):
    """The summaries must give the same answers as the raw lines, to the last rounded digit."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        t = Path(cls.tmp.name)
        cls.conv = sh("scale/to_lake.py", "--out", t / "lake")
        cls.proc = sh("scale/run_at_scale.py", "--lake", t / "lake", "--out", t / "out", "--max-discount", "0.3",
                      "--opening-hours", "09:00", "21:00", "--top-stores", "20")
        cls.tables = t / "out" / "tables"

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_runs_clean(self):
        self.assertEqual(self.conv.returncode, 0, self.conv.stderr)
        self.assertIn("43,900 sales lines in 731 day folders", self.conv.stdout)
        self.assertEqual(self.proc.returncode, 0, self.proc.stderr)
        self.assertIn("731 to process", self.proc.stdout)
        self.assertIn("43,900 lines in 731 days, 0 rejected", self.proc.stdout)

    def test_same_tables_as_the_raw_lines(self):
        for name in ("03_headline_kpis", "04_kpi_two_ways", "05_category_profit", "06_discount_profit",
                     "08_growth", "09_growth_drivers", "10_when_people_shop"):
            assert_same_table(self, read(self.tables / f"{name}.csv"), read(ROOT / "outputs" / "tables" / f"{name}.csv"), name)

    def test_same_customer_concentration(self):
        main = read(ROOT / "outputs" / "tables" / "07_customer_concentration.csv")[0]
        del main["customers_using_all_stores"]
        self.assertEqual(read(self.tables / "07_customer_concentration.csv")[0], main)

    def test_same_store_league(self):
        main = {r["store_name"]: r for r in read(ROOT / "outputs" / "tables" / "11_stores.csv")}
        rows = read(self.tables / "11_stores.csv")
        self.assertEqual([r["store_name"] for r in rows], list(main))
        for r in rows:
            self.assertEqual((r["revenue"], r["gross_margin_pct"]), (main[r["store_name"]]["revenue"],
                                                                     main[r["store_name"]]["gross_margin_pct"]))

    def test_one_currency_means_no_exchange_effect(self):
        b = {int(r["step"]): float(r["revenue"]) for r in read(self.tables / "13_growth_bridge.csv")}
        self.assertEqual(b[5], 0)
        self.assertEqual((b[1], b[6]), (1123323, 1345417))
        c = read(self.tables / "12_countries.csv")
        self.assertEqual(len(c), 1)
        self.assertEqual(c[0]["growth_reported_pct"], c[0]["growth_constant_currency_pct"])


class WorldAtScale(unittest.TestCase):
    """A generated worldwide chain, with broken lines planted on purpose."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        t = Path(cls.tmp.name)
        cls.lake, cls.out = t / "lake", t / "out"
        cls.gen = sh("scale/generate_world.py", "--stores", 2000, "--days", 2, "--dirty", 0.002, "--out", cls.lake)
        cls.proc = sh("scale/run_at_scale.py", "--lake", cls.lake, "--out", cls.out, "--max-discount", "0.3")
        cls.tables = cls.out / "tables"

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def raw(self, sql):
        return duckdb.sql(sql.replace("LINES", f"read_parquet('{self.lake}/sales/*/*.parquet', hive_partitioning = true)")
                             .replace("STORES", f"'{self.lake}/dim_store.parquet'")
                             .replace("FX", f"'{self.lake}/fx_rates.parquet'")).fetchone()

    def test_runs(self):
        self.assertEqual(self.gen.returncode, 0, self.gen.stderr)
        self.assertEqual(self.proc.returncode, 0, self.proc.stderr)
        self.assertIn("2,000 stores, 33 countries, 29 currencies", self.proc.stdout)
        self.assertEqual(len(list((self.out / "charts").glob("*.png"))), 2)

    def test_every_planted_error_is_caught(self):
        rej = {r["reason"]: int(r["lines"]) for r in read(self.tables / "01_rejected_lines.csv")}
        unknown, zero_qty, at_3am = self.raw(
            "SELECT COUNT(*) FILTER (WHERE store_key < 0), COUNT(*) FILTER (WHERE quantity = 0), "
            "COUNT(*) FILTER (WHERE time_of_day = TIME '03:00:00') FROM LINES")
        self.assertGreater(unknown, 0)
        self.assertEqual(rej["unknown store"], unknown)
        self.assertEqual(rej["quantity not a positive whole number"], zero_qty)
        self.assertEqual(rej["sale outside opening hours"], at_3am)
        self.assertIn("revenue off formula by more than 5 cents", rej)
        days = read(self.tables / "00_days.csv")
        self.assertEqual(len(days), 4)
        self.assertTrue(all(d["status"] == "ok" for d in days))

    def test_revenue_converted_at_each_day_rate(self):
        # straight from the raw lines and the rate table, without the pipeline's SQL
        n, total = self.raw("""
            SELECT COUNT(*), SUM(l.revenue * CASE WHEN s.currency = 'USD' THEN 1 ELSE f.rate END)
            FROM LINES l JOIN STORES s USING (store_key) JOIN FX f ON f.currency = s.currency AND f.date = l.sale_date
            WHERE l.quantity >= 1 AND l.time_of_day <> TIME '03:00:00'
              AND ABS(l.revenue - l.quantity * l.unit_price * (1 - l.discount_pct)) <= 0.05""")
        k = {r["year"]: r for r in read(self.tables / "03_headline_kpis.csv")}
        self.assertEqual(int(k[""]["sales_lines"]), n)
        self.assertAlmostEqual(float(k[""]["net_revenue"]), total, delta=0.01)

    def test_bridge_adds_up(self):
        b = {int(r["step"]): float(r["revenue"]) for r in read(self.tables / "13_growth_bridge.csv")}
        self.assertAlmostEqual(b[1] + b[2] + b[3] + b[4] + b[5], b[6], delta=3)
        self.assertGreater(b[3], 0)   # stores opened in the latest year
        self.assertLess(b[4], 0)      # stores closed in between
        self.assertNotEqual(b[5], 0)  # currencies moved

    def test_countries_and_currencies(self):
        rows = {r["country"]: r for r in read(self.tables / "12_countries.csv")}
        self.assertEqual(len(rows), 33)
        us = rows["US"]
        self.assertEqual(us["growth_reported_pct"], us["growth_constant_currency_pct"])
        ng = rows["NG"]  # the naira falls about 40% against the dollar in the generated rates
        self.assertLess(float(ng["growth_reported_pct"]), float(ng["growth_constant_currency_pct"]) - 20)
        self.assertAlmostEqual(sum(float(r["share_of_latest_pct"]) for r in rows.values()), 100, delta=0.5)

    def test_store_tables(self):
        self.assertEqual(len(read(self.tables / "11_stores.csv")), 50)
        spread = {r["store_type"]: r for r in read(self.tables / "14_store_spread.csv")}
        self.assertEqual(set(spread), {"Flagship", "Standard", "Express", "Outlet", "All stores"})
        self.assertGreater(float(spread["Flagship"]["median_daily_revenue"]), float(spread["Outlet"]["median_daily_revenue"]))

    def test_run_log(self):
        log = json.loads((self.out / "run_log.json").read_text())
        self.assertEqual((log["stores"], log["countries"], log["currencies"], log["days"]), (2000, 33, 29, 4))
        self.assertGreater(log["rejected_lines"], 0)


class Incremental(unittest.TestCase):
    """Only new or changed days are processed; the answers always match a full rebuild."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(self.tmp.name)
        self.lake, self.out = t / "lake", t / "out"
        gen = sh("scale/generate_world.py", "--stores", 500, "--days", 3, "--dirty", 0, "--out", self.lake)
        self.assertEqual(gen.returncode, 0, gen.stderr)
        self.run_ok()

    def tearDown(self):
        self.tmp.cleanup()

    def run_ok(self, *extra):
        p = sh("scale/run_at_scale.py", "--lake", self.lake, "--out", self.out, *extra)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def kpis(self):
        return {r["year"]: r for r in read(self.out / "tables" / "03_headline_kpis.csv")}

    def day(self, i):
        return sorted((self.lake / "sales").iterdir())[i]

    def test_unchanged_lake_processes_nothing(self):
        self.assertIn("6 days in the lake, 0 to process, 6 unchanged", self.run_ok())

    def test_resent_lines_are_rejected_not_counted_twice(self):
        before = self.kpis()
        f = self.day(1) / "part-0.parquet"
        resent = duckdb.sql(f"SELECT COUNT(*) FROM (SELECT * FROM '{f}' LIMIT 10)").fetchone()[0]
        duckdb.sql(f"COPY (SELECT * FROM '{f}' UNION ALL (SELECT * FROM '{f}' LIMIT 10)) TO '{f}.new' (FORMAT parquet)")
        Path(f"{f}.new").replace(f)
        self.assertIn("1 to process, 5 unchanged", self.run_ok())
        rej = {r["reason"]: int(r["lines"]) for r in read(self.out / "tables" / "01_rejected_lines.csv")}
        self.assertEqual(rej["sale_id repeated in the store"], resent)
        self.assertEqual(self.kpis(), before)

    def test_removed_day_drops_out(self):
        before = int(self.kpis()[""]["sales_lines"])
        gone = duckdb.sql(f"SELECT COUNT(*) FROM '{self.day(0)}/*.parquet'").fetchone()[0]
        shutil.rmtree(self.day(0))
        self.assertIn("1 removed", self.run_ok())
        self.assertEqual(int(self.kpis()[""]["sales_lines"]), before - gone)

    def test_a_badly_broken_day_is_held_back(self):
        f = self.day(2) / "part-0.parquet"
        duckdb.sql(f"COPY (SELECT * REPLACE (CASE WHEN sale_id % 10 = 0 THEN 0 ELSE quantity END AS quantity) "
                   f"FROM '{f}') TO '{f}.new' (FORMAT parquet)")
        Path(f"{f}.new").replace(f)
        out = self.run_ok()
        self.assertIn("HELD BACK", out)
        held = [d for d in read(self.out / "tables" / "00_days.csv") if d["status"] != "ok"]
        self.assertEqual([d["sale_date"] for d in held], [self.day(2).name.split("=")[1]])

    def test_incremental_equals_full_rebuild(self):
        f = self.day(4) / "part-0.parquet"
        duckdb.sql(f"COPY (SELECT * REPLACE (revenue + 1 AS revenue) FROM '{f}' WHERE sale_id % 50 = 0 "
                   f"UNION ALL SELECT * FROM '{f}' WHERE sale_id % 50 <> 0) TO '{f}.new' (FORMAT parquet)")
        Path(f"{f}.new").replace(f)
        self.run_ok()
        tables = {p.name: p.read_text() for p in (self.out / "tables").glob("*.csv")}
        self.assertIn("Rebuilding every day", self.run_ok("--rebuild"))
        self.assertEqual({p.name: p.read_text() for p in (self.out / "tables").glob("*.csv")}, tables)

    def test_changed_dimension_rebuilds_every_day(self):
        p = self.lake / "dim_product.parquet"
        duckdb.sql(f"COPY (SELECT * REPLACE (unit_cost * 1.1 AS unit_cost) FROM '{p}') TO '{p}.new' (FORMAT parquet)")
        Path(f"{p}.new").replace(p)
        self.assertIn("6 to process", self.run_ok())


if __name__ == "__main__":
    unittest.main(verbosity=2)
