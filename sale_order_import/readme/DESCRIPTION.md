This module provides following functions:

- Imports sales data of designated format from .csv file (with UTF-8
  encoding), and processes following transactions:
- Sales Order
- Outgoing picking
- Customer Invoice
- Customer Payment

Each import is made for the current company, through an import route of that
company. The route sets the sales team, the warehouse, the shipping policy and
the journals; a row with another warehouse or team stops the file before anything
is processed.

The Group column groups the rows of one order within a file, and is kept on the
order as its reference. It restarts in every file, so it does not identify an
order already imported. A single item that is already sold is refused by the
stock check instead. Each order is processed entirely or not at all: an order that fails leaves nothing behind, and is listed in the import
log while the other orders go on. Stock is checked against the sales of stock
quants, so that a single item is not sold twice.
