# Active customer

A customer who has placed at least one order in the 90 days up to the latest order in the data. The data is historical (September 2024 to August 2025), so "now" means `max(ordered_at)`, not today.

- **Models:** `customers`, `orders`
- **Columns:** `customers.last_ordered_at`, `orders.ordered_at`
- **Rule:** `customers.last_ordered_at >= (select max(ordered_at) from analytics.orders) - interval '90 days'`
- Customers with no orders have a null `last_ordered_at` and are never active.
