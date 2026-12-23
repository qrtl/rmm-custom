# Copyright 2026 Quartile (https://www.quartile.co)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields
from odoo.tests.common import TransactionCase


class TestListingFeeItems(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.company = cls.env.company
        other_company = cls.env["res.company"].create({"name": "Other Company"})
        cls.event = cls._create_event("Event A", cls.company)
        cls.other_event = cls._create_event("Event B", cls.company)
        cls.other_company = other_company
        cls.other_company_event = other_company_event = cls._create_event(
            "Event C", other_company
        )
        cls.seller = cls.env["res.partner"].create(
            {"name": "Seller", "agent": True, "is_seller_partner": True}
        )
        other_seller = cls.env["res.partner"].create(
            {"name": "Other Seller", "agent": True, "is_seller_partner": True}
        )
        cls.unsold = cls._create_product(cls.seller, cls.event)
        cls.relisted = cls._create_product(
            cls.seller, cls.event | cls.other_event | other_company_event
        )
        cls.relisted.active = False
        cls.other_event_product = cls._create_product(cls.seller, cls.other_event)
        cls.other_company_product = cls._create_product(cls.seller, other_company_event)
        cls._create_product(other_seller, cls.event)
        # The settled sale: the relisted product, sold in the company's event.
        invoice = cls.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": other_seller.id,
                "invoice_date": fields.Date.today(),
                "invoice_line_ids": [
                    (0, 0, {"product_id": cls.relisted.id, "price_unit": 100})
                ],
            }
        )
        # It was sold in the company's first event, not in the other one.
        sale = cls.env["sale.order"].create(
            {
                "partner_id": other_seller.id,
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": cls.relisted.id,
                            "source_event_id": cls.event.id,
                        },
                    )
                ],
            }
        )
        invoice.invoice_line_ids.sale_line_ids = sale.order_line
        cls.commission = cls.env["commission"].create(
            {"name": "Commission", "fix_qty": 10}
        )
        cls.agent_line = cls.env["account.invoice.line.agent"].create(
            {
                "object_id": invoice.invoice_line_ids.id,
                "agent_id": cls.seller.id,
                "commission_id": cls.commission.id,
            }
        )

    @classmethod
    def _create_event(cls, name, company):
        now = fields.Datetime.now()
        return cls.env["event.event"].create(
            {
                "name": name,
                "date_begin": now,
                "date_end": now,
                "company_id": company.id,
            }
        )

    @classmethod
    def _create_product(cls, seller, events):
        product = cls.env["product.product"].create(
            {"name": "Item", "seller_id": seller.id}
        )
        product.event_ids = events
        return product

    def _create_settlement(self, events=None):
        today = fields.Date.today()
        settlement = self.env["commission.settlement"].create(
            {
                "agent_id": self.seller.id,
                "date_from": today,
                "date_to": today,
                "company_id": self.company.id,
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "invoice_agent_line_id": self.agent_line.id,
                            "date": today,
                            "commission_id": self.commission.id,
                        },
                    )
                ],
            }
        )
        # The relisted product's event of another company is always left out, and
        # its unsold one when the sold event is recorded.
        self.assertEqual(settlement.event_ids, events or self.event)
        return settlement

    def _create_other_company_settlement(self):
        """Settle the other company's product, sold in that company's event."""
        today = fields.Date.today()
        sale = self.env["sale.order"].create(
            {
                "partner_id": self.seller.id,
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.other_company_product.id,
                            "source_event_id": self.other_company_event.id,
                        },
                    )
                ],
            }
        )
        invoice = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": self.seller.id,
                "invoice_date": today,
                "invoice_line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.other_company_product.id,
                            "price_unit": 100,
                            "sale_line_ids": [(6, 0, sale.order_line.ids)],
                        },
                    )
                ],
            }
        )
        agent_line = self.env["account.invoice.line.agent"].create(
            {
                "object_id": invoice.invoice_line_ids.id,
                "agent_id": self.seller.id,
                "commission_id": self.commission.id,
            }
        )
        return self.env["commission.settlement"].create(
            {
                "agent_id": self.seller.id,
                "date_from": today,
                "date_to": today,
                "company_id": self.other_company.id,
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "invoice_agent_line_id": agent_line.id,
                            "date": today,
                            "commission_id": self.commission.id,
                        },
                    )
                ],
            }
        )

    def test_items_of_settled_event_charged_once(self):
        """Items of the settlement's events count once, and again after a cancel."""
        first = self._create_settlement()
        self.assertEqual(first.number_of_items, 2)
        self.assertEqual((self.unsold | self.relisted).settlement_id, first)
        second = self._create_settlement()
        self.assertEqual(second.number_of_items, 0)
        first.action_cancel()
        self.assertEqual(first.number_of_items, 0)
        self.assertFalse((self.unsold | self.relisted).settlement_id)
        rebilled = self._create_settlement()
        self.assertEqual(rebilled.number_of_items, 2)
        self.assertEqual((self.unsold | self.relisted).settlement_id, rebilled)

    def test_unrecorded_sold_event_keeps_company_events(self):
        """Without a sold event, all the product's events of the company count."""
        self.agent_line.object_id.sale_line_ids.source_event_id = False
        self._create_settlement(self.event | self.other_event)

    def test_recompute_fixes_settled_and_leaves_others(self):
        """The upgrade recomputes only settled ones, each with its own company."""
        settled = self._create_settlement()
        others = self.env["commission.settlement"]
        for state in ("invoiced", "except_invoice", "cancel"):
            other = self._create_settlement()
            other.state = state
            others |= other
        other_company_settled = self._create_other_company_settlement()
        # Counts and claims as the generator bug left them.
        self.other_event_product.settlement_id = other_company_settled
        settled.number_of_items = 3
        other_company_settled.number_of_items = 5
        held = self._create_product(self.seller, self.other_event)
        held.settlement_id = others[0]
        others.number_of_items = 4
        others._recompute_listing_fee_items()
        self.assertEqual(settled.number_of_items, 3)
        (settled | others | other_company_settled)._recompute_listing_fee_items()
        self.assertEqual(settled.number_of_items, 2)
        self.assertEqual((self.unsold | self.relisted).settlement_id, settled)
        self.assertEqual(other_company_settled.event_ids, self.other_company_event)
        self.assertEqual(other_company_settled.number_of_items, 1)
        self.assertFalse(self.other_event_product.settlement_id)
        self.assertEqual(others.mapped("number_of_items"), [4, 4, 4])
        self.assertEqual(held.settlement_id, others[0])
