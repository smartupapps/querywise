-- QueryWise sample shop database (PostgreSQL). Loaded by the sampledb container.
CREATE SCHEMA shop;

CREATE TABLE shop.regions (
    region_id SERIAL PRIMARY KEY,
    name      VARCHAR(50) NOT NULL
);
CREATE TABLE shop.customers (
    customer_id SERIAL PRIMARY KEY,
    full_name   VARCHAR(100) NOT NULL,
    email       VARCHAR(150) NOT NULL,
    phone       VARCHAR(30),
    city        VARCHAR(60) NOT NULL,
    region_id   INT NOT NULL REFERENCES shop.regions(region_id),
    signup_date DATE NOT NULL
);
CREATE TABLE shop.categories (
    category_id SERIAL PRIMARY KEY,
    name        VARCHAR(60) NOT NULL
);
CREATE TABLE shop.products (
    product_id  SERIAL PRIMARY KEY,
    name        VARCHAR(100) NOT NULL,
    category_id INT NOT NULL REFERENCES shop.categories(category_id),
    unit_price  NUMERIC(10,2) NOT NULL,
    is_active   BOOLEAN NOT NULL DEFAULT TRUE
);
CREATE TABLE shop.orders (
    order_id     SERIAL PRIMARY KEY,
    customer_id  INT NOT NULL REFERENCES shop.customers(customer_id),
    order_date   DATE NOT NULL,
    status       VARCHAR(20) NOT NULL
                 CHECK (status IN ('placed', 'shipped', 'delivered', 'cancelled')),
    total_amount NUMERIC(12,2) NOT NULL DEFAULT 0
);
CREATE TABLE shop.order_items (
    order_item_id SERIAL PRIMARY KEY,
    order_id      INT NOT NULL REFERENCES shop.orders(order_id),
    product_id    INT NOT NULL REFERENCES shop.products(product_id),
    quantity      INT NOT NULL CHECK (quantity > 0),
    unit_price    NUMERIC(10,2) NOT NULL
);
CREATE TABLE shop.payments (
    payment_id SERIAL PRIMARY KEY,
    order_id   INT NOT NULL REFERENCES shop.orders(order_id),
    paid_at    TIMESTAMP NOT NULL,
    method     VARCHAR(20) NOT NULL CHECK (method IN ('card', 'upi', 'netbanking', 'cod')),
    amount     NUMERIC(12,2) NOT NULL
);
CREATE TABLE shop.employee_salaries (  -- excluded by default in QueryWise
    employee_id    INT PRIMARY KEY,
    full_name      VARCHAR(100) NOT NULL,
    monthly_salary NUMERIC(12,2) NOT NULL
);

COMMENT ON TABLE shop.customers IS 'Registered shoppers';
COMMENT ON COLUMN shop.customers.email IS 'Personal data';
COMMENT ON COLUMN shop.customers.phone IS 'Personal data';
COMMENT ON TABLE shop.orders IS 'One row per order placed';
COMMENT ON COLUMN shop.orders.status IS 'placed, shipped, delivered or cancelled';
COMMENT ON TABLE shop.payments IS 'One payment per order';
COMMENT ON TABLE shop.employee_salaries IS 'HR data, not for analysis';

-- Local only: a per-user login with read access, for testing
CREATE ROLE analyst LOGIN PASSWORD 'analyst';
GRANT USAGE ON SCHEMA shop TO analyst;
GRANT SELECT ON ALL TABLES IN SCHEMA shop TO analyst;
