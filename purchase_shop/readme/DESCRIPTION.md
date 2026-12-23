This module adds the shop, the buyer and the person who received the goods to
purchase orders.

- The incoming operation type follows the shop. A shop of another company, or an
  operation type of another warehouse, is refused.
- Products show the shop, the buyer and the evaluator of the confirmed purchase
  orders of the current company. A value is left empty when there is no such order,
  or when the orders disagree. A shop or an employee of another company, as on old
  orders, is not shown. Only purchase users see these values or can search by them.
