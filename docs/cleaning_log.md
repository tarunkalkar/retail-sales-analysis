# Cleaning log

**Rows in:** 43,900 sales lines, 2,000 customers, 400 products, 20 stores, 731 dates.
**Rows removed:** 0. The data is synthetic and generated clean; every rule below either changed a type, set a definition, or flagged something and kept it.

Every count comes from `sql/01_integrity_checks.sql` or the queries in `run_analysis.py`. The 19 integrity checks all return 0.

| # | What I found | Rows touched | What I did | Why |
|---|---|---|---|---|
| 1 | `quantity` is stored as a decimal (`1.0`, `2.0`) | 43,900 cast, 0 values changed | Cast to INTEGER in the `sales` view | Every value is a whole number from 1 to 6 (no 5s); integer is the true type |
| 2 | `revenue` differs from `quantity × unit_price × (1 − discount)` | 659 lines (1.5%), never more than 3 cents | Kept `revenue` as the source of truth | `unit_price` is rounded to the cent and revenue was computed from the unrounded price. Identical inputs (4 × 5.06, no discount) show both 20.22 and 20.24 |
| 3 | Two email addresses shared by two customers each | 4 customers (keys 486 & 1161, 1172 & 1497) | Kept as separate customers, flagged | Different names, cities, segments and join dates: they look like a generator collision, not duplicates |
| 4 | `unit_price` rarely equals the product's `list_price` | 43,774 of 43,900 lines; 0.83× to 1.64× list | Kept; used `unit_price` for sales and `unit_cost` for cost | Prices vary per sale. Cost exists only per product, so gross profit assumes a constant unit cost over two years |
| 5 | Lines sold below cost | 566 lines (198 Electronics, 368 Grocery) | Kept | A real business result, not an error: almost all are deep discounts (finding 3) |
| 6 | No order or basket ID | n/a | Defined a **visit** = one customer, one store, one day | 39,957 visits; 93% hold a single line. Two same-day trips to one store count as one visit |
| 7 | No returns: no negative quantities or refund table | 0 | Net revenue = revenue after discounts | Return rates can't be analysed with this dataset |
| 8 | `holiday_name` is 97% empty | 709 of 731 dates | Kept | Expected: only the 22 holiday dates have a name |
| 9 | Customers joined 2016–2025 | 0 sales before a customer's join date, 0 before a store opened | Nothing to fix | Checked because synthetic data often breaks time order |

## Checks run and their results (all 0)
Duplicate keys in all 5 tables · orphan keys on all 4 joins · nulls in any fact column · duplicate lines · fact category vs product category · quantity range · discount range · revenue formula (5-cent tolerance) · sale before join date · sale before store opened · sale outside opening hours · untrimmed text.

## Checked against the publisher
The dataset page declares two totals; both reproduce exactly:
- Category share of two-year revenue: Electronics 42.00%, Home 26.00%, Apparel 20.00%, Grocery 12.00%
- January 2024 revenue $82,000.00 and December 2025 revenue $148,000.00
