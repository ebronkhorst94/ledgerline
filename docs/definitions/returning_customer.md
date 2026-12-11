# Returning customer

A customer who has placed more than one order. A **new** customer has placed exactly one. A **repeat order** is any order after a customer's first.

- **Models:** `customers`, `orders`
- **Columns:** `customers.customer_type`, `customers.count_lifetime_orders`, `orders.customer_order_number`
- **Returning customer:** `customers.customer_type = 'returning'`, equivalent to `count_lifetime_orders > 1`
- **Repeat order:** `orders.customer_order_number > 1`. A first order is `customer_order_number = 1`.
- `customer_type` is `'new'` for customers with no orders too. Filter on `count_lifetime_orders = 1` to get customers with exactly one order.
