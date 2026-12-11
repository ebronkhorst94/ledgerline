# Food and drink

Every product is either food (a jaffle) or a drink (a beverage).

- **Models:** `products`, `order_items`, `orders`
- **Columns:** `products.product_type` (`'jaffle'` or `'beverage'`), `products.is_food_item`, `products.is_drink_item`, `order_items.is_food_item`, `order_items.is_drink_item`, `orders.is_food_order`, `orders.is_drink_order`, `orders.count_food_items`, `orders.count_drink_items`
- **Food revenue:** `sum(product_price) filter (where is_food_item)` on `order_items`. Drink revenue uses `is_drink_item`.
- **Food order:** an order with at least one food item (`orders.is_food_order`). An order can be both a food order and a drink order.
