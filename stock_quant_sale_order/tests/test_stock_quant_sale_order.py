# Copyright 2026 Quartile (https://www.quartile.co)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase


class TestStockQuantSaleOrder(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.product = cls.env["product.product"].create(
            {"name": "Item", "type": "product"}
        )
        cls.vals = {
            "partner_id": cls.env["res.partner"].create({"name": "Customer"}).id,
            "team_id": cls.env["crm.team"]
            .create({"name": "Team", "company_id": False})
            .id,
        }

    def _open_wizard(self, location, companies=None):
        return (
            self.env["quant.sale.order.wizard"]
            .with_context(
                active_model="stock.quant",
                active_ids=self.env["stock.quant"]._gather(self.product, location).ids,
                allowed_company_ids=(companies or self.env.company).ids,
            )
            .create(self.vals)
        )

    def test_checks_run_again_when_creating_the_order(self):
        """The stock gets reserved, then sold, while the wizard is open."""
        location = self.env.ref("stock.stock_location_stock")
        self.env["stock.quant"]._update_available_quantity(self.product, location, 1)
        wizard = self._open_wizard(location)
        self.env["stock.quant"]._update_reserved_quantity(self.product, location, 1)
        with self.assertRaisesRegex(UserError, "reserved or out of stock"):
            wizard.action_create_sale_order()
        self.env["stock.quant"]._update_reserved_quantity(self.product, location, -1)
        wizard.action_create_sale_order()
        with self.assertRaisesRegex(UserError, "active sales order"):
            wizard.action_create_sale_order()

    def test_partly_reserved_quant_sells_the_available_quantity(self):
        location = self.env.ref("stock.stock_location_stock")
        self.env["stock.quant"]._update_available_quantity(self.product, location, 2)
        self.env["stock.quant"]._update_reserved_quantity(self.product, location, 1)
        self._open_wizard(location).action_create_sale_order()
        self.assertEqual(
            self.env["sale.order.line"]
            .search([("product_id", "=", self.product.id)])
            .product_uom_qty,
            1,
        )

    def test_order_is_created_in_the_company_of_the_quants(self):
        """The quants of a selected company are sold in that company."""
        company = self.env["res.company"].create({"name": "Other Company"})
        location = (
            self.env["stock.warehouse"]
            .search([("company_id", "=", company.id)])
            .lot_stock_id
        )
        self.env["stock.quant"]._update_available_quantity(self.product, location, 1)
        with self.assertRaisesRegex(UserError, "other company"):
            self._open_wizard(location)
        self._open_wizard(
            location, self.env.company + company
        ).action_create_sale_order()
        self.assertEqual(
            self.env["sale.order.line"]
            .search([("product_id", "=", self.product.id)])
            .company_id,
            company,
        )
