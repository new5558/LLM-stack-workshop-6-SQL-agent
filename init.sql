-- Create a mockup E-commerce database

-- 1. Users Table
CREATE TABLE IF NOT EXISTS users (
    user_id SERIAL PRIMARY KEY,
    username VARCHAR(50) NOT NULL,
    email VARCHAR(100) UNIQUE NOT NULL,
    signup_date DATE DEFAULT CURRENT_DATE,
    country VARCHAR(50)
);

-- 2. Products Table
CREATE TABLE IF NOT EXISTS products (
    product_id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    category VARCHAR(50),
    price DECIMAL(10, 2) NOT NULL,
    stock_quantity INTEGER NOT NULL
);

-- 3. Orders Table
CREATE TABLE IF NOT EXISTS orders (
    order_id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(user_id),
    order_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    total_amount DECIMAL(10, 2) NOT NULL
);

-- 4. Order_Items Table
CREATE TABLE IF NOT EXISTS order_items (
    item_id SERIAL PRIMARY KEY,
    order_id INTEGER REFERENCES orders(order_id),
    product_id INTEGER REFERENCES products(product_id),
    quantity INTEGER NOT NULL,
    unit_price DECIMAL(10, 2) NOT NULL
);

-- Insert Sample Data
INSERT INTO users (username, email, country) VALUES
('alice_w', 'alice@example.com', 'USA'),
('bob_smith', 'bob@example.com', 'UK'),
('charlie_th', 'charlie@example.com', 'Thailand'),
('david_kr', 'david@example.com', 'South Korea'),
('eve_au', 'eve@example.com', 'Australia');

INSERT INTO products (name, category, price, stock_quantity) VALUES
('Smartphone Alpha', 'Electronics', 699.00, 50),
('Laptop Pro', 'Electronics', 1299.00, 20),
('Coffee Mug', 'Home & Kitchen', 15.50, 200),
('Wireless Headphones', 'Electronics', 199.99, 100),
('Yoga Mat', 'Sports', 25.00, 80);

INSERT INTO orders (user_id, total_amount) VALUES
(1, 714.50), -- Alice bought a phone and a mug
(2, 25.00),  -- Bob bought a yoga mat
(3, 1299.00), -- Charlie bought a laptop
(1, 199.99); -- Alice bought headphones

INSERT INTO order_items (order_id, product_id, quantity, unit_price) VALUES
(1, 1, 1, 699.00),
(1, 3, 1, 15.50),
(2, 5, 1, 25.00),
(3, 2, 1, 1299.00),
(4, 4, 1, 199.99);
