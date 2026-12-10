-- Store league table with format, home-store share and margin
SELECT store_name, store_type, store_region,
       ROUND(SUM(revenue), 0)                                  AS revenue,
       COUNT(DISTINCT customer_key)                            AS customers,
       ROUND(100 * AVG((customer_city = store_city)::INT), 1)  AS home_store_line_pct,
       ROUND(100 * SUM(gross_profit) / SUM(revenue), 1)        AS gross_margin_pct
FROM sales GROUP BY ALL ORDER BY revenue DESC;
