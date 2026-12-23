# Copyright 2026 Quartile (https://www.quartile.co)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase


class TestStockQuantSaleOrder(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.location = cls.env.ref("stock.stock_location_stock")
        cls.product = cls.env["product.product"].create(
            {"name": "Item", "type": "product"}
        )
        cls.env["stock.quant"]._update_available_quantity(cls.product, cls.location, 1)
        cls.wizard = (
            cls.env["quant.sale.order.wizard"]
            .with_context(
                active_model="stock.quant",
                active_ids=cls.env["stock.quant"]
                .search(
                    [
                        ("product_id", "=", cls.product.id),
                        ("location_id", "=", cls.location.id),
                    ]
                )
                .ids,
            )
            .create(
                {
                    "partner_id": cls.env["res.partner"]
                    .create({"name": "Customer"})
                    .id,
                    "team_id": cls.env["crm.team"].create({"name": "Team"}).id,
                }
            )
        )

    def test_order_created_after_opening_is_refused(self):
        """The wizard is already open when another order takes the product."""
        self.wizard.action_create_sale_order()
        self.assertEqual(
            self.env["sale.order.line"]
            .search([("product_id", "=", self.product.id)])
            .product_uom_qty,
            1,
        )
        with self.assertRaisesRegex(UserError, "active sales order"):
            self.wizard.action_create_sale_order()

    def test_stock_reserved_after_opening_is_refused(self):
        """The wizard is already open when the stock gets reserved."""
        self.env["stock.quant"]._update_reserved_quantity(
            self.product, self.location, 1
        )
        with self.assertRaisesRegex(UserError, "reserved or out of stock"):
            self.wizard.action_create_sale_order()

    def test_order_is_created_in_the_company_of_the_quants(self):
        """The quants of a selected company are sold in that company."""
        company = self.env["res.company"].create({"name": "Other Company"})
        warehouse = self.env["stock.warehouse"].search(
            [("company_id", "=", company.id)]
        )
        product = self.env["product.product"].create(
            {"name": "Other Item", "type": "product"}
        )
        self.env["stock.quant"]._update_available_quantity(
            product, warehouse.lot_stock_id, 1
        )
        wizard = self.env["quant.sale.order.wizard"].with_context(
            active_model="stock.quant",
            active_ids=self.env["stock.quant"]
            .search([("product_id", "=", product.id), ("company_id", "=", company.id)])
            .ids,
        )
        vals = {
            "partner_id": self.wizard.partner_id.id,
            "team_id": self.env["crm.team"]
            .create({"name": "Other Team", "company_id": company.id})
            .id,
        }
        with self.assertRaisesRegex(UserError, "other company"):
            wizard.with_context(allowed_company_ids=self.env.company.ids).create(vals)
        wizard.with_context(
            allowed_company_ids=(self.env.company + company).ids
        ).create(vals).action_create_sale_order()
        order = (
            self.env["sale.order.line"]
            .search([("product_id", "=", product.id)])
            .order_id
        )
        self.assertEqual(order.company_id, company)
        self.assertEqual(order.warehouse_id, warehouse)
