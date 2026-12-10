-- Load the five tables. run_analysis.py sets data_dir (default data/raw) and, when your
-- files have other names, file_<table> (see config.example.json).
CREATE OR REPLACE TABLE fact_sales   AS SELECT * FROM read_csv_auto(COALESCE(getvariable('data_dir'), 'data/raw') || '/' || COALESCE(getvariable('file_fact_sales'),   'fact_sales.csv'));
CREATE OR REPLACE TABLE dim_customer AS SELECT * FROM read_csv_auto(COALESCE(getvariable('data_dir'), 'data/raw') || '/' || COALESCE(getvariable('file_dim_customer'), 'dim_customer.csv'));
CREATE OR REPLACE TABLE dim_date     AS SELECT * FROM read_csv_auto(COALESCE(getvariable('data_dir'), 'data/raw') || '/' || COALESCE(getvariable('file_dim_date'),     'dim_date.csv'));
CREATE OR REPLACE TABLE dim_product  AS SELECT * FROM read_csv_auto(COALESCE(getvariable('data_dir'), 'data/raw') || '/' || COALESCE(getvariable('file_dim_product'),  'dim_product.csv'));
CREATE OR REPLACE TABLE dim_store    AS SELECT * FROM read_csv_auto(COALESCE(getvariable('data_dir'), 'data/raw') || '/' || COALESCE(getvariable('file_dim_store'),    'dim_store.csv'));
