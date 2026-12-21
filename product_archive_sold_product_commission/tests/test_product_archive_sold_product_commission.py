# Copyright 2026 Quartile (https://www.quartile.co)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import Command
from odoo.tests.common import TransactionCase


class TestProductArchiveSoldProductCommission(TransactionCase):
    def test_unsettled_commission_blocks_archiving(self):
        customer = self.env["res.partner"].create({"name": "Customer"})
        agent = self.env["res.partner"].create(
            {
                "name": "Agent",
                "agent": True,
                "commission_id": self.env["commission"]
                .create({"name": "Fixed", "fix_qty": 10})
                .id,
            }
        )
        products = self.env["product.product"].create(
            [{"name": "Commissioned"}, {"name": "Free"}]
        )
        invoice = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": customer.id,
                "invoice_line_ids": [
                    Command.create(
                        {
                            "product_id": products[0].id,
                            "price_unit": 100,
                            "agent_ids": [
                                Command.create(
                                    {
                                        "agent_id": agent.id,
                                        "commission_id": agent.commission_id.id,
                                    }
                                )
                            ],
                        }
                    )
                ],
            }
        )
        invoice.action_post()
        blocked = products._get_archive_blocked_product_ids()
        self.assertIn(products[0].id, blocked)
        self.assertNotIn(products[1].id, blocked)
