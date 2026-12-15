-- Deterministic seed data (no randomness, so test results are stable).
INSERT INTO shop.regions (name) VALUES ('North'),('South'),('East'),('West'),('Central');

INSERT INTO shop.categories (name) VALUES
 ('Electronics'),('Books'),('Home'),('Toys'),('Fashion'),('Sports'),('Grocery'),('Beauty');

INSERT INTO shop.products (name, category_id, unit_price, is_active)
SELECT 'Product ' || g, 1 + (g % 8), 50 + (g * 37 % 950), (g % 15 <> 0)
FROM generate_series(1, 60) g;

INSERT INTO shop.customers (full_name, email, phone, city, region_id, signup_date)
SELECT 'Customer ' || g,
       'customer' || g || '@example.com',
       '+91-9' || lpad((g * 7919 % 100000000)::text, 9, '0'),
       (ARRAY['Mumbai','Delhi','Chennai','Kolkata','Pune','Jaipur','Indore','Surat'])[1 + g % 8],
       1 + g % 5,
       current_date - ((g * 13) % 700)
FROM generate_series(1, 500) g;

INSERT INTO shop.orders (customer_id, order_date, status, total_amount)
SELECT 1 + (g * 7 % 500),
       current_date - ((g * 31) % 730),
       (ARRAY['placed','shipped','delivered','delivered','delivered','cancelled'])[1 + g % 6],
       0
FROM generate_series(1, 5000) g;

INSERT INTO shop.order_items (order_id, product_id, quantity, unit_price)
SELECT o.order_id, 1 + ((o.order_id * k) % 60), 1 + ((o.order_id + k) % 4), p.unit_price
FROM shop.orders o
CROSS JOIN generate_series(1, 3) k
JOIN shop.products p ON p.product_id = 1 + ((o.order_id * k) % 60);

UPDATE shop.orders o SET total_amount =
  (SELECT COALESCE(SUM(quantity * unit_price), 0) FROM shop.order_items i WHERE i.order_id = o.order_id);

INSERT INTO shop.payments (order_id, paid_at, method, amount)
SELECT order_id, order_date + interval '1 hour' * (order_id % 20),
       (ARRAY['card','upi','netbanking','cod','upi'])[1 + order_id % 5], total_amount
FROM shop.orders WHERE status <> 'cancelled';

INSERT INTO shop.employee_salaries
SELECT g, 'Employee ' || g, 30000 + g * 2500 FROM generate_series(1, 12) g;

GRANT SELECT ON ALL TABLES IN SCHEMA shop TO analyst;
