-- The daily summaries. Each store business day is read once and folded into these five
-- small tables, saved per day; every report question is then answered from them, never
-- from the raw lines again. Each block is one summary, named on its "-- summary:" line.
--
-- Sums (revenue, profit, lines, units) add up across days, stores and countries. A visit is
-- one customer at one store on one day, so visits also add up across days and stores.
-- Distinct customers do not add up, which is why customer_day exists.

-- summary: store_day
-- one row per store and category: what most questions need
SELECT store_key, category,
       COUNT(*)                      AS lines,
       SUM(quantity)::BIGINT         AS units,
       SUM(revenue_local)            AS revenue_local,
       SUM(revenue)                  AS revenue,
       SUM(gross_profit)             AS gross_profit,
       SUM(revenue_before_discount)  AS revenue_before_discount
FROM clean GROUP BY ALL;

-- summary: store_visits
SELECT store_key, COUNT(DISTINCT customer_key) AS visits
FROM clean GROUP BY ALL;

-- summary: discounts
SELECT country, category, discount_pct,
       COUNT(*)                      AS lines,
       SUM(revenue)                  AS revenue,
       SUM(gross_profit)             AS gross_profit,
       SUM((gross_profit < 0)::INT)::BIGINT AS lines_below_cost
FROM clean GROUP BY ALL;

-- summary: hours
-- time_of_day is the store's local time, so 6pm means 6pm wherever the store is
SELECT country, HOUR(time_of_day) AS hour, COUNT(*) AS lines, SUM(revenue) AS revenue
FROM clean GROUP BY ALL;

-- summary: customer_day
SELECT customer_key, SUM(revenue) AS revenue, COUNT(DISTINCT store_key) AS visits
FROM clean GROUP BY ALL;
