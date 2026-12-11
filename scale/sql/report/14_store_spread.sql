-- The whole estate in one table: average daily revenue per store, latest year, by store type
WITH y AS (SELECT MAX(YEAR(sale_date)) AS latest FROM store_day),
per_store AS (
  SELECT store_key, SUM(revenue) / COUNT(DISTINCT sale_date) AS daily
  FROM store_day WHERE YEAR(sale_date) = (SELECT latest FROM y) GROUP BY 1)
SELECT COALESCE(s.store_type, 'All stores')                 AS store_type,
       COUNT(*)                                             AS stores,
       ROUND(QUANTILE_CONT(daily, 0.10), 0)                 AS p10_daily_revenue,
       ROUND(MEDIAN(daily), 0)                              AS median_daily_revenue,
       ROUND(QUANTILE_CONT(daily, 0.90), 0)                 AS p90_daily_revenue,
       ROUND(100 * SUM(daily) / (SELECT SUM(daily) FROM per_store), 1) AS share_of_revenue_pct
FROM per_store JOIN dim_store s USING (store_key)
GROUP BY ROLLUP (s.store_type)
ORDER BY GROUPING(s.store_type), median_daily_revenue DESC;
