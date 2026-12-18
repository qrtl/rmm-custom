This module archives the products of a cancelled purchase order, and restores them
when the order is reset to draft.

- A product is archived only when nothing in any company still uses it: stock on
  hand or reserved, open stock moves, replenishment rules, unconfirmed purchase or
  sale orders, or draft journal items.
- Resetting the order to draft restores only the products its cancellation
  archived, not those that were archived before.
- When another operation is using a product at that moment, the order is left to a
  scheduled action, which retries every hour.
- Only the users in Product Archive Manager can archive or restore products by
  hand.
