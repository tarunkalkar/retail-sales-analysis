# Retail Sales Analysis: one-page summary

> **Synthetic data.** Misata Studio's "Retail star schema" is generated, not a real retailer. The findings show method, not real market facts. Some patterns, such as the revenue curve and category shares, were set by the generator.

**Question:** Where does this 20-store chain make its money in 2024–2025, and what is quietly costing it profit?

| KPI | 2024 | 2025 | Change |
|---|---|---|---|
| Net revenue | $1,123,323 | $1,345,417 | +19.8% |
| Gross profit | $367,519 | $434,375 | +18.2% |
| Gross margin | 32.7% | 32.3% | −0.4 pts |
| Active customers | 1,703 | 1,985 | +16.6% |
| Visits per customer | 10.75 | 10.91 | +1.5% |
| Revenue per visit (AOV) | $61.36 | $62.15 | +1.3% |

## Findings
1. **Growth came from more customers, not bigger baskets.** Active customers rose 16.6%, while visits per customer and spend per visit each rose under 2%. Year-over-year growth climbed steadily from 9.5% in January to 28.7% in December.
2. **Electronics brings 42% of revenue but only 26% of gross profit.** Its margin is 20%, against 51% for Apparel and 41% for Home. Home and Apparel each out-earn Electronics on less revenue.
3. **A 30% discount turns Electronics into a loss.** Margin falls from 28% at full price to −2.4% at 30% off: 349 lines lost $1,576 in total. Overall, discounts gave away $266k, 9.7% of revenue at the ticket price. Discount depth is the same in every category, even though their margins are not.
4. **Revenue is concentrated.** The top 10% of customers (200 people) bring 50.2% of revenue, and the top 20 bring 19.7%. The biggest customer made 681 visits across all 20 stores and spent $88k.
5. **Saturday and weekday evenings carry the week.** Saturday takes 55% more than an average Monday–Thursday. On weekdays, a line sold from 5 to 8pm averages $71, against $52 from 11am to 5pm.

Also: the Austin Flagship alone takes 17.6% of chain revenue. A flagship averages $283k over two years, a standard store $121k and an outlet $51k.

## Recommendations
1. **Cap Electronics discounts at 20%.** At 20% off the category still earns a 9% margin; at 30% it loses money. Test this in a few stores before rolling it out, since a cap may also cost volume. *Confidence: high on the margin maths, unknown on demand.*
2. **Set discount depth per category from its margin**, not one ladder for all. Apparel can carry 30% off at 37% margin; Electronics and Grocery can't.
3. **Protect the top 200 customers.** Losing a handful of them moves chain revenue more than any promotion. Before acting, check whether they are trade buyers (one shopped every store 681 times).
4. **Staff for Saturday and weekday 5–8pm**, when both traffic and line value peak.

**What could change these:** costs are one figure per product for the whole two years; there are no returns or order IDs, and the data is generated.
