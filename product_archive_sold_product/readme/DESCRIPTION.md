This module provides a daily scheduled action that archives "sold" products: products
with a confirmed and delivered sales order line.

A sold product is skipped while anything in any company still uses one of its
template's variants:

- stock or a reservation in an internal or transit location
- a stock move that is neither done nor cancelled, including a return in progress
- an active reordering rule with a minimum or maximum quantity
- a purchase or sales order line that is not confirmed yet
- a confirmed sales order line that is still to invoice
- a draft journal item

Other modules add their own conditions, such as
product_archive_sold_product_commission for unsettled commissions.

Reordering rules with neither quantity are archived with the product. A product that
another operation is using at the time is also skipped. The next run
archives it once the conditions are met.

Assumptions:

- Physical products (stockable/consumable) are created per piece with no
  exceptions.
- Product variant feature is not enabled (i.e. there is just one variant
  per template).
