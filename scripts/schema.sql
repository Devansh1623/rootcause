-- The store tables. Keys and indexes are added after loading (keys_and_indexes.sql),
-- because loading into a table without indexes is faster.
DROP SCHEMA IF EXISTS store CASCADE;
CREATE SCHEMA store;

CREATE TABLE store.customers (
    customer_id              text,   -- new for every order
    customer_unique_id       text NOT NULL,   -- the person
    customer_zip_code_prefix text,   -- text keeps leading zeros
    customer_city            text,
    customer_state           text
);

CREATE TABLE store.sellers (
    seller_id              text,
    seller_zip_code_prefix text,
    seller_city            text,
    seller_state           text
);

CREATE TABLE store.category_translation (
    product_category_name         text,
    product_category_name_english text NOT NULL
);

CREATE TABLE store.products (
    product_id            text,
    product_category_name text,   -- in Portuguese, sometimes empty
    product_photos_qty    integer,
    product_weight_g      integer
);

CREATE TABLE store.orders (
    order_id                      text,
    customer_id                   text NOT NULL,
    order_status                  text NOT NULL,
    order_purchase_timestamp      timestamp NOT NULL,
    order_approved_at             timestamp,
    order_delivered_carrier_date  timestamp,
    order_delivered_customer_date timestamp,
    order_estimated_delivery_date timestamp
);

CREATE TABLE store.order_items (
    order_id            text,
    order_item_id       integer,   -- 1, 2, 3 ... inside one order
    product_id          text NOT NULL,
    seller_id           text NOT NULL,
    shipping_limit_date timestamp,
    price               numeric(10, 2) NOT NULL,   -- numeric, not float: exact money
    freight_value       numeric(10, 2) NOT NULL
);

CREATE TABLE store.order_payments (
    order_id             text,
    payment_sequential   integer,
    payment_type         text,
    payment_installments integer,
    payment_value        numeric(10, 2) NOT NULL
);

CREATE TABLE store.order_reviews (
    review_id               text,
    order_id                text,
    review_score            integer NOT NULL CHECK (review_score BETWEEN 1 AND 5),
    review_creation_date    timestamp,
    review_answer_timestamp timestamp
);
