-- Headline KPIs by year and overall (NULL year = both years)
SELECT year,
       ROUND(SUM(revenue), 2)                                         AS net_revenue,
       ROUND(SUM(gross_profit), 2)                                    AS gross_profit,
       ROUND(100 * SUM(gross_profit) / SUM(revenue), 1)               AS gross_margin_pct,
       COUNT(*)                                                       AS sales_lines,
       COUNT(DISTINCT visit_id)                                       AS visits,
       SUM(quantity)                                                  AS units,
       COUNT(DISTINCT customer_key)                                   AS active_customers,
       ROUND(SUM(revenue) / COUNT(DISTINCT visit_id), 2)              AS aov_per_visit,
       ROUND(100 * (1 - SUM(revenue) / SUM(revenue_before_discount)), 1) AS discount_given_pct
FROM sales
GROUP BY ROLLUP (year)
ORDER BY year NULLS LAST;
