# Copyright 2026 Quartile (https://www.quartile.co)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import Command, fields
from odoo.tests.common import TransactionCase


class TestProductArchiveSoldProductCommission(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.customer = cls.env["res.partner"].create({"name": "Customer"})
        cls.commission = cls.env["commission"].create({"name": "Fixed", "fix_qty": 10})
        cls.agent = cls.env["res.partner"].create(
            {"name": "Agent", "agent": True, "commission_id": cls.commission.id}
        )

    def _post_commissioned_invoice(self, product):
        invoice = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": self.customer.id,
                "invoice_line_ids": [
                    Command.create(
                        {
                            "product_id": product.id,
                            "price_unit": 100,
                            "agent_ids": [
                                Command.create(
                                    {
                                        "agent_id": self.agent.id,
                                        "commission_id": self.commission.id,
                                    }
                                )
                            ],
                        }
                    )
                ],
            }
        )
        invoice.action_post()
        return invoice

    def test_only_unsettled_commission_of_posted_invoice_blocks(self):
        """A settled commission or a cancelled invoice leaves the product free."""
        products = self.env["product.product"].create(
            [
                {"name": "Commissioned"},
                {"name": "Settled"},
                {"name": "Cancelled"},
                {"name": "Free"},
            ]
        )
        self._post_commissioned_invoice(products[0])
        agent_line = self._post_commissioned_invoice(
            products[1]
        ).invoice_line_ids.agent_ids
        cancelled = self._post_commissioned_invoice(products[2])
        cancelled.button_draft()
        cancelled.button_cancel()
        # Commission amounts are computed before settling, as in real use.
        self.env["base"].flush()
        today = fields.Date.today()
        self.env["commission.settlement"].create(
            {
                "agent_id": self.agent.id,
                "date_from": today,
                "date_to": today,
                "company_id": self.env.company.id,
                "line_ids": [
                    Command.create(
                        {
                            "invoice_agent_line_id": agent_line.id,
                            "date": today,
                            "commission_id": self.commission.id,
                        }
                    )
                ],
            }
        )
        self.assertTrue(agent_line.settled)
        blocked = products._get_archive_blocked_product_ids()
        self.assertEqual(blocked & set(products.ids), {products[0].id})
