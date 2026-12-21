This module does the following:

- Adds seller of product in sale order agent line if seller is a agent.
- Keeps the agents, who are the sellers, from users without the Seller
  Information / Viewer group. Reading returns them empty: the agents of sale
  order lines, invoice lines, settlements and the commission analysis, the
  commission status of lines, and the agent fields of contacts. Searching,
  grouping and exporting by them is refused. The agent buttons, filters and
  columns, and the settlement and commission analysis menus, are hidden. Sales
  and invoicing still assign the agents for these users.
