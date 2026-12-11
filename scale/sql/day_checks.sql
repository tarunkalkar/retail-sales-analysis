-- Check one store business day, line by line.
-- A line that breaks a rule is set aside with its reasons; every other line goes on to the
-- daily summaries. With a million stores some feed is always broken somewhere, so one bad
-- store must not hold back the other 999,999. run_at_scale.py holds back the whole day
-- only when the share of rejected lines passes --max-reject-pct.
--
-- Inputs: day_raw (the day's lines), dim_store, dim_product, dim_customer, fx_rates, and the
-- variables sale_date, currency (the reporting currency), max_discount, open_from, open_to.
CREATE OR REPLACE TEMP TABLE day_checked AS
WITH d AS (
  SELECT *,
         -- a resent line is kept once: both checks keep the first copy as it arrived (_row)
         ROW_NUMBER() OVER (PARTITION BY store_key, sale_id ORDER BY _row) AS id_copy,
         ROW_NUMBER() OVER (PARTITION BY store_key, customer_key, product_key, time_of_day, quantity,
                                         discount_pct, unit_price, revenue ORDER BY _row) AS line_copy
  FROM day_raw)
SELECT d.sale_id, d.store_key, d.customer_key, d.product_key, d.time_of_day, d.quantity, d.discount_pct,
       d.unit_price, d.revenue, d.unit_cost AS line_unit_cost, s.country, s.currency, p.category, p.unit_cost,
       CASE WHEN s.currency = getvariable('currency') THEN 1.0 ELSE fx.rate END AS rate,
       list_filter([
         CASE WHEN s.store_key IS NULL THEN 'unknown store' END,
         CASE WHEN p.product_key IS NULL THEN 'unknown product' END,
         CASE WHEN c.customer_key IS NULL THEN 'unknown customer' END,
         CASE WHEN d.quantity IS NULL OR d.revenue IS NULL OR d.unit_price IS NULL OR d.discount_pct IS NULL
              THEN 'missing value' END,
         CASE WHEN d.unit_cost < 0 THEN 'negative unit cost' END,
         CASE WHEN d.quantity < 1 OR d.quantity <> FLOOR(d.quantity) THEN 'quantity not a positive whole number' END,
         CASE WHEN d.discount_pct NOT BETWEEN 0 AND COALESCE(getvariable('max_discount'), 1)
              THEN 'discount outside 0% to the allowed maximum' END,
         CASE WHEN ABS(d.revenue - d.quantity * d.unit_price * (1 - d.discount_pct)) > 0.05
              THEN 'revenue off formula by more than 5 cents' END,
         CASE WHEN d.category IS NOT NULL AND d.category <> p.category THEN 'line category <> product category' END,
         CASE WHEN getvariable('sale_date') < s.opened_on THEN 'sale before store opened' END,
         CASE WHEN getvariable('sale_date') >= s.closed_on THEN 'sale after store closed' END,
         CASE WHEN getvariable('sale_date') < c.joined_on THEN 'sale before customer joined' END,
         CASE WHEN d.time_of_day < COALESCE(s.opens_at, getvariable('open_from'))
                OR d.time_of_day >= COALESCE(s.closes_at, getvariable('open_to'))
              THEN 'sale outside opening hours' END,
         CASE WHEN s.store_key IS NOT NULL AND s.currency <> getvariable('currency') AND fx.rate IS NULL
              THEN 'no exchange rate for the currency and date' END,
         CASE WHEN d.id_copy > 1 THEN 'sale_id repeated in the store' END,
         CASE WHEN d.line_copy > 1 THEN 'line repeated (all columns but sale_id)' END
       ], x -> x IS NOT NULL) AS reasons
FROM d
LEFT JOIN dim_store s    ON s.store_key = d.store_key
LEFT JOIN dim_product p  ON p.product_key = d.product_key
LEFT JOIN dim_customer c ON c.customer_key = d.customer_key
LEFT JOIN fx_rates fx    ON fx.currency = s.currency AND fx.date = getvariable('sale_date');

-- The clean lines, with amounts in the reporting currency and cost and profit per line.
-- revenue and unit_price are in the store's own currency. Cost is the line's own unit_cost
-- (local currency, cost at the time of sale) when the feed has one, otherwise the product's
-- standard unit_cost, which is in the reporting currency.
CREATE OR REPLACE TEMP VIEW clean AS
SELECT store_key, customer_key, category, country, discount_pct, time_of_day,
       CAST(quantity AS INTEGER)                                         AS quantity,
       revenue                                                           AS revenue_local,
       revenue * rate                                                    AS revenue,
       revenue * rate - quantity * COALESCE(line_unit_cost * rate, unit_cost) AS gross_profit,
       quantity * unit_price * rate                                      AS revenue_before_discount
FROM day_checked WHERE len(reasons) = 0;
