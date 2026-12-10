-- Revenue by day of week and hour of day
SELECT day_of_week, day_name, HOUR(time_of_day) AS hour,
       COUNT(*) AS sales_lines, ROUND(SUM(revenue), 0) AS revenue
FROM sales GROUP BY ALL ORDER BY day_of_week, hour;
