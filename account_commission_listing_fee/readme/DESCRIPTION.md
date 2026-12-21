This module adds the "Listing Fee" line to the vendor bill created from
a settlement according to the commission configuration.

The fee is charged for the seller's products, sold or not, archived or not,
listed in the events of the settlement. Those are the events of the settled products that belong to
the settlement's company, or to no company. When the sale order line records the
event the product was sold in (sale_order_line_source_event), only that event is
kept. Other modules can narrow them down further by extending
`_get_listing_fee_events()` of the settlement line. A product is charged
by one settlement only; cancelling the settlement frees its products for the next
one.

This module depends on "product_event_link" module for using "event_ids"
of product and "auction_seller" module for using "seller_id" for
product.
