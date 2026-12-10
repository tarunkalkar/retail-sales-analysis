-- Revenue = active customers x visits per customer x revenue per visit
SELECT year,
       COUNT(DISTINCT customer_key)                                        AS active_customers,
       ROUND(COUNT(DISTINCT visit_id) / COUNT(DISTINCT customer_key), 2)   AS visits_per_customer,
       ROUND(SUM(revenue) / COUNT(DISTINCT visit_id), 2)                   AS revenue_per_visit,
       ROUND(SUM(revenue), 0)                                              AS revenue
FROM sales GROUP BY year ORDER BY year;
