-- Medallion pilot, step 2 of 5: the shop source data that bronze (ShopDB) copies.
-- Run as the RDS master user, connected to shop_db (see medallion/README.md). It is plain DDL and INSERTs
-- so that test_medallion.py can also run it unchanged against SQLite.
-- Deliberately bad orders: O0025..O0031. See medallion/expected_counts.json for the resulting counts.
DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS customers;

CREATE TABLE customers (
    id      VARCHAR(20)  NOT NULL PRIMARY KEY,
    name    VARCHAR(100) NOT NULL,
    email   VARCHAR(120),
    country VARCHAR(2)
);

CREATE TABLE orders (
    id          VARCHAR(20) NOT NULL PRIMARY KEY,
    customer_id VARCHAR(20),
    order_date  DATE,
    amount      NUMERIC(12, 2),
    currency    VARCHAR(10),
    status      VARCHAR(20)
);

INSERT INTO customers (id, name, email, country) VALUES ('C0001', 'Alice Archer', 'alice@example.com', 'US');
INSERT INTO customers (id, name, email, country) VALUES ('C0002', 'Bruno Baptiste', 'bruno@example.com', 'FR');
INSERT INTO customers (id, name, email, country) VALUES ('C0003', 'Chen Wei', 'chen@example.com', 'GB');
INSERT INTO customers (id, name, email, country) VALUES ('C0004', 'Dana Dietrich', 'dana@example.com', 'DE');
INSERT INTO customers (id, name, email, country) VALUES ('C0005', 'Elena Estrada', 'elena@example.com', 'US');
INSERT INTO customers (id, name, email, country) VALUES ('C0006', 'Farid Farouk', 'farid@example.com', 'CA');
INSERT INTO customers (id, name, email, country) VALUES ('C0007', 'Grace Gupta', 'grace@example.com', 'GB');
INSERT INTO customers (id, name, email, country) VALUES ('C0008', 'Hugo Hansen', 'hugo@example.com', 'DE');
INSERT INTO customers (id, name, email, country) VALUES ('C0009', 'Ines Iglesias', 'ines@example.com', 'FR');
INSERT INTO customers (id, name, email, country) VALUES ('C0010', 'Jonas Jensen', 'jonas@example.com', 'US');

INSERT INTO orders (id, customer_id, order_date, amount, currency, status) VALUES ('O0001', 'C0001', '2026-11-01', 17.13, 'EUR', 'SHIPPED');
INSERT INTO orders (id, customer_id, order_date, amount, currency, status) VALUES ('O0002', 'C0002', '2026-11-02', 24.26, 'GBP', 'SHIPPED');
INSERT INTO orders (id, customer_id, order_date, amount, currency, status) VALUES ('O0003', 'C0003', '2026-11-03', 31.39, 'USD', 'SHIPPED');
INSERT INTO orders (id, customer_id, order_date, amount, currency, status) VALUES ('O0004', 'C0004', '2026-11-04', 38.52, 'EUR', 'PLACED');
INSERT INTO orders (id, customer_id, order_date, amount, currency, status) VALUES ('O0005', 'C0005', '2026-11-05', 45.65, 'GBP', 'SHIPPED');
INSERT INTO orders (id, customer_id, order_date, amount, currency, status) VALUES ('O0006', 'C0006', '2026-11-06', 52.78, 'USD', 'SHIPPED');
INSERT INTO orders (id, customer_id, order_date, amount, currency, status) VALUES ('O0007', 'C0007', '2026-11-07', 59.91, 'EUR', 'SHIPPED');
INSERT INTO orders (id, customer_id, order_date, amount, currency, status) VALUES ('O0008', 'C0008', '2026-11-08', 66.04, 'GBP', 'PLACED');
INSERT INTO orders (id, customer_id, order_date, amount, currency, status) VALUES ('O0009', 'C0009', '2026-11-09', 73.17, 'USD', 'SHIPPED');
INSERT INTO orders (id, customer_id, order_date, amount, currency, status) VALUES ('O0010', 'C0010', '2026-11-10', 80.30, 'EUR', 'SHIPPED');
INSERT INTO orders (id, customer_id, order_date, amount, currency, status) VALUES ('O0011', 'C0001', '2026-11-11', 87.43, 'GBP', 'SHIPPED');
INSERT INTO orders (id, customer_id, order_date, amount, currency, status) VALUES ('O0012', 'C0002', '2026-11-12', 94.56, 'USD', 'PLACED');
INSERT INTO orders (id, customer_id, order_date, amount, currency, status) VALUES ('O0013', 'C0003', '2026-11-13', 101.69, 'EUR', 'SHIPPED');
INSERT INTO orders (id, customer_id, order_date, amount, currency, status) VALUES ('O0014', 'C0004', '2026-11-14', 108.82, 'GBP', 'SHIPPED');
INSERT INTO orders (id, customer_id, order_date, amount, currency, status) VALUES ('O0015', 'C0005', '2026-11-15', 115.95, 'USD', 'SHIPPED');
INSERT INTO orders (id, customer_id, order_date, amount, currency, status) VALUES ('O0016', 'C0006', '2026-11-16', 122.08, 'EUR', 'PLACED');
INSERT INTO orders (id, customer_id, order_date, amount, currency, status) VALUES ('O0017', 'C0007', '2026-11-17', 129.21, 'GBP', 'SHIPPED');
INSERT INTO orders (id, customer_id, order_date, amount, currency, status) VALUES ('O0018', 'C0008', '2026-11-18', 136.34, 'USD', 'SHIPPED');
INSERT INTO orders (id, customer_id, order_date, amount, currency, status) VALUES ('O0019', 'C0009', '2026-11-19', 143.47, 'EUR', 'SHIPPED');
INSERT INTO orders (id, customer_id, order_date, amount, currency, status) VALUES ('O0020', 'C0010', '2026-11-20', 150.60, 'GBP', 'PLACED');
INSERT INTO orders (id, customer_id, order_date, amount, currency, status) VALUES ('O0021', 'C0001', '2026-11-21', 157.73, 'USD', 'SHIPPED');
INSERT INTO orders (id, customer_id, order_date, amount, currency, status) VALUES ('O0022', 'C0002', '2026-11-22', 164.86, 'EUR', 'SHIPPED');
INSERT INTO orders (id, customer_id, order_date, amount, currency, status) VALUES ('O0023', 'C0003', '2026-11-23', 171.99, 'GBP', 'SHIPPED');
INSERT INTO orders (id, customer_id, order_date, amount, currency, status) VALUES ('O0024', 'C0004', '2026-11-24', 178.12, 'USD', 'PLACED');
INSERT INTO orders (id, customer_id, order_date, amount, currency, status) VALUES ('O0025', 'C0001', NULL, 42.00, 'USD', 'PLACED');
INSERT INTO orders (id, customer_id, order_date, amount, currency, status) VALUES ('O0026', 'C0002', '2026-11-25', 0.00, 'EUR', 'PLACED');
INSERT INTO orders (id, customer_id, order_date, amount, currency, status) VALUES ('O0027', 'C0003', '2026-11-26', -15.50, 'GBP', 'PLACED');
INSERT INTO orders (id, customer_id, order_date, amount, currency, status) VALUES ('O0028', 'C0004', '2026-11-27', 99.00, 'JPY', 'PLACED');
INSERT INTO orders (id, customer_id, order_date, amount, currency, status) VALUES ('O0029', 'C9999', '2026-11-28', 25.00, 'USD', 'PLACED');
INSERT INTO orders (id, customer_id, order_date, amount, currency, status) VALUES ('O0030', NULL, '2026-11-29', 30.00, 'EUR', 'PLACED');
INSERT INTO orders (id, customer_id, order_date, amount, currency, status) VALUES ('O0031', 'C0005', '2026-11-30', NULL, 'usd', 'PLACED');
