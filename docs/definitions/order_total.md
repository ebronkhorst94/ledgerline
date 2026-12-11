# Order total

What the customer paid for an order, in USD, **including tax**.

- **Models:** `orders`
- **Columns:** `orders.order_total`, `orders.subtotal`, `orders.tax_paid`
- **Rule:** `order_total = subtotal + tax_paid`
- A customer's lifetime equivalents are `customers.lifetime_spend` (with tax), `customers.lifetime_spend_pretax` and `customers.lifetime_tax_paid`.
- Use [revenue](revenue.md), not order total, unless the question asks about tax or what customers paid.
