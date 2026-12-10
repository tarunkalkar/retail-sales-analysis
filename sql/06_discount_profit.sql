-- Gross margin and loss-making lines by discount depth and category
SELECT category, discount_pct,
       COUNT(*)                                          AS sales_lines,
       ROUND(SUM(revenue), 0)                            AS revenue,
       ROUND(SUM(gross_profit), 0)                       AS gross_profit,
       ROUND(100 * SUM(gross_profit) / SUM(revenue), 1)  AS gross_margin_pct,
       SUM((gross_profit < 0)::INT)                      AS lines_below_cost
FROM sales
GROUP BY category, discount_pct
ORDER BY category, discount_pct;
