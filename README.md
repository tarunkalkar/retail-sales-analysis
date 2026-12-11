# Retail Sales Analysis (SQL joins, data cleaning, KPIs)

> **This data is synthetic.** It is Misata Studio's free "Retail star schema" (CC0): 20 generated stores, 2,000 generated loyalty customers, 2024–2025. It is not a real company's data. The publisher set some totals on purpose (category shares, the monthly revenue curve); this project reproduces them as a check.

**Question:** Where does this 20-store chain make its money, and what is quietly costing it profit?

**Answer in one line:** Revenue grew 19.8% in 2025 on more customers, but Electronics, the biggest category at 42% of revenue, earns only 26% of gross profit, and every Electronics line sold at 30% off loses money.

Open [`demo/index.html`](demo/index.html) in a browser for an interactive walk-through: the six steps, every SQL file with its result, the charts, a discount what-if simulator and the test run. `demo/build_demo.py` rebuilds it from the project's own output.

New here? [HOW_TO_USE.md](HOW_TO_USE.md) explains how to read, click through or run the project. [How it was made](docs/how-it-was-made.pdf) is a step-by-step tutorial of the build, also as a [web page](docs/how-it-was-made.html).

Read the [one-page summary](docs/summary.md) for findings and recommendations, and the [cleaning log](docs/cleaning_log.md) for every check and rule with its row count.

## Data

```mermaid
erDiagram
    dim_customer ||--o{ fact_sales : "customer_key"
    dim_product  ||--o{ fact_sales : "product_key"
    dim_store    ||--o{ fact_sales : "store_key"
    dim_date     ||--o{ fact_sales : "date_key"
    fact_sales {
        int sale_id PK
        int customer_key FK
        int store_key FK
        int product_key FK
        int date_key FK
        time time_of_day
        string category
        int quantity
        float discount_pct
        float unit_price
        float revenue
    }
    dim_customer {
        int customer_key PK
        string segment
        string city
        string region
        date joined_on
    }
    dim_product {
        int product_key PK
        string category
        string subcategory
        string brand
        float unit_cost
        float list_price
    }
    dim_store {
        int store_key PK
        string store_type
        string city
        string region
        date opened_on
    }
    dim_date {
        int date_key PK
        date date
        int year
        int month
        bool is_weekend
        bool is_holiday
    }
```

| Table | Rows |
|---|---|
| fact_sales (one row per sales line) | 43,900 |
| dim_customer | 2,000 |
| dim_product | 400 |
| dim_date | 731 |
| dim_store | 20 |

Source: <https://www.misata.studio/datasets/retail-star-schema>. The five CSVs download individually from that page, and are saved in `data/raw/` as downloaded on 10 December 2026.

## KPI definitions

| KPI | Formula | Grain |
|---|---|---|
| Net revenue | `SUM(revenue)`, after line discounts; the data has no returns | line |
| Gross profit | `SUM(revenue − quantity × unit_cost)` | line |
| Gross margin | gross profit ÷ net revenue, **weighted** | any |
| Visit | one customer at one store on one day (no order ID in the data) | customer × store × day |
| AOV | net revenue ÷ visits | visit |
| Retention | share of 2024 buyers who bought again in 2025 | customer |

### One KPI computed two ways (`sql/04_kpi_two_ways.sql`)

| KPI | Way 1 | Way 2 | Why they differ |
|---|---|---|---|
| AOV | $56.24 per line | **$61.78 per visit** | A visit can hold several lines; dividing by lines is the wrong grain |
| Gross margin | 34.6%, average of category margins | **32.5%, weighted** | The plain average gives Grocery the same weight as Electronics |
| Repeat rate | 99.8%, more than one visit ever | **99.1%, 2024 buyers back in 2025** | In a loyalty base almost everyone repeats, so "repeat rate" says little; year-on-year retention is the question to ask |

## Findings

| | |
|---|---|
| ![](outputs/charts/1_revenue_growth.png) | ![](outputs/charts/2_revenue_vs_profit.png) |
| ![](outputs/charts/3_discount_vs_margin.png) | ![](outputs/charts/4_customer_concentration.png) |
| ![](outputs/charts/5_when_people_shop.png) | |

## Run it

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python run_analysis.py
.venv/bin/python -m unittest -v      # 55 tests
```

`run_analysis.py` loads the CSVs into DuckDB and asserts that all 19 integrity checks return 0. It also checks that the publisher's declared totals reproduce (they are listed in `config.json`). It then runs every query in `sql/`, writes each result to `outputs/tables/`, and draws the charts in `outputs/charts/`.

`tests/test_project.py` recomputes every headline number from the raw CSVs in plain Python, without DuckDB or SQL, and checks that the saved tables and every number quoted in this README, the summary and the cleaning log match it.

| File | What it answers |
|---|---|
| `sql/00_load.sql` | Loads the five CSVs |
| `sql/01_integrity_checks.sql` | 19 checks that must each return 0 |
| `sql/02_sales_view.sql` | The four-way join, gross profit and visit ID |
| `sql/03_headline_kpis.sql` | KPIs by year |
| `sql/04_kpi_two_ways.sql` | AOV, margin and repeat rate, each two ways |
| `sql/05_category_profit.sql` | Revenue share against profit share |
| `sql/06_discount_profit.sql` | Margin by discount depth and category |
| `sql/07_customer_concentration.sql` | Revenue share of the top customers |
| `sql/08_growth.sql`, `sql/09_growth_drivers.sql` | Year-over-year growth and its drivers |
| `sql/10_when_people_shop.sql` | Revenue by day and hour |
| `sql/11_stores.sql` | Store league table |

## Use it on your own data

Nothing in the pipeline is tied to this dataset. It runs on any retail sales data in the same five-table shape, for any number of stores, customers, products, categories and years:

```bash
.venv/bin/python run_analysis.py --data path/to/your_csvs --out your_outputs
```

If your files or columns have other names, copy `config.example.json`, map them there and run with `--config`. The same file holds your shop's own rules (deepest discount, opening hours), which the integrity checks then enforce. A missing required column stops the run with a message that names it; optional columns are derived or filled. [HOW_TO_USE.md](HOW_TO_USE.md#4-use-it-on-your-own-data-any-number-of-stores) walks through it. A test runs a second, very different shop (3 stores, 3 years, other categories and column names) through the whole pipeline on every run.

## Scale it to a million stores

[`scale/`](scale) runs the same analysis for a chain of any size, in any number of countries and currencies. Each store's business day lands as Parquet files and is checked line by line. A bad line is set aside with its reason instead of stopping the run. Each day is then folded once into five small summaries, in one reporting currency, and every question is answered from those summaries. A rerun only processes new or changed days. On the 20-store case study it gives the same tables as `run_analysis.py`, and the tests check this on every run.

Tested on a generated chain of 1,000,000 stores in 33 countries and 29 currencies: 108 million sales lines, about 7.7 million a day, run on one laptop. [docs/scaling.md](docs/scaling.md) explains what changes at that size and why, gives the measured times, and estimates what a billion lines a day would take.

```bash
.venv/bin/python scale/generate_world.py --stores 10000 --days 7 --out world_lake
.venv/bin/python scale/run_at_scale.py --lake world_lake --out world_out --max-discount 0.3
```

| | |
|---|---|
| ![](outputs/world/charts/1_growth_bridge.png) | ![](outputs/world/charts/2_country_growth.png) |

## Resume line

Analysed 43,900 sales lines across a 5-table star schema (synthetic retail data) in SQL/DuckDB to find where a 20-store chain makes its profit. Found that Electronics delivers 42% of revenue but 26% of gross profit, and loses money at 30% discounts. Recommended capping Electronics discounts at 20% and setting discount depth per category. Scaled the pipeline to 1,000,000 stores in 33 countries (108M lines, incremental daily summaries, multi-currency), with tests proving the summaries match the line-level results.

## Licence

The code and write-up are under the [MIT licence](LICENSE). The data in `data/raw/` is Misata Studio's synthetic retail star schema, released under CC0.
