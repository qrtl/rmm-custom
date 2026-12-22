This module does the following:

- Create sale order for selected stock quant(s).
- Check the selection again when the quotation is created: the quants must be
  internal stock of the current company, owned by nobody or by the company, and
  their quantity must still be sellable.
- A product with at most one unit on hand in all companies is a single item: it is
  refused when a quotation in any company, or a confirmed order not delivered yet
  (locked or not), already has it. A returned item can be sold again. Other products can
  be sold up to the free stock of the company, less the quantities of open
  quotations and of confirmed orders not reserved yet.
- Other modules, such as sales imports, can run the same check through
  `product.product._check_sale_availability()`.
