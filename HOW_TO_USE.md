# How to use this project

There are three ways in, depending on how much time you have.

## 1. Read it (2 minutes, nothing to install)

- **[README.md](README.md)**: the question, the one-line answer, the data, the KPI definitions and the five charts.
- **[docs/summary.md](docs/summary.md)**: the findings and recommendations on one page.
- **[docs/cleaning_log.md](docs/cleaning_log.md)**: every data check and cleaning rule, with its row count.
- **[docs/how-it-was-made.pdf](docs/how-it-was-made.pdf)**: a step-by-step tutorial on how the project was built, which tool was used at each step, and what went wrong along the way. GitHub shows the PDF in the browser. [docs/how-it-was-made.html](docs/how-it-was-made.html) is the same tutorial as a web page: download it and open it in a browser.

## 2. Click through it (5 minutes, nothing to install)

[demo/index.html](demo/index.html) is an interactive walk-through. It covers the six steps, every SQL file with its result, the charts, a discount what-if simulator and the test run. GitHub shows HTML files as code, so you need a copy on your computer:

1. Click **Code → Download ZIP** at the top of the repository page, then unzip it.
2. Open `demo/index.html` in any browser.

The page works offline. Everything it shows is read from the project's own outputs.

## 3. Run it (10 minutes, Python 3.9 or later)

```bash
git clone https://github.com/tarunkalkar/retail-sales-analysis.git
cd retail-sales-analysis
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python run_analysis.py          # 19 checks, 10 tables, 5 charts
.venv/bin/python -m unittest -v           # 31 tests
```

On Windows, use `py -m venv .venv` and replace `.venv/bin/` with `.venv\Scripts\`.

`run_analysis.py` stops with an error if any data check finds a bad row, or if a total the data publisher declared doesn't reproduce. The results go to `outputs/tables/` (CSV) and `outputs/charts/` (PNG).

### Ask your own questions in SQL

DuckDB reads the CSVs directly, so no database server is needed. Start Python in the project folder:

```bash
.venv/bin/python
```

```python
import duckdb
con = duckdb.connect()
for f in ["00_load", "02_sales_view"]:
    con.execute(open(f"sql/{f}.sql").read())

# the joined view `sales` now has every column from all five tables
con.sql("""
    SELECT store_region, ROUND(SUM(revenue)) AS revenue,
           ROUND(100 * SUM(gross_profit) / SUM(revenue), 1) AS margin_pct
    FROM sales GROUP BY 1 ORDER BY 2 DESC
""").show()
```

### Change something and check it

1. Edit a query in `sql/`, or add a new numbered file. It runs in name order.
2. Run `.venv/bin/python run_analysis.py` again.
3. Run `.venv/bin/python -m unittest -v`. The tests recompute every number in plain Python. If a table or a sentence in the docs no longer matches, the failing test names the file and the value.
4. Rebuild the demo page with `.venv/bin/python demo/build_demo.py`.

## Project map

| Path | What it is |
|---|---|
| `data/raw/` | The five source CSVs, unchanged (synthetic data, CC0) |
| `sql/` | 12 queries: load, checks, the joined view, then one question per file |
| `run_analysis.py` | Runs every query, checks the results, writes tables and charts |
| `outputs/` | Result tables (CSV) and charts (PNG) |
| `tests/test_project.py` | 31 tests: independent numbers, pipeline, write-up claims, hygiene |
| `demo/` | The interactive walk-through page and the script that builds it |
| `docs/` | Summary, cleaning log, and the how-it-was-made tutorial (HTML and PDF) |

## Troubleshooting

| Problem | Fix |
|---|---|
| `ModuleNotFoundError: duckdb` | Run the commands with `.venv/bin/python`, not plain `python3` |
| `Ran 0 tests` | Run the tests from the project folder, not from inside `tests/` |
| The demo shows code on GitHub | Download the repository and open `demo/index.html` locally (section 2) |
| Charts look different | The versions in `requirements.txt` are pinned. Install exactly those. |
