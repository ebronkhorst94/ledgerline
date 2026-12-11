# Revenue

Money from products sold, in USD, **excluding tax**. This is the default meaning of "revenue", "sales" or "how much we made".

- **Models:** `order_items`, `orders`
- **Columns:** `order_items.product_price` (one row per item sold), or `orders.subtotal` (pre-tax total per order)
- **Rule:** `sum(order_items.product_price)`, which equals `sum(orders.subtotal)` for the same orders
- Revenue by product, product type, food vs drink: use `order_items`, joined to `products` on `product_id`.
- Revenue by store or customer: use `orders.subtotal`.
- See also: [order total](order_total.md), [gross profit](gross_profit.md).
