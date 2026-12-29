- On Odoo 15, the field groups do not stop a user outside Seller Information /
  Viewer from searching, sorting or grouping by the seller through the API. Odoo
  core refuses it from version 17.
- Seller Information / Editor limits editing in the views only: a user in Seller
  Information / Viewer can still change the seller through import or the API.
- A user outside Seller Information / Viewer cannot duplicate a product or a
  contact: the copy reads the seller fields, which the user may not read.
