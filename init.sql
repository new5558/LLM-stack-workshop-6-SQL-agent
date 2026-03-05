-- Create a mockup E-commerce database with advanced features

-- 1. Users Table
CREATE TABLE IF NOT EXISTS users (
    user_id SERIAL PRIMARY KEY,
    username VARCHAR(50) NOT NULL,
    email VARCHAR(100) UNIQUE NOT NULL,
    signup_date DATE DEFAULT CURRENT_DATE,
    country VARCHAR(50),
    is_deleted BOOLEAN DEFAULT FALSE -- Support for soft deletes
);

-- 2. Products Table
CREATE TABLE IF NOT EXISTS products (
    product_id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    category VARCHAR(50),
    price DECIMAL(10, 2) NOT NULL,
    stock_quantity INTEGER NOT NULL
);

-- 3. User Sessions Table (Mapping Table)
-- Used for connecting users to their activities/purchases
CREATE TABLE IF NOT EXISTS user_sessions (
    session_id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(user_id),
    started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    ip_address VARCHAR(45)
);

-- 4. Orders Table
CREATE TABLE IF NOT EXISTS orders (
    order_id SERIAL PRIMARY KEY,
    session_id INTEGER REFERENCES user_sessions(session_id), -- Join through sessions
    order_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    gross_amount DECIMAL(10, 2) NOT NULL,
    refund_amount DECIMAL(10, 2) DEFAULT 0.00,
    total_amount DECIMAL(10, 2) GENERATED ALWAYS AS (gross_amount - refund_amount) STORED
);

-- 5. Order_Items Table
CREATE TABLE IF NOT EXISTS order_items (
    item_id SERIAL PRIMARY KEY,
    order_id INTEGER REFERENCES orders(order_id),
    product_id INTEGER REFERENCES products(product_id),
    quantity INTEGER NOT NULL,
    unit_price DECIMAL(10, 2) NOT NULL
);

-- Insert Sample Data
INSERT INTO users (username, email, country, is_deleted) VALUES
('alice_w', 'alice@example.com', 'USA', FALSE),
('bob_smith', 'bob@example.com', 'UK', FALSE),
('charlie_th', 'charlie@example.com', 'Thailand', FALSE),
('david_kr', 'david@example.com', 'South Korea', FALSE),
('eve_au', 'eve@example.com', 'Australia', FALSE),
('deleted_user', 'old@example.com', 'USA', TRUE);

-- Create some sessions
INSERT INTO user_sessions (user_id, ip_address) VALUES
(1, '192.168.1.1'), -- Alice Session 1
(2, '192.168.1.2'), -- Bob Session
(3, '192.168.1.3'), -- Charlie Session
(1, '192.168.1.1'); -- Alice Session 2

INSERT INTO products (name, category, price, stock_quantity) VALUES
('Smartphone Alpha', 'Electronics', 699.00, 50),
('Laptop Pro', 'Electronics', 1299.00, 20),
('Coffee Mug', 'Home & Kitchen', 15.50, 200),
('Wireless Headphones', 'Electronics', 199.99, 100),
('Yoga Mat', 'Sports', 25.00, 80);

INSERT INTO orders (session_id, gross_amount, refund_amount) VALUES
(1, 714.50, 0.00), -- Alice (Session 1)
(2, 25.00, 0.00),  -- Bob
(3, 1299.00, 50.00), -- Charlie (got a discount/refund)
(4, 199.99, 0.00); -- Alice (Session 2)

INSERT INTO order_items (order_id, product_id, quantity, unit_price) VALUES
(1, 1, 1, 699.00),
(1, 3, 1, 15.50),
(2, 5, 1, 25.00),
(3, 2, 1, 1299.00),
(4, 4, 1, 199.99);
