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

    def _settle(self, invoice):
        agent_line = invoice.invoice_line_ids.agent_ids
        # Commission amounts are computed before settling, as in real use.
        self.env["base"].flush()
        today = fields.Date.today()
        return self.env["commission.settlement"].create(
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

    def test_commission_keeps_product_until_seller_bill_is_posted(self):
        """Only a posted seller bill, or a cancelled invoice, frees the product."""
        products = self.env["product.product"].create(
            [
                {"name": "Unsettled"},
                {"name": "Settled"},
                {"name": "Draft bill"},
                {"name": "Posted bill"},
                {"name": "Cancelled"},
                {"name": "Free"},
            ]
        )
        journal = self.env["account.journal"].search(
            [("type", "=", "purchase"), ("company_id", "=", self.env.company.id)],
            limit=1,
        )
        fee = self.env["product.product"].create(
            {"name": "Commission", "type": "service"}
        )
        self._post_commissioned_invoice(products[0])
        self._settle(self._post_commissioned_invoice(products[1]))
        today = fields.Date.today()
        self._settle(self._post_commissioned_invoice(products[2])).make_invoices(
            journal, fee, today
        )
        self._settle(self._post_commissioned_invoice(products[3])).make_invoices(
            journal, fee, today
        ).action_post()
        cancelled = self._post_commissioned_invoice(products[4])
        cancelled.button_draft()
        cancelled.button_cancel()
        blocked = products._get_archive_blocked_product_ids()
        self.assertEqual(blocked & set(products.ids), set(products[:3].ids))
