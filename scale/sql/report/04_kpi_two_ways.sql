-- The same KPI computed two ways, from the daily summaries. Same rows as sql/04_kpi_two_ways.sql.
WITH t AS (SELECT SUM(revenue) AS r, SUM(lines) AS n, SUM(gross_profit) AS gp FROM store_day),
v AS (SELECT SUM(visits) AS visits FROM store_visits),
y AS (SELECT MAX(YEAR(sale_date)) AS latest FROM customer_day),
cust AS (
  SELECT customer_key, SUM(visits) AS visits,
         BOOL_OR(YEAR(sale_date) = (SELECT latest FROM y))     AS latest,
         BOOL_OR(YEAR(sale_date) = (SELECT latest FROM y) - 1) AS prev
  FROM customer_day GROUP BY 1)
SELECT 'AOV per line (wrong grain)' AS kpi, ROUND((SELECT r FROM t) / (SELECT n FROM t), 2) AS value
UNION ALL
SELECT 'AOV per visit (customer-store-day)', ROUND((SELECT r FROM t) / (SELECT visits FROM v), 2)
UNION ALL
SELECT 'Gross margin %, weighted', ROUND(100 * (SELECT gp FROM t) / (SELECT r FROM t), 1)
UNION ALL
SELECT 'Gross margin %, average of category margins',
       ROUND(AVG(m), 1) FROM (SELECT 100 * SUM(gross_profit) / SUM(revenue) AS m FROM store_day GROUP BY category)
UNION ALL
SELECT 'Repeat rate %, >1 visit ever', ROUND(100 * AVG((visits > 1)::INT), 1) FROM cust
UNION ALL
SELECT 'Retention %, previous-year buyers who bought again in the latest year',
       ROUND(100 * AVG((latest)::INT), 1) FROM cust WHERE prev;
