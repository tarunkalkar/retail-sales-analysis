-- Headline KPIs by year and overall (NULL year = all years), from the daily summaries.
-- Same columns as sql/03_headline_kpis.sql. Distinct customers come from customer_day,
-- because they cannot be added up across days.
WITH a AS (
  SELECT year, SUM(revenue) AS revenue, SUM(gross_profit) AS gross_profit, SUM(lines) AS lines,
         SUM(units) AS units, SUM(revenue_before_discount) AS rbd
  FROM (SELECT YEAR(sale_date) AS year, * FROM store_day) GROUP BY ROLLUP (year)),
v AS (SELECT year, SUM(visits) AS visits
      FROM (SELECT YEAR(sale_date) AS year, visits FROM store_visits) GROUP BY ROLLUP (year)),
c AS (SELECT year, COUNT(DISTINCT customer_key) AS customers
      FROM (SELECT YEAR(sale_date) AS year, customer_key FROM customer_day) GROUP BY ROLLUP (year))
SELECT a.year,
       ROUND(a.revenue, 2)                            AS net_revenue,
       ROUND(a.gross_profit, 2)                       AS gross_profit,
       ROUND(100 * a.gross_profit / a.revenue, 1)     AS gross_margin_pct,
       a.lines                                        AS sales_lines,
       v.visits                                       AS visits,
       a.units                                        AS units,
       c.customers                                    AS active_customers,
       ROUND(a.revenue / v.visits, 2)                 AS aov_per_visit,
       ROUND(100 * (1 - a.revenue / a.rbd), 1)        AS discount_given_pct
FROM a JOIN v ON a.year IS NOT DISTINCT FROM v.year
       JOIN c ON a.year IS NOT DISTINCT FROM c.year
ORDER BY a.year NULLS LAST;
