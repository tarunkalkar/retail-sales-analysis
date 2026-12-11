-- Monthly revenue, latest year against the year before, in the reporting currency
WITH s AS (SELECT YEAR(sale_date) AS year, MONTH(sale_date) AS month, revenue FROM store_day),
y AS (SELECT MAX(year) AS latest FROM s)
SELECT month,
       (SELECT latest FROM y) - 1                                                   AS prev_year,
       (SELECT latest FROM y)                                                       AS latest_year,
       ROUND(SUM(revenue) FILTER (WHERE year = (SELECT latest FROM y) - 1), 0)      AS revenue_prev_year,
       ROUND(SUM(revenue) FILTER (WHERE year = (SELECT latest FROM y)), 0)          AS revenue_latest_year,
       ROUND(100 * (SUM(revenue) FILTER (WHERE year = (SELECT latest FROM y))
                  / SUM(revenue) FILTER (WHERE year = (SELECT latest FROM y) - 1) - 1), 1) AS yoy_pct
FROM s GROUP BY month ORDER BY month;
