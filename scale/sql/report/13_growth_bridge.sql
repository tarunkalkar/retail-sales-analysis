-- Where the change in revenue came from, latest year against the year before:
--   like-for-like  stores that sold in both years, at the previous year's exchange rates
--   new stores     stores with sales only in the latest year
--   closed stores  stores with sales only in the previous year
--   exchange rates the latest year at its own rates minus the same sales at last year's rates
-- The five steps add up exactly to the latest year's revenue.
WITH y AS (SELECT MAX(YEAR(sale_date)) AS latest FROM store_day),
d AS (
  SELECT d.store_key, s.currency, YEAR(d.sale_date) AS year, d.revenue, d.revenue_local
  FROM store_day d JOIN dim_store s USING (store_key)
  WHERE YEAR(d.sale_date) >= (SELECT latest FROM y) - 1),
rate AS (SELECT currency, SUM(revenue) / NULLIF(SUM(revenue_local), 0) AS prev_rate
         FROM d WHERE year = (SELECT latest FROM y) - 1 GROUP BY 1),
st AS (
  SELECT store_key,
         SUM(revenue) FILTER (WHERE year = (SELECT latest FROM y) - 1)                         AS prev,
         SUM(revenue) FILTER (WHERE year = (SELECT latest FROM y))                             AS latest,
         SUM(COALESCE(revenue_local * prev_rate, revenue)) FILTER (WHERE year = (SELECT latest FROM y)) AS latest_cc
  FROM d LEFT JOIN rate USING (currency) GROUP BY 1),
b AS (
  SELECT SUM(prev)                                                   AS prev,
         SUM(latest_cc - prev) FILTER (WHERE prev IS NOT NULL AND latest IS NOT NULL) AS lfl,
         SUM(latest_cc) FILTER (WHERE prev IS NULL)                  AS new_stores,
         -SUM(prev) FILTER (WHERE latest IS NULL)                    AS closed_stores,
         SUM(latest) - SUM(latest_cc)                                AS fx,
         SUM(latest)                                                 AS latest,
         COUNT(*) FILTER (WHERE prev IS NOT NULL AND latest IS NOT NULL) AS n_lfl,
         COUNT(*) FILTER (WHERE prev IS NULL)                        AS n_new,
         COUNT(*) FILTER (WHERE latest IS NULL)                      AS n_closed
  FROM st)
SELECT * FROM (VALUES
  (1, 'Revenue, previous year',                    (SELECT ROUND(prev, 0) FROM b),                   NULL),
  (2, 'Like-for-like stores, at constant currency', (SELECT ROUND(COALESCE(lfl, 0), 0) FROM b),       (SELECT n_lfl FROM b)),
  (3, 'New stores',                                (SELECT ROUND(COALESCE(new_stores, 0), 0) FROM b), (SELECT n_new FROM b)),
  (4, 'Closed stores',                             (SELECT ROUND(COALESCE(closed_stores, 0), 0) FROM b), (SELECT n_closed FROM b)),
  (5, 'Exchange rates',                            (SELECT ROUND(fx, 0) FROM b),                     NULL),
  (6, 'Revenue, latest year',                      (SELECT ROUND(latest, 0) FROM b),                 NULL)
) t(step, item, revenue, stores)
ORDER BY step;
