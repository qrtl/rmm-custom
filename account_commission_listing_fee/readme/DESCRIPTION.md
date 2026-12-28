This module adds the "Listing Fee" line to the vendor bill created from
a settlement according to the commission configuration.

The fee is charged for each product in the settlement lines that was listed in an
event, whichever the event, including those sold for nothing. A product is charged by one settlement only, and not at all when the
settlement only has its return. Cancelling a settlement frees its products for the
next one.

This module depends on "product_event_link" module for using "event_ids"
of product.
