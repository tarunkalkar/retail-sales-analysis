-- One wide view joining the fact table to all four dimensions.
-- cogs = quantity x unit_cost; a "visit" = one customer at one store on one day
-- (the data has no order id, see the cleaning log).
CREATE OR REPLACE VIEW sales AS
SELECT f.sale_id, f.customer_key, f.store_key, f.product_key, f.date_key, f.time_of_day,
       f.category, CAST(f.quantity AS INTEGER) AS quantity, f.discount_pct, f.unit_price, f.revenue,
       f.quantity * p.unit_cost              AS cogs,
       f.revenue - f.quantity * p.unit_cost  AS gross_profit,
       f.quantity * f.unit_price             AS revenue_before_discount,
       d.date, d.year, d.month, d.day_of_week, d.day_name, d.is_weekend, d.is_holiday,
       p.product_name, p.subcategory, p.brand, p.unit_cost, p.list_price,
       c.segment, c.city AS customer_city, c.joined_on,
       s.store_name, s.city AS store_city, s.region AS store_region, s.store_type,
       (f.customer_key, f.store_key, f.date_key) AS visit_id
FROM fact_sales f
JOIN dim_date d     USING (date_key)
JOIN dim_product p  USING (product_key)
JOIN dim_customer c USING (customer_key)
JOIN dim_store s    USING (store_key);
