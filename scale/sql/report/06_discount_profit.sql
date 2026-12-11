-- Gross margin and loss-making lines by discount depth and category, all countries
SELECT category, discount_pct,
       SUM(lines)                                         AS sales_lines,
       ROUND(SUM(revenue), 0)                             AS revenue,
       ROUND(SUM(gross_profit), 0)                        AS gross_profit,
       ROUND(100 * SUM(gross_profit) / SUM(revenue), 1)   AS gross_margin_pct,
       SUM(lines_below_cost)                              AS lines_below_cost
FROM discounts
GROUP BY category, discount_pct
ORDER BY category, discount_pct;
