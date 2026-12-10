-- Load the five CSVs as tables (run from the project root)
CREATE OR REPLACE TABLE fact_sales   AS SELECT * FROM read_csv_auto('data/raw/fact_sales.csv');
CREATE OR REPLACE TABLE dim_customer AS SELECT * FROM read_csv_auto('data/raw/dim_customer.csv');
CREATE OR REPLACE TABLE dim_date     AS SELECT * FROM read_csv_auto('data/raw/dim_date.csv');
CREATE OR REPLACE TABLE dim_product  AS SELECT * FROM read_csv_auto('data/raw/dim_product.csv');
CREATE OR REPLACE TABLE dim_store    AS SELECT * FROM read_csv_auto('data/raw/dim_store.csv');
