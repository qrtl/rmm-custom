# Copyright 2026 Quartile (https://www.quartile.co)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import Command, fields
from odoo.tests.common import TransactionCase


class TestSaleOrderLineSourceEvent(TransactionCase):
    def test_copied_order_has_no_source_event(self):
        """A copied order was not sold in the event of the original."""
        now = fields.Datetime.now()
        event = self.env["event.event"].create(
            {"name": "Event", "date_begin": now, "date_end": now}
        )
        order = self.env["sale.order"].create(
            {
                "partner_id": self.env["res.partner"].create({"name": "Buyer"}).id,
                "order_line": [
                    Command.create(
                        {
                            "product_id": self.env["product.product"]
                            .create({"name": "Item"})
                            .id,
                            "source_event_id": event.id,
                        }
                    )
                ],
            }
        )
        self.assertEqual(order.order_line.source_event_id, event)
        self.assertFalse(order.copy().order_line.source_event_id)
