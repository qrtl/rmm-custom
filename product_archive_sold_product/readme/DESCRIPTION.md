This module provides a daily scheduled action that archives "sold" products. A
product is archived when all of these hold, in any company:

- it has a confirmed and delivered sales order line
- it has no sales order line that is a quotation or still to invoice
- it has no stock or reservation in an internal or transit location
- it has no stock move that is neither done nor cancelled, including a return in
  progress
- it has no purchase order line that is not confirmed yet
- it has no draft journal item

Other modules add their own conditions, such as
product_archive_sold_product_commission for unsettled commissions.

Assumptions:

- Physical products (stockable/consumable) are created per piece with no
  exceptions.
- Product variant feature is not enabled (i.e. there is just one variant
  per template).
