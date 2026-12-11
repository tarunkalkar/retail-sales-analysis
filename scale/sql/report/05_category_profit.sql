-- Revenue share against gross-profit share by category
SELECT category,
       ROUND(SUM(revenue), 0)                                         AS revenue,
       ROUND(100 * SUM(revenue) / SUM(SUM(revenue)) OVER (), 1)       AS revenue_share_pct,
       ROUND(SUM(gross_profit), 0)                                    AS gross_profit,
       ROUND(100 * SUM(gross_profit) / SUM(SUM(gross_profit)) OVER (), 1) AS profit_share_pct,
       ROUND(100 * SUM(gross_profit) / SUM(revenue), 1)               AS gross_margin_pct,
       SUM(lines)                                                     AS sales_lines,
       ROUND(100 * SUM(lines) / SUM(SUM(lines)) OVER (), 1)           AS line_share_pct
FROM store_day
GROUP BY category
ORDER BY revenue DESC;
