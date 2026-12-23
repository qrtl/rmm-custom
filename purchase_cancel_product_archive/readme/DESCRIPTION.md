This module archives the products of a cancelled purchase order, and restores them
when the order is reset to draft.

- A product is archived only when nothing in any company still uses it: stock on
  hand or reserved, open stock moves, replenishment rules, unconfirmed purchase or
  sale orders, or draft journal items.
- Resetting the order to draft restores only the products its own cancellation
  archived. A product archived or restored in any other way since then, by hand,
  by another order's cancellation or by another module, is left as it is.
- When another operation is using a product at that moment, the order is left to a
  scheduled action, which retries every hour.
- Only the users in Product Archive Manager can archive or restore products by
  hand.
