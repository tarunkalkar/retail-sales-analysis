"""Tests for the whole project.

1. Independent recomputation: every headline number is recomputed from the raw CSVs
   in plain Python (csv module, no DuckDB, no SQL), so a bug in a query cannot hide.
2. Pipeline: run_analysis.py runs end to end and its saved tables match the
   independent numbers.
3. Write-up: every number quoted in README.md, docs/summary.md and
   docs/cleaning_log.md appears in the text and matches the data.
4. Hygiene: links and images resolve, no personal paths or secrets, files small.
5. Any data: a different shop (3 stores, 3 years, other categories, other file and
   column names, missing optional columns) runs through the same pipeline.

Run from the project root:  .venv/bin/python -m unittest -v
"""
import csv
import json
import re
import subprocess
import sys
import unittest
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
TABLES = ROOT / "outputs" / "tables"


def load(name):
    with open(RAW / f"{name}.csv", newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def table(name):
    with open(TABLES / f"{name}.csv", newline="") as fh:
        return list(csv.DictReader(fh))


def text(path):
    return (ROOT / path).read_text(encoding="utf-8")


# ---------------------------------------------------------------- independent model
FACT, CUST, PROD, STORE, DATES = (load(n) for n in ("fact_sales", "dim_customer", "dim_product", "dim_store", "dim_date"))
P = {r["product_key"]: r for r in PROD}
S = {r["store_key"]: r for r in STORE}
C = {r["customer_key"]: r for r in CUST}
D = {r["date_key"]: r for r in DATES}

LINES = []
for r in FACT:
    qty, rev = float(r["quantity"]), float(r["revenue"])
    cost = qty * float(P[r["product_key"]]["unit_cost"])
    d = D[r["date_key"]]
    LINES.append(dict(
        cust=r["customer_key"], store=r["store_key"], date_key=r["date_key"], cat=r["category"],
        qty=qty, disc=float(r["discount_pct"]), price=float(r["unit_price"]), rev=rev, cost=cost, gp=rev - cost,
        year=int(d["year"]), month=int(d["month"]), dow=int(d["day_of_week"]), hour=int(r["time_of_day"][:2]),
        visit=(r["customer_key"], r["store_key"], r["date_key"]),
    ))


def pct(a, b):
    return 100 * a / b


REV = sum(l["rev"] for l in LINES)
GP = sum(l["gp"] for l in LINES)
BY_YEAR = {y: [l for l in LINES if l["year"] == y] for y in sorted({l["year"] for l in LINES})}
VISITS = {l["visit"] for l in LINES}

cat_rev, cat_gp = Counter(), Counter()
for l in LINES:
    cat_rev[l["cat"]] += l["rev"]
    cat_gp[l["cat"]] += l["gp"]

cust_rev, cust_visits, cust_years, cust_stores = Counter(), defaultdict(set), defaultdict(set), defaultdict(set)
for l in LINES:
    cust_rev[l["cust"]] += l["rev"]
    cust_visits[l["cust"]].add(l["visit"])
    cust_years[l["cust"]].add(l["year"])
    cust_stores[l["cust"]].add(l["store"])
RANKED = sorted(cust_rev.values(), reverse=True)


def top_share(frac):
    return pct(sum(RANKED[: int(len(RANKED) * frac)]), REV)


class IndependentNumbers(unittest.TestCase):
    """The numbers the write-up relies on, recomputed without SQL."""

    def test_row_counts(self):
        self.assertEqual([len(x) for x in (FACT, CUST, PROD, DATES, STORE)], [43900, 2000, 400, 731, 20])

    def test_keys_unique_and_joins_resolve(self):
        for rows, key in ((FACT, "sale_id"), (CUST, "customer_key"), (PROD, "product_key"), (STORE, "store_key"), (DATES, "date_key")):
            self.assertEqual(len({r[key] for r in rows}), len(rows), key)
        for r in FACT:
            self.assertIn(r["customer_key"], C)
            self.assertIn(r["product_key"], P)
            self.assertIn(r["store_key"], S)
            self.assertIn(r["date_key"], D)

    def test_revenue_and_profit(self):
        self.assertAlmostEqual(REV, 2468739.88, places=2)
        self.assertAlmostEqual(sum(l["rev"] for l in BY_YEAR[2024]), 1123322.52, places=2)
        self.assertAlmostEqual(sum(l["rev"] for l in BY_YEAR[2025]), 1345417.36, places=2)
        self.assertEqual(round(pct(sum(l["rev"] for l in BY_YEAR[2025]), sum(l["rev"] for l in BY_YEAR[2024])) - 100, 1), 19.8)
        self.assertEqual(round(sum(l["gp"] for l in BY_YEAR[2024])), 367519)
        self.assertEqual(round(sum(l["gp"] for l in BY_YEAR[2025])), 434375)
        self.assertEqual(round(pct(GP, REV), 1), 32.5)

    def test_growth_drivers(self):
        a24 = len({l["cust"] for l in BY_YEAR[2024]})
        a25 = len({l["cust"] for l in BY_YEAR[2025]})
        self.assertEqual((a24, a25), (1703, 1985))
        self.assertEqual(round(pct(a25, a24) - 100, 1), 16.6)
        v24 = len({l["visit"] for l in BY_YEAR[2024]})
        v25 = len({l["visit"] for l in BY_YEAR[2025]})
        self.assertEqual((round(v24 / a24, 2), round(v25 / a25, 2)), (10.75, 10.91))
        aov24 = sum(l["rev"] for l in BY_YEAR[2024]) / v24
        aov25 = sum(l["rev"] for l in BY_YEAR[2025]) / v25
        self.assertEqual((round(aov24, 2), round(aov25, 2)), (61.36, 62.15))
        self.assertEqual(round(pct(aov25, aov24) - 100, 1), 1.3)

    def test_monthly_curve(self):
        m = Counter()
        for l in LINES:
            m[(l["year"], l["month"])] += l["rev"]
        self.assertAlmostEqual(m[(2024, 1)], 82000.00, places=2)
        self.assertAlmostEqual(m[(2025, 12)], 148000.00, places=2)
        self.assertEqual(round(pct(m[(2025, 1)], m[(2024, 1)]) - 100, 1), 9.5)
        self.assertEqual(round(pct(m[(2025, 12)], m[(2024, 12)]) - 100, 1), 28.7)

    def test_categories(self):
        share = {c: round(pct(v, REV), 2) for c, v in cat_rev.items()}
        self.assertEqual(share, {"Electronics": 42.0, "Home": 26.0, "Apparel": 20.0, "Grocery": 12.0})
        self.assertEqual(round(pct(cat_gp["Electronics"], GP)), 26)
        margin = {c: round(pct(cat_gp[c], cat_rev[c])) for c in cat_rev}
        self.assertEqual(margin, {"Electronics": 20, "Home": 41, "Apparel": 51, "Grocery": 27})
        self.assertGreater(cat_gp["Home"], cat_gp["Electronics"])
        self.assertGreater(cat_gp["Apparel"], cat_gp["Electronics"])

    def test_discounts(self):
        def seg(cat, d):
            rows = [l for l in LINES if l["cat"] == cat and l["disc"] == d]
            return rows, pct(sum(l["gp"] for l in rows), sum(l["rev"] for l in rows))
        e30, m30 = seg("Electronics", 0.3)
        self.assertEqual(len(e30), 349)
        self.assertEqual(round(sum(l["gp"] for l in e30)), -1576)
        self.assertEqual(round(m30, 1), -2.4)
        self.assertEqual(round(seg("Electronics", 0.0)[1]), 28)
        self.assertEqual(round(seg("Electronics", 0.2)[1]), 9)
        self.assertEqual(round(seg("Apparel", 0.3)[1]), 37)
        before = sum(l["qty"] * l["price"] for l in LINES)
        self.assertEqual(round((before - REV) / 1000), 266)
        self.assertEqual(round(pct(before - REV, before), 1), 9.7)
        # the same discount ladder in every category
        ladders = {c: sorted({l["disc"] for l in LINES if l["cat"] == c}) for c in cat_rev}
        self.assertEqual(len({tuple(v) for v in ladders.values()}), 1)

    def test_below_cost(self):
        below = Counter(l["cat"] for l in LINES if l["gp"] < 0)
        self.assertEqual(sum(below.values()), 566)
        self.assertEqual((below["Electronics"], below["Grocery"]), (198, 368))

    def test_customers(self):
        self.assertEqual(round(top_share(0.10), 1), 50.2)
        self.assertEqual(round(top_share(0.01), 1), 19.7)
        self.assertEqual(round(pct(sum(RANKED[1000:]), REV), 1), 12.4)
        top = max(cust_rev, key=cust_rev.get)
        self.assertEqual(len(cust_visits[top]), 681)
        self.assertEqual(len(cust_stores[top]), 20)
        self.assertEqual(round(cust_rev[top] / 1000), 88)
        self.assertEqual(round(pct(sum(len(v) > 1 for v in cust_visits.values()), len(cust_visits)), 1), 99.8)
        b24 = [c for c, ys in cust_years.items() if 2024 in ys]
        self.assertEqual(round(pct(sum(2025 in cust_years[c] for c in b24), len(b24)), 1), 99.1)

    def test_kpi_two_ways(self):
        self.assertEqual(round(REV / len(LINES), 2), 56.24)
        self.assertEqual(round(REV / len(VISITS), 2), 61.78)
        self.assertEqual(round(sum(pct(cat_gp[c], cat_rev[c]) for c in cat_rev) / 4, 1), 34.6)

    def test_when_people_shop(self):
        day = Counter()
        for l in LINES:
            day[l["dow"]] += l["rev"]
        self.assertEqual(round(pct(day[6], sum(day[d] for d in (1, 2, 3, 4)) / 4) - 100), 55)
        wk = [l for l in LINES if l["dow"] <= 5]
        eve = [l["rev"] for l in wk if 17 <= l["hour"] <= 19]
        mid = [l["rev"] for l in wk if 11 <= l["hour"] <= 16]
        self.assertEqual((round(sum(eve) / len(eve)), round(sum(mid) / len(mid))), (71, 52))
        sunday_hours = {l["hour"] for l in LINES if l["dow"] == 7}
        self.assertEqual((min(sunday_hours), max(sunday_hours)), (10, 17))  # trades 10:00-18:00
        other_hours = {l["hour"] for l in LINES if l["dow"] != 7}
        self.assertEqual((min(other_hours), max(other_hours)), (9, 20))  # trades 09:00-21:00

    def test_stores(self):
        srev = Counter()
        for l in LINES:
            srev[S[l["store"]]["store_name"]] += l["rev"]
        self.assertEqual(round(pct(srev["Austin Flagship"], REV), 1), 17.6)
        by_type = defaultdict(list)
        for s in STORE:
            by_type[s["store_type"]].append(srev[s["store_name"]])
        avg = {t: round(sum(v) / len(v) / 1000) for t, v in by_type.items()}
        self.assertEqual(avg, {"Flagship": 283, "Standard": 121, "Outlet": 51})

    def test_cleaning_log_counts(self):
        off = [r for r in FACT if abs(float(r["revenue"]) - round(float(r["quantity"]) * float(r["unit_price"]) * (1 - float(r["discount_pct"])), 2)) > 0.011]
        self.assertEqual(len(off), 659)
        self.assertLessEqual(max(abs(float(r["revenue"]) - float(r["quantity"]) * float(r["unit_price"]) * (1 - float(r["discount_pct"]))) for r in FACT), 0.0301)
        emails = Counter(r["email"].lower() for r in CUST)
        shared = sorted(r["customer_key"] for r in CUST if emails[r["email"].lower()] > 1)
        self.assertEqual(shared, sorted(["486", "1161", "1172", "1497"], key=str))
        self.assertEqual(sum(float(r["unit_price"]) != float(P[r["product_key"]]["list_price"]) for r in FACT), 43774)
        ratios = [float(r["unit_price"]) / float(P[r["product_key"]]["list_price"]) for r in FACT]
        self.assertEqual((round(min(ratios), 2), round(max(ratios), 2)), (0.83, 1.64))
        self.assertEqual(sorted({float(r["quantity"]) for r in FACT}), [1, 2, 3, 4, 6])
        per_visit = Counter(l["visit"] for l in LINES)
        self.assertEqual(len(per_visit), 39957)
        self.assertEqual(round(pct(sum(v == 1 for v in per_visit.values()), len(per_visit))), 93)
        self.assertEqual(sum(r["holiday_name"] == "" for r in DATES), 709)
        for r in FACT:
            d = date.fromisoformat(D[r["date_key"]]["date"])
            self.assertGreaterEqual(d, date.fromisoformat(C[r["customer_key"]]["joined_on"]))
            self.assertGreaterEqual(d, date.fromisoformat(S[r["store_key"]]["opened_on"]))


class Pipeline(unittest.TestCase):
    """run_analysis.py runs and its saved tables agree with the independent numbers."""

    @classmethod
    def setUpClass(cls):
        cls.proc = subprocess.run([sys.executable, str(ROOT / "run_analysis.py")], cwd=ROOT, capture_output=True, text=True)

    def test_runs_clean(self):
        self.assertEqual(self.proc.returncode, 0, self.proc.stderr)
        self.assertIn("19/19 checks returned 0", self.proc.stdout)
        self.assertIn("Publisher's declared category shares and month totals reproduced", self.proc.stdout)

    def test_every_sql_file_has_output_or_is_setup(self):
        for f in sorted((ROOT / "sql").glob("*.sql")):
            if f.stem in ("00_load", "02_sales_view"):
                continue
            self.assertTrue((TABLES / f"{f.stem}.csv").exists(), f.name)

    def test_all_charts_drawn(self):
        charts = sorted(p.name for p in (ROOT / "outputs" / "charts").glob("*.png"))
        self.assertEqual(len(charts), 5)
        for p in (ROOT / "outputs" / "charts").glob("*.png"):
            self.assertGreater(p.stat().st_size, 20_000, p.name)

    def test_tables_match_independent_numbers(self):
        k = {r["year"]: r for r in table("03_headline_kpis")}
        self.assertAlmostEqual(float(k[""]["net_revenue"]), REV, places=1)
        self.assertEqual(int(k[""]["visits"]), len(VISITS))
        self.assertEqual(float(k[""]["aov_per_visit"]), round(REV / len(VISITS), 2))
        cats = {r["category"]: r for r in table("05_category_profit")}
        self.assertAlmostEqual(float(cats["Electronics"]["gross_profit"]), cat_gp["Electronics"], delta=1)
        conc = table("07_customer_concentration")[0]
        self.assertEqual(float(conc["top_10pct_share"]), round(top_share(0.10), 1))
        checks = table("01_integrity_checks")
        self.assertEqual(len(checks), 19)
        self.assertTrue(all(c["bad_rows"] == "0" for c in checks))


    def test_sales_view_is_complete(self):
        import duckdb
        con = duckdb.connect()
        con.execute("SET VARIABLE data_dir = ?", [str(RAW)])
        con.execute((ROOT / "sql" / "00_load.sql").read_text())
        con.execute((ROOT / "sql" / "02_sales_view.sql").read_text())
        n, nulls = con.execute("""SELECT COUNT(*), COUNT(*) FILTER (WHERE store_name IS NULL OR product_name IS NULL
                                  OR segment IS NULL OR year IS NULL) FROM sales""").fetchone()
        self.assertEqual((n, nulls), (43900, 0))

    def test_store_table_matches(self):
        srev, scust = Counter(), defaultdict(set)
        for l in LINES:
            srev[S[l["store"]]["store_name"]] += l["rev"]
            scust[S[l["store"]]["store_name"]].add(l["cust"])
        rows = table("11_stores")
        self.assertEqual(len(rows), 20)
        for r in rows:
            self.assertAlmostEqual(float(r["revenue"]), srev[r["store_name"]], delta=1, msg=r["store_name"])
            self.assertEqual(int(r["customers"]), len(scust[r["store_name"]]), r["store_name"])

    def test_day_hour_table_matches(self):
        cell = Counter()
        for l in LINES:
            cell[(l["dow"], l["hour"])] += l["rev"]
        rows = table("10_when_people_shop")
        self.assertEqual(len(rows), len(cell))
        for r in rows:
            self.assertAlmostEqual(float(r["revenue"]), cell[(int(r["day_of_week"]), int(r["hour"]))], delta=1)

    def test_discount_table_matches(self):
        g = defaultdict(lambda: [0, 0.0, 0])
        for l in LINES:
            k = (l["cat"], l["disc"])
            g[k][0] += 1
            g[k][1] += l["gp"]
            g[k][2] += l["gp"] < 0
        rows = table("06_discount_profit")
        self.assertEqual(len(rows), len(g))
        for r in rows:
            n, gp, below = g[(r["category"], float(r["discount_pct"]))]
            self.assertEqual(int(r["sales_lines"]), n)
            self.assertAlmostEqual(float(r["gross_profit"]), gp, delta=1)
            self.assertEqual(int(r["lines_below_cost"]), below)

    def test_growth_tables_match(self):
        m = Counter()
        for l in LINES:
            m[(l["year"], l["month"])] += l["rev"]
        for r in table("08_growth"):
            self.assertEqual((int(r["prev_year"]), int(r["latest_year"])), (2024, 2025))
            self.assertAlmostEqual(float(r["revenue_prev_year"]), m[(2024, int(r["month"]))], delta=1)
            self.assertAlmostEqual(float(r["revenue_latest_year"]), m[(2025, int(r["month"]))], delta=1)
        for r in table("09_growth_drivers"):
            ys = BY_YEAR[int(r["year"])]
            self.assertEqual(int(r["active_customers"]), len({l["cust"] for l in ys}))

    def test_kpi_two_ways_table_matches(self):
        got = {r["kpi"]: float(r["value"]) for r in table("04_kpi_two_ways")}
        self.assertEqual(sorted(got.values()), sorted([56.24, 61.78, 32.5, 34.6, 99.8, 99.1]))

    def test_category_and_concentration_tables_match(self):
        for r in table("05_category_profit"):
            self.assertAlmostEqual(float(r["revenue"]), cat_rev[r["category"]], delta=1)
            self.assertAlmostEqual(float(r["gross_profit"]), cat_gp[r["category"]], delta=1)
        conc = table("07_customer_concentration")[0]
        self.assertEqual(float(conc["top_1pct_share"]), round(top_share(0.01), 1))
        self.assertEqual(int(conc["max_visits"]), 681)
        self.assertEqual(int(conc["customers_using_all_stores"]), sum(len(v) == 20 for v in cust_stores.values()))

DOCS = ("README.md", "docs/summary.md", "docs/cleaning_log.md", "docs/scaling.md", "HOW_TO_USE.md")


class WriteUp(unittest.TestCase):
    """Every number the write-up quotes appears where expected (and was verified above)."""

    # Each claim is a phrase as written, so a number is checked together with what it describes.
    CLAIMS = {
        "README.md": [
            "Revenue grew 19.8% in 2025", "Electronics, the biggest category at 42% of revenue, earns only 26% of gross profit",
            "| AOV | $56.24 per line | **$61.78 per visit** |", "| Gross margin | 34.6%, average of category margins | **32.5%, weighted** |",
            "| Repeat rate | 99.8%, more than one visit ever | **99.1%, 2024 buyers back in 2025** |",
            "| fact_sales (one row per sales line) | 43,900 |", "| dim_customer | 2,000 |", "| dim_product | 400 |",
            "| dim_date | 731 |", "| dim_store | 20 |", "all 19 integrity checks return 0", "Analysed 43,900 sales lines",
            "Electronics delivers 42% of revenue but 26% of gross profit",
        ],
        "docs/summary.md": [
            "| Net revenue | $1,123,323 | $1,345,417 | +19.8% |", "| Gross profit | $367,519 | $434,375 | +18.2% |",
            "| Gross margin | 32.7% | 32.3% | −0.4 pts |", "| Active customers | 1,703 | 1,985 | +16.6% |",
            "| Visits per customer | 10.75 | 10.91 | +1.5% |", "| Revenue per visit (AOV) | $61.36 | $62.15 | +1.3% |",
            "Active customers rose 16.6%", "from 9.5% in January to 28.7% in December",
            "Electronics brings 42% of revenue but only 26% of gross profit", "Its margin is 20%, against 51% for Apparel and 41% for Home",
            "Margin falls from 28% at full price to −2.4% at 30% off: 349 lines lost $1,576 in total",
            "discounts gave away $266k, 9.7% of revenue at the ticket price",
            "The top 10% of customers (200 people) bring 50.2% of revenue, and the top 20 bring 19.7%",
            "made 681 visits across all 20 stores and spent $88k", "Saturday takes 55% more than an average Monday–Thursday",
            "a line sold from 5 to 8pm averages $71, against $52 from 11am to 5pm", "Austin Flagship alone takes 17.6% of chain revenue",
            "A flagship averages $283k over two years, a standard store $121k and an outlet $51k",
            "At 20% off the category still earns a 9% margin", "Apparel can carry 30% off at 37% margin",
        ],
        "docs/cleaning_log.md": [
            "**Rows in:** 43,900 sales lines, 2,000 customers, 400 products, 20 stores, 731 dates", "**Rows removed:** 0",
            "The 19 integrity checks all return 0", "659 lines (1.5%), never more than 3 cents",
            "4 customers (keys 486 & 1161, 1172 & 1497)", "43,774 of 43,900 lines; 0.83× to 1.64× list",
            "566 lines (198 Electronics, 368 Grocery)", "39,957 visits; 93% hold a single line", "709 of 731 dates",
            "the 22 holiday dates", "Electronics 42.00%, Home 26.00%, Apparel 20.00%, Grocery 12.00%",
            "January 2024 revenue $82,000.00 and December 2025 revenue $148,000.00",
        ],
    }

    def test_claims_present(self):
        for doc, claims in self.CLAIMS.items():
            body = text(doc)
            for c in claims:
                self.assertIn(c, body, f"{doc}: {c}")

    def test_synthetic_stated_first(self):
        for doc in ("README.md", "docs/summary.md"):
            head = text(doc)[:600].lower()
            self.assertIn("synthetic", head, doc)

    def test_relative_links_and_images_exist(self):
        for doc in DOCS:
            for target in re.findall(r"\]\(([^)#\s]+)\)", text(doc)):
                if target.startswith(("http://", "https://", "mailto:")):
                    continue
                self.assertTrue(((ROOT / doc).parent / target).exists(), f"{doc} -> {target}")

    def test_sql_files_listed_in_readme_exist(self):
        for name in re.findall(r"`(sql/[\w.]+\.sql)`", text("README.md")):
            self.assertTrue((ROOT / name).exists(), name)


class Hygiene(unittest.TestCase):
    TRACKED = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout.split()

    def test_no_personal_paths_or_secrets(self):
        bad = re.compile(r"/Users/|/home/|api[_-]?key|(?<!_)secret|password|token\s*=|BEGIN (RSA|OPENSSH) PRIVATE", re.I)
        for f in self.TRACKED:
            if f.startswith("data/") or f.endswith(".png") or f.startswith("tests/"):
                continue
            hits = bad.findall((ROOT / f).read_text(encoding="utf-8", errors="ignore"))
            self.assertEqual(hits, [], f)

    def test_no_environment_or_cache_tracked(self):
        self.assertFalse([f for f in self.TRACKED if f.startswith(".venv") or "__pycache__" in f or f.endswith(".DS_Store")])

    def test_files_small_enough_for_github(self):
        for f in self.TRACKED:
            self.assertLess((ROOT / f).stat().st_size, 50 * 1024 * 1024, f)


def make_other_shop(folder):
    """A small shop unlike the case study: 3 stores, 3 years (the last one partial), five other
    categories, deeper discounts, its own file and column names, and no optional columns."""
    import random
    from datetime import timedelta
    rnd = random.Random(7)
    cats = ["Toys", "Books", "Garden", "Food", "Beauty"]
    margin = {"Toys": 0.45, "Books": 0.30, "Garden": 0.40, "Food": 0.20, "Beauty": 0.55}
    prods = [(k, cats[k % 5], round(rnd.uniform(3, 60), 2)) for k in range(1, 31)]
    start, days = date(2022, 1, 1), (date(2024, 6, 30) - date(2022, 1, 1)).days + 1
    write = lambda name, head, rows: (folder / name).write_text(
        "\n".join([",".join(head)] + [",".join(map(str, r)) for r in rows]) + "\n")
    write("products.csv", ["product_key", "category", "cost_price"],
          [(k, c, round(p * (1 - margin[c]), 2)) for k, c, p in prods])
    write("branches.csv", ["branch_id", "branch_name"], [(1, "High Street"), (2, "Retail Park"), (3, "Station")])
    write("customers.csv", ["customer_key"], [(k,) for k in range(1, 61)])
    write("calendar.csv", ["date_key", "date"],
          [((start + timedelta(i)).strftime("%Y%m%d"), start + timedelta(i)) for i in range(days)])
    lines, total = [], 0.0
    for v in range(1500):
        d, cust, store = start + timedelta(rnd.randrange(days)), rnd.randint(1, 60), rnd.randint(1, 3)
        hh = f"{rnd.randint(8, 21):02d}:{rnd.randint(0, 59):02d}:00"
        for k, c, price in rnd.sample(prods, rnd.randint(1, 3)):
            q, disc = rnd.randint(1, 4), rnd.choice([0, 0, 0.05, 0.15, 0.25, 0.4])
            rev = round(q * price * (1 - disc), 2)
            total += rev
            lines.append((cust, store, k, d.strftime("%Y%m%d"), hh, q, disc, price, rev))
    write("sales_lines.csv", ["customer_key", "branch_id", "product_key", "date_key", "time_of_day", "qty",
                              "discount_pct", "unit_price", "net_amount"], lines)
    (folder / "config.json").write_text(json.dumps({
        "name": "Test shop", "data_dir": ".",
        "files": {"fact_sales": "sales_lines.csv", "dim_customer": "customers.csv", "dim_product": "products.csv",
                  "dim_store": "branches.csv", "dim_date": "calendar.csv"},
        "columns": {"fact_sales": {"net_amount": "revenue", "qty": "quantity", "branch_id": "store_key"},
                    "dim_store": {"branch_id": "store_key", "branch_name": "store_name"},
                    "dim_product": {"cost_price": "unit_cost"}},
        "rules": {"max_discount": 0.4, "opening_hours": ["08:00", "22:00"]}}))
    return total, len(lines)


class AnyData(unittest.TestCase):
    """The pipeline is not tied to the case study: any number of stores, years or categories."""

    @classmethod
    def setUpClass(cls):
        import tempfile
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        cls.total, cls.n = make_other_shop(cls.dir)
        cls.proc = subprocess.run([sys.executable, str(ROOT / "run_analysis.py"), "--config", str(cls.dir / "config.json"),
                                   "--out", str(cls.dir / "out")], cwd=ROOT, capture_output=True, text=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def out(self, name):
        with open(self.dir / "out" / "tables" / f"{name}.csv", newline="") as fh:
            return list(csv.DictReader(fh))

    def test_runs_and_checks_pass(self):
        self.assertEqual(self.proc.returncode, 0, self.proc.stderr + self.proc.stdout)
        self.assertTrue(all(c["bad_rows"] == "0" for c in self.out("01_integrity_checks")))
        self.assertIn("Filled optional columns", self.proc.stdout)

    def test_shape_follows_the_data(self):
        self.assertEqual(len(self.out("11_stores")), 3)
        self.assertEqual(len(self.out("05_category_profit")), 5)
        self.assertEqual([r["year"] for r in self.out("09_growth_drivers")], ["2022", "2023", "2024"])
        g = self.out("08_growth")[0]
        self.assertEqual((g["prev_year"], g["latest_year"]), ("2023", "2024"))

    def test_totals_match_the_raw_lines(self):
        k = {r["year"]: r for r in self.out("03_headline_kpis")}
        self.assertAlmostEqual(float(k[""]["net_revenue"]), self.total, places=1)
        self.assertEqual(int(k[""]["sales_lines"]), self.n)

    def test_all_charts_drawn(self):
        self.assertEqual(len(list((self.dir / "out" / "charts").glob("*.png"))), 5)

    def test_plain_data_folder_needs_no_config(self):
        proc = subprocess.run([sys.executable, str(ROOT / "run_analysis.py"), "--data", str(RAW),
                               "--out", str(self.dir / "out3")], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Publisher's declared", proc.stdout)
        self.assertEqual(len(list((self.dir / "out3" / "charts").glob("*.png"))), 5)

    def test_missing_column_is_explained(self):
        cfg = json.loads((self.dir / "config.json").read_text())
        del cfg["columns"]["fact_sales"]["net_amount"]
        bad = self.dir / "bad.json"
        bad.write_text(json.dumps(cfg))
        proc = subprocess.run([sys.executable, str(ROOT / "run_analysis.py"), "--config", str(bad),
                               "--out", str(self.dir / "out2")], cwd=ROOT, capture_output=True, text=True)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("fact_sales.revenue", proc.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
