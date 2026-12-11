# Gross profit

Revenue less the cost of supplies used to make the products sold, in USD.

- **Models:** `orders`, `order_items`, `supplies`
- **Columns:** `orders.subtotal`, `orders.order_cost`; per item, `order_items.product_price` and `order_items.supply_cost`
- **Rule:** `sum(orders.subtotal) - sum(orders.order_cost)`
- `order_items.supply_cost` sums every supply row for the product. Supply costs are not dated, so historical orders use the current supply list.
