-- Revenue by day of week and local hour of day, all countries
SELECT ISODOW(sale_date) AS day_of_week, DAYNAME(sale_date) AS day_name, hour,
       SUM(lines) AS sales_lines, ROUND(SUM(revenue), 0) AS revenue
FROM hours GROUP BY ALL ORDER BY day_of_week, hour;
