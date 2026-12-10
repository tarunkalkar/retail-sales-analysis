-- Every check returns the number of offending rows. All must be 0.
-- The dataset is generated clean, so these prove it rather than fix it.
WITH f AS (SELECT * FROM fact_sales)
SELECT 'fact_sales.sale_id duplicated' AS check_name, COUNT(*) - COUNT(DISTINCT sale_id) AS bad_rows FROM f
UNION ALL SELECT 'dim_customer.customer_key duplicated', COUNT(*) - COUNT(DISTINCT customer_key) FROM dim_customer
UNION ALL SELECT 'dim_product.product_key duplicated',  COUNT(*) - COUNT(DISTINCT product_key)  FROM dim_product
UNION ALL SELECT 'dim_store.store_key duplicated',      COUNT(*) - COUNT(DISTINCT store_key)    FROM dim_store
UNION ALL SELECT 'dim_date.date_key duplicated',        COUNT(*) - COUNT(DISTINCT date_key)     FROM dim_date
UNION ALL SELECT 'orphan customer_key', COUNT(*) FROM f WHERE customer_key NOT IN (SELECT customer_key FROM dim_customer)
UNION ALL SELECT 'orphan store_key',    COUNT(*) FROM f WHERE store_key    NOT IN (SELECT store_key    FROM dim_store)
UNION ALL SELECT 'orphan product_key',  COUNT(*) FROM f WHERE product_key  NOT IN (SELECT product_key  FROM dim_product)
UNION ALL SELECT 'orphan date_key',     COUNT(*) FROM f WHERE date_key     NOT IN (SELECT date_key     FROM dim_date)
UNION ALL SELECT 'null in any fact column', COUNT(*) FROM f
  WHERE NOT (COLUMNS(*) IS NOT NULL)
UNION ALL SELECT 'duplicate line (all columns but sale_id)', COUNT(*) FROM (
  SELECT customer_key, store_key, product_key, date_key, time_of_day, quantity, discount_pct, revenue
  FROM f GROUP BY ALL HAVING COUNT(*) > 1)
UNION ALL SELECT 'fact category <> product category', COUNT(*) FROM f JOIN dim_product p USING (product_key) WHERE f.category <> p.category
UNION ALL SELECT 'quantity not a positive whole number', COUNT(*) FROM f WHERE quantity < 1 OR quantity <> FLOOR(quantity)
UNION ALL SELECT 'discount outside 0-30%', COUNT(*) FROM f WHERE discount_pct NOT BETWEEN 0 AND 0.3
UNION ALL SELECT 'revenue off formula by more than 5 cents', COUNT(*) FROM f
  WHERE ABS(revenue - quantity * unit_price * (1 - discount_pct)) > 0.05
UNION ALL SELECT 'sale before customer joined', COUNT(*) FROM f JOIN dim_date d USING (date_key) JOIN dim_customer c USING (customer_key) WHERE d.date < c.joined_on
UNION ALL SELECT 'sale before store opened',    COUNT(*) FROM f JOIN dim_date d USING (date_key) JOIN dim_store s USING (store_key)    WHERE d.date < s.opened_on
UNION ALL SELECT 'sale outside opening hours 09:00-21:00', COUNT(*) FROM f WHERE time_of_day < TIME '09:00:00' OR time_of_day >= TIME '21:00:00'
UNION ALL SELECT 'untrimmed text in dimensions', (SELECT COUNT(*) FROM dim_customer WHERE customer_name <> TRIM(customer_name) OR city <> TRIM(city))
                                               + (SELECT COUNT(*) FROM dim_product  WHERE product_name  <> TRIM(product_name));
