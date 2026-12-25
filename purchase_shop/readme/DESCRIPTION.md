This module adds the shop, the buyer and the person who received the goods to
purchase orders.

- The incoming operation type follows the shop. A shop of another company, or an
  operation type of another warehouse, is refused.
- Products keep the shop, the buyer and the evaluator per company, and show those
  of the current company only. Products can be sorted and grouped by them, and only
  a shop of the current company can be selected.
- When the lines, the shop or the buyer of a purchase order change, the order writes
  its shop, buyer and receiver to its products, as the values of its own company.
