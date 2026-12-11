-- Revenue = active customers x visits per customer x revenue per visit
WITH r AS (SELECT YEAR(sale_date) AS year, SUM(revenue) AS revenue FROM store_day GROUP BY 1),
v AS (SELECT YEAR(sale_date) AS year, SUM(visits) AS visits FROM store_visits GROUP BY 1),
c AS (SELECT YEAR(sale_date) AS year, COUNT(DISTINCT customer_key) AS customers FROM customer_day GROUP BY 1)
SELECT year,
       c.customers                                 AS active_customers,
       ROUND(v.visits / c.customers, 2)            AS visits_per_customer,
       ROUND(r.revenue / v.visits, 2)              AS revenue_per_visit,
       ROUND(r.revenue, 0)                         AS revenue
FROM r JOIN v USING (year) JOIN c USING (year) ORDER BY year;
