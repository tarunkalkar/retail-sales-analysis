-- Monthly revenue with year-over-year growth, and what drove the 2025 increase
SELECT month,
       ROUND(SUM(revenue) FILTER (WHERE year = 2024), 0) AS revenue_2024,
       ROUND(SUM(revenue) FILTER (WHERE year = 2025), 0) AS revenue_2025,
       ROUND(100 * (SUM(revenue) FILTER (WHERE year = 2025) / SUM(revenue) FILTER (WHERE year = 2024) - 1), 1) AS yoy_pct
FROM sales GROUP BY month ORDER BY month;
