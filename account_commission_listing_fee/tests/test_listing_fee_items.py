# Copyright 2026 Quartile (https://www.quartile.co)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests.common import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged("post_install", "-at_install")
class TestListingFeeItems(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls, chart_template_ref=None):
        super().setUpClass(chart_template_ref=chart_template_ref)
        cls.env.user.groups_id += cls.env.ref("commission.group_commission_manager")
        cls.company = cls.company_data["company"]
        cls.other_company = cls.company_data_2["company"]
        cls.commission = cls.env["commission"].create(
            {"name": "Commission", "fix_qty": 10}
        )
        cls.seller = cls.env["res.partner"].create(
            {"name": "Seller", "agent": True, "commission_id": cls.commission.id}
        )
        cls.product, cls.other_product = cls.env["product.product"].create(
            [{"name": "Item 1"}, {"name": "Item 2"}]
        )

    def _create_invoice(
        self, product, date, price=100, move_type="out_invoice", company=None
    ):
        company = company or self.company
        agent_vals = {"agent_id": self.seller.id, "commission_id": self.commission.id}
        move = (
            self.env["account.move"]
            .with_company(company)
            .create(
                {
                    "move_type": move_type,
                    "partner_id": self.partner_a.id,
                    "invoice_date": date,
                    "invoice_line_ids": [
                        (
                            0,
                            0,
                            {
                                "product_id": product.id,
                                "price_unit": price,
                                "tax_ids": [],
                                "agent_ids": [(0, 0, agent_vals)],
                            },
                        )
                    ],
                }
            )
        )
        move.action_post()
        return move

    def _settle(self, date_to):
        wizard = self.env["commission.make.settle"].create(
            {
                "date_to": date_to,
                "agent_ids": [(6, 0, self.seller.ids)],
                "settlement_type": "sale_invoice",
            }
        )
        return self.env["commission.settlement"].search(
            wizard.action_settle()["domain"]
        )

    def test_settled_products_charged_once(self):
        """Archived and free products count, unsettled and charged ones do not."""
        self._create_invoice(self.product, "2026-01-10")
        self.product.active = False
        self._create_invoice(self.other_product, "2026-01-10", price=0)
        next_product = self.env["product.product"].create({"name": "Item 3"})
        self._create_invoice(next_product, "2026-02-10")
        first = self._settle("2026-02-01")
        self.assertEqual(first.number_of_items, 2)
        self.assertEqual((self.product | self.other_product).settlement_id, first)
        self.assertFalse(next_product.settlement_id)
        self._create_invoice(self.product, "2026-02-10")
        second = self._settle("2026-03-01")
        self.assertEqual(second.line_ids.product_id, self.product | next_product)
        self.assertEqual(second.number_of_items, 1)
        self.assertEqual(first.number_of_items, 2)
        self.assertEqual(self.product.settlement_id, first)

    def test_product_with_only_returns_not_charged(self):
        """A return does not count, even for nothing, unless the sale is there too."""
        self._create_invoice(self.product, "2026-01-10", move_type="out_refund")
        self._create_invoice(
            self.other_product, "2026-01-10", price=0, move_type="out_refund"
        )
        settlement = self._settle("2026-02-01")
        self.assertEqual(len(settlement.line_ids), 2)
        self.assertEqual(settlement.number_of_items, 0)
        self.assertFalse((self.product | self.other_product).settlement_id)
        self._create_invoice(self.product, "2026-02-10")
        self._create_invoice(self.product, "2026-02-10", move_type="out_refund")
        self.assertEqual(self._settle("2026-03-01").number_of_items, 1)

    def test_cancelled_settlement_frees_products(self):
        """The next settlement charges the products again, archived ones too."""
        self._create_invoice(self.product, "2026-01-10")
        self.product.active = False
        cancelled = self._settle("2026-02-01")
        self.assertEqual(cancelled.number_of_items, 1)
        self.assertEqual(self.product.settlement_id, cancelled)
        cancelled.action_cancel()
        self.assertFalse(self.product.settlement_id)
        settlement = self._settle("2026-02-01")
        self.assertNotEqual(settlement, cancelled)
        self.assertEqual(settlement.number_of_items, 1)
        self.assertEqual(self.product.settlement_id, settlement)

    def test_invoiced_settlement_keeps_its_count(self):
        """A count billed under the former rule is only redone once unbilled."""
        self._create_invoice(self.product, "2026-01-10")
        settlement = self._settle("2026-02-01")
        self.assertEqual(settlement.number_of_items, 1)
        self.other_product.write({"settlement_id": settlement.id, "active": False})
        settlement.number_of_items = 2
        settlement.state = "invoiced"
        self.env.add_to_compute(settlement._fields["number_of_items"], settlement)
        settlement.flush()
        settlement.invalidate_cache()
        self.assertEqual(settlement.number_of_items, 2)
        self.assertEqual(self.other_product.settlement_id, settlement)
        settlement.state = "settled"
        self.assertEqual(settlement.number_of_items, 1)
        self.assertFalse(self.other_product.settlement_id)

    def test_companies_settled_together(self):
        """Settling with both companies selected keeps their products apart."""
        self._create_invoice(self.product, "2026-01-10")
        self._create_invoice(
            self.other_product, "2026-01-10", company=self.other_company
        )
        settlements = self._settle("2026-02-01")
        self.assertEqual(settlements.company_id, self.company | self.other_company)
        for settlement in settlements:
            self.assertEqual(settlement.number_of_items, 1)
        self.assertEqual(self.product.settlement_id.company_id, self.company)
        self.assertEqual(
            self.other_product.settlement_id.company_id, self.other_company
        )
