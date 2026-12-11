# Location

A Jaffle Shop store, named by city. Each store has its own sales tax rate.

- **Models:** `locations`, `orders`
- **Columns:** `locations.location_id`, `locations.location_name`, `locations.tax_rate`, `locations.opened_date`, `orders.location_id`
- **Orders or revenue by store:** join `orders` to `locations` on `location_id` and group by `location_name`.
- `tax_rate` is a fraction: 0.06 means 6%.
