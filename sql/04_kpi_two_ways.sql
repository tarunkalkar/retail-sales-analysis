-- The same KPI computed two ways, and why the answers differ.
-- 1) Average order value: per sales line vs per visit. A visit can hold several lines,
--    so dividing by lines understates what a customer spends per trip.
SELECT 'AOV per line (wrong grain)' AS kpi, ROUND(SUM(revenue) / COUNT(*), 2) AS value FROM sales
UNION ALL
SELECT 'AOV per visit (customer-store-day)', ROUND(SUM(revenue) / COUNT(DISTINCT visit_id), 2) FROM sales
UNION ALL
-- 2) Gross margin: weighted (total profit / total revenue) vs the plain average of the four
--    category margins. The plain average gives Grocery as much weight as Electronics.
SELECT 'Gross margin %, weighted', ROUND(100 * SUM(gross_profit) / SUM(revenue), 1) FROM sales
UNION ALL
SELECT 'Gross margin %, average of category margins',
       ROUND(AVG(m), 1) FROM (SELECT 100 * SUM(gross_profit) / SUM(revenue) AS m FROM sales GROUP BY category)
UNION ALL
-- 3) Repeat rate: "more than one visit ever" is ~100% and tells you nothing in a loyalty
--    base; "bought last year and again this year" is the retention question that matters.
SELECT 'Repeat rate %, >1 visit ever',
       ROUND(100 * AVG((v > 1)::INT), 1) FROM (SELECT customer_key, COUNT(DISTINCT visit_id) v FROM sales GROUP BY 1)
UNION ALL
SELECT 'Retention %, previous-year buyers who bought again in the latest year',
       ROUND(100 * AVG((latest)::INT), 1)
FROM (SELECT customer_key, BOOL_OR(year = (SELECT MAX(year) FROM sales)) latest FROM sales GROUP BY 1
      HAVING BOOL_OR(year = (SELECT MAX(year) FROM sales) - 1));
