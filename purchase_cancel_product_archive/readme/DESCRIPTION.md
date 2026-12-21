This module archives the products of a cancelled purchase order, and restores them
when the order is reset to draft.

- A product is archived only when nothing in any company still uses it: stock on
  hand or reserved, open stock moves, replenishment rules, unconfirmed purchase or
  sale orders, or draft journal items.
- Resetting the order to draft restores the products its cancellation archived,
  and those of its lines that another order's cancellation archived later, not
  those that were archived otherwise.
- When another operation is using a product at that moment, the order is left to a
  scheduled action, which retries every hour.
- Only the users in Product Archive Manager can archive or restore products by
  hand.
