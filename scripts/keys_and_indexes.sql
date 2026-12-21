-- Primary keys: one value (or pair) identifies exactly one row.
ALTER TABLE store.customers ADD PRIMARY KEY (customer_id);
ALTER TABLE store.sellers ADD PRIMARY KEY (seller_id);
ALTER TABLE store.category_translation ADD PRIMARY KEY (product_category_name);
ALTER TABLE store.products ADD PRIMARY KEY (product_id);
ALTER TABLE store.orders ADD PRIMARY KEY (order_id);
ALTER TABLE store.order_items ADD PRIMARY KEY (order_id, order_item_id);
ALTER TABLE store.order_payments ADD PRIMARY KEY (order_id, payment_sequential);
-- review_id alone repeats in this data, so the key needs both columns.
ALTER TABLE store.order_reviews ADD PRIMARY KEY (review_id, order_id);

-- Foreign keys: a row may only point to a row that exists.
-- products has none to category_translation: two categories have no translation.
ALTER TABLE store.orders ADD FOREIGN KEY (customer_id) REFERENCES store.customers;
ALTER TABLE store.order_items ADD FOREIGN KEY (order_id) REFERENCES store.orders;
ALTER TABLE store.order_items ADD FOREIGN KEY (product_id) REFERENCES store.products;
ALTER TABLE store.order_items ADD FOREIGN KEY (seller_id) REFERENCES store.sellers;
ALTER TABLE store.order_payments ADD FOREIGN KEY (order_id) REFERENCES store.orders;
ALTER TABLE store.order_reviews ADD FOREIGN KEY (order_id) REFERENCES store.orders;

-- Indexes for the columns we filter and join on. Primary keys already have one.
CREATE INDEX idx_orders_purchased ON store.orders (order_purchase_timestamp);
CREATE INDEX idx_orders_customer ON store.orders (customer_id);
CREATE INDEX idx_customers_person ON store.customers (customer_unique_id);
CREATE INDEX idx_items_product ON store.order_items (product_id);
CREATE INDEX idx_items_seller ON store.order_items (seller_id);
CREATE INDEX idx_reviews_order ON store.order_reviews (order_id);

-- Update the statistics Postgres uses to choose a query plan.
ANALYZE;
