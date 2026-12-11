# How to use this project

There are five ways in, depending on how much time you have. The fourth runs the same analysis on your own data, and the fifth runs it for a chain of any size, up to a million stores around the world.

## 1. Read it (2 minutes, nothing to install)

- **[README.md](README.md)**: the question, the one-line answer, the data, the KPI definitions and the five charts.
- **[docs/summary.md](docs/summary.md)**: the findings and recommendations on one page.
- **[docs/cleaning_log.md](docs/cleaning_log.md)**: every data check and cleaning rule, with its row count.
- **[docs/scaling.md](docs/scaling.md)**: how the same analysis runs for a million stores in 33 countries, with measured times.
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
.venv/bin/python -m unittest -v           # 55 tests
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

## 4. Use it on your own data (any number of stores)

The analysis is not tied to the case study. It works for any shop whose sales can be exported as five tables: one row per sales line, plus customers, products, stores and dates. One store or five hundred, one year or ten.

### What your data needs

| Table | Required columns | Optional (filled in if missing) |
|---|---|---|
| sales lines | `customer_key`, `store_key`, `product_key`, `date_key`, `quantity`, `revenue` | `sale_id`, `time_of_day`, `discount_pct`, `unit_price`, `category` |
| products | `product_key`, `category`, `unit_cost` | `product_name`, `subcategory`, `brand`, `list_price` |
| customers | `customer_key` | `customer_name`, `segment`, `city`, `region`, `joined_on` |
| stores | `store_key` | `store_name`, `store_type`, `city`, `region`, `opened_on` |
| dates | `date_key`, `date` | `year`, `month`, `day_of_week`, `day_name`, `is_weekend`, `is_holiday` |

`revenue` is the net amount after discounts. `unit_cost` is what one unit costs you, which is what makes gross profit possible. Calendar columns are worked out from `date`. Without `time_of_day`, the "when people shop" chart shows days instead of hours.

### Steps

1. Export the five tables as CSV files into one folder, for example `my_data/`.
2. If the files are named `fact_sales.csv`, `dim_customer.csv`, `dim_product.csv`, `dim_store.csv` and `dim_date.csv` and use the column names above, run:
   ```bash
   .venv/bin/python run_analysis.py --data my_data --out my_outputs
   ```
3. Otherwise, copy `config.example.json` to `my_config.json` and edit it:
   - `files`: your file name for each table.
   - `columns`: your column name on the left, the name above on the right, such as `"net_amount": "revenue"`.
   - `rules` (optional): `max_discount` and `opening_hours` become integrity checks; `hours_note` is printed under the heatmap.
   - `data_dir`: the folder with your CSVs, relative to the config file.

   Then run `.venv/bin/python run_analysis.py --config my_config.json --out my_outputs`.
4. Read the first lines it prints. It lists any optional columns it filled in, and every integrity check must return 0. If a check fails, the run stops and names the check and the number of bad rows. Fix the data, or the rule in the config, and run again.
5. Open `my_outputs/charts/`. Every chart title is written from your numbers: the growth of your latest year against the year before, the category whose profit lags its revenue, the discount depth where margin turns negative, how concentrated your customers are, and your busiest day and hour.
6. Use `my_outputs/tables/` for the exact figures behind each chart, and the SQL in `sql/` to dig further (section 3).

## 5. Scale it up (a million stores, any number of countries)

Use this path when the sales lines no longer fit comfortably in memory, when they arrive every day, or when stores sell in more than one currency or time zone. [docs/scaling.md](docs/scaling.md) explains the design.

1. Try it on a generated chain. Start small, then go big:
   ```bash
   .venv/bin/python scale/generate_world.py --stores 10000 --days 7 --out world_lake
   .venv/bin/python scale/run_at_scale.py --lake world_lake --out world_out --max-discount 0.3
   ```
   `--stores 1000000` writes about 2 GB and runs in a few minutes on a laptop.
2. Or turn your own five CSV files into a lake. It takes the same config file as section 4:
   ```bash
   .venv/bin/python scale/to_lake.py --config my_config.json --out my_lake --country GB --currency GBP
   .venv/bin/python scale/run_at_scale.py --lake my_lake --out my_scale_outputs --currency GBP
   ```
3. Read the first lines it prints: how many days are new, how many lines each day had, and how many were set aside. `tables/01_rejected_lines.csv` gives the reasons, and `tables/00_days.csv` shows any day held back because too much of it was broken.
4. Add new days to `sales/` and run again. Only the new or changed days are read. Keep the `state` folder between runs: it holds the daily summaries.
5. The results go to `tables/` with the same numbered questions as the case study, plus `12_countries` (growth reported and at constant currency), `13_growth_bridge` (like-for-like, new stores, closed stores, exchange rates) and `14_store_spread`. `charts/` holds the growth bridge and growth by country, and `run_log.json` holds the counts and timings.

## Project map

| Path | What it is |
|---|---|
| `data/raw/` | The five source CSVs, unchanged (synthetic data, CC0) |
| `sql/` | 12 queries: load, checks, the joined view, then one question per file |
| `run_analysis.py` | Runs every query, checks the results, writes tables and charts; `--data`, `--config`, `--out` for your own data |
| `config.json`, `config.example.json` | The case study's settings, and a template for yours |
| `outputs/` | Result tables (CSV) and charts (PNG) |
| `tests/test_project.py` | 37 tests: independent numbers, pipeline, write-up claims, hygiene, and a second shop |
| `scale/` | The same analysis at any size: `generate_world.py` (a synthetic worldwide chain), `to_lake.py` (CSVs to a Parquet lake), `run_at_scale.py`, and its SQL |
| `outputs/world/` | Tables, charts and run log of the 1,000,000-store run |
| `tests/test_scale.py` | 18 tests: the scale path gives the case study's answers, catches every planted error, applies exchange rates, and reruns only what changed |
| `demo/` | The interactive walk-through page and the script that builds it |
| `docs/` | Summary, cleaning log, and the how-it-was-made tutorial (HTML and PDF) |

## Troubleshooting

| Problem | Fix |
|---|---|
| `ModuleNotFoundError: duckdb` | Run the commands with `.venv/bin/python`, not plain `python3` |
| `Ran 0 tests` | Run the tests from the project folder, not from inside `tests/` |
| The demo shows code on GitHub | Download the repository and open `demo/index.html` locally (section 2) |
| Charts look different | The versions in `requirements.txt` are pinned. Install exactly those. |
| `Missing required columns: ...` | Map your column names under `columns` in your config |
| A check fails on your data | The run names the check and how many rows. Fix those rows, or change the rule in `rules` |
| A day is `HELD BACK` at scale | More than `--max-reject-pct` of its lines broke a rule. See `tables/01_rejected_lines.csv`, fix the feed, and run again |
| A big run runs out of memory | Pass `--memory-limit 8GB` (DuckDB then spills to disk), or split each day into more, smaller files |
