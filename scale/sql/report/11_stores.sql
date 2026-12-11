-- The top stores by revenue (a league table of a million rows helps nobody; see
-- 14_store_spread for the whole estate). top_stores is set by run_at_scale.py.
WITH r AS (SELECT store_key, SUM(revenue) AS revenue, SUM(gross_profit) AS gross_profit FROM store_day GROUP BY 1),
v AS (SELECT store_key, SUM(visits) AS visits FROM store_visits GROUP BY 1)
SELECT s.store_name, s.store_type, s.country,
       ROUND(r.revenue, 0)                              AS revenue,
       v.visits                                         AS visits,
       ROUND(100 * r.gross_profit / r.revenue, 1)       AS gross_margin_pct
FROM r JOIN v USING (store_key) JOIN dim_store s USING (store_key)
ORDER BY r.revenue DESC, s.store_name
LIMIT getvariable('top_stores');
