-- How concentrated revenue is. customers_using_all_stores is left out: with a million
-- stores no customer uses them all.
WITH per_customer AS (
  SELECT customer_key, SUM(revenue) AS revenue, SUM(visits) AS visits FROM customer_day GROUP BY 1),
ranked AS (
  SELECT *, ROW_NUMBER() OVER (ORDER BY revenue DESC) AS rn, COUNT(*) OVER () AS n FROM per_customer)
SELECT COUNT(*)                                                                 AS customers,
       ROUND(100 * SUM(revenue) FILTER (WHERE rn <= n * 0.01) / SUM(revenue), 1) AS top_1pct_share,
       ROUND(100 * SUM(revenue) FILTER (WHERE rn <= n * 0.10) / SUM(revenue), 1) AS top_10pct_share,
       ROUND(100 * SUM(revenue) FILTER (WHERE rn <= n * 0.20) / SUM(revenue), 1) AS top_20pct_share,
       ROUND(100 * SUM(revenue) FILTER (WHERE rn > n * 0.50) / SUM(revenue), 1)  AS bottom_50pct_share,
       MEDIAN(visits)                                                           AS median_visits,
       MAX(visits)                                                              AS max_visits
FROM ranked;
