-- Every country: revenue in the reporting currency, and growth two ways.
-- Reported growth converts each year at its own exchange rates. Constant-currency growth
-- converts the latest year at the previous year's rates, so it shows what the stores did,
-- not what the currency did.
WITH y AS (SELECT MAX(YEAR(sale_date)) AS latest FROM store_day),
d AS (
  SELECT s.country, s.country_name, s.continent, s.currency, d.store_key,
         YEAR(d.sale_date) = (SELECT latest FROM y)     AS is_latest,
         YEAR(d.sale_date) = (SELECT latest FROM y) - 1 AS is_prev,
         d.revenue, d.revenue_local, d.gross_profit
  FROM store_day d JOIN dim_store s USING (store_key)),
rate AS (SELECT currency, SUM(revenue) / NULLIF(SUM(revenue_local), 0) AS prev_rate FROM d WHERE is_prev GROUP BY 1),
c AS (
  SELECT country, ANY_VALUE(country_name) AS country_name, ANY_VALUE(continent) AS continent, ANY_VALUE(currency) AS currency,
         COUNT(DISTINCT store_key) FILTER (WHERE is_latest)                         AS stores_latest_year,
         SUM(revenue) FILTER (WHERE is_prev)                                        AS rev_prev,
         SUM(revenue) FILTER (WHERE is_latest)                                      AS rev_latest,
         SUM(COALESCE(revenue_local * prev_rate, revenue)) FILTER (WHERE is_latest) AS rev_latest_cc,
         SUM(gross_profit) FILTER (WHERE is_prev)                                   AS gp_prev,
         SUM(gross_profit) FILTER (WHERE is_latest)                                 AS gp_latest
  FROM d LEFT JOIN rate USING (currency) GROUP BY country)
SELECT country, country_name, continent, currency, stores_latest_year,
       ROUND(rev_prev, 0)                                            AS revenue_prev_year,
       ROUND(rev_latest, 0)                                          AS revenue_latest_year,
       ROUND(100 * rev_latest / SUM(rev_latest) OVER (), 1)          AS share_of_latest_pct,
       ROUND(100 * (rev_latest / rev_prev - 1), 1)                   AS growth_reported_pct,
       ROUND(100 * (rev_latest_cc / rev_prev - 1), 1)                AS growth_constant_currency_pct,
       ROUND(100 * gp_prev / rev_prev, 1)                            AS margin_prev_pct,
       ROUND(100 * gp_latest / rev_latest, 1)                        AS margin_latest_pct
FROM c ORDER BY rev_latest DESC NULLS LAST, country;
