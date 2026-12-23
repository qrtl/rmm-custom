# Copyright 2026 Quartile (https://www.quartile.co)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl).

from unittest.mock import patch

from psycopg2.errors import LockNotAvailable

from odoo import Command
from odoo.tests import Form
from odoo.tests.common import TransactionCase


class TestProductArchiveSoldProduct(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.customer = cls.env["res.partner"].create({"name": "Customer"})
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.env.company.id)], limit=1
        )

    def _sold_product(self, name, extra_qty=0, invoice=True):
        product = self.env["product.product"].create({"name": name, "type": "product"})
        return self._sell(product, extra_qty, invoice)

    def _sell(self, product, extra_qty=0, invoice=True):
        self.env["stock.quant"]._update_available_quantity(
            product, self.warehouse.lot_stock_id, 1 + extra_qty
        )
        order = self.env["sale.order"].create(
            {
                "partner_id": self.customer.id,
                "order_line": [
                    Command.create({"product_id": product.id, "product_uom_qty": 1})
                ],
            }
        )
        order.action_confirm()
        order.picking_ids.move_lines.quantity_done = 1
        order.picking_ids._action_done()
        if invoice:
            order._create_invoices().action_post()
        return product

    def test_archive_only_products_nothing_uses(self):
        # Orderpoints without quantities are archived, others keep the product.
        free = self._sold_product("Free")
        orderpoint = self.env["stock.warehouse.orderpoint"].create(
            {"product_id": free.id, "warehouse_id": self.warehouse.id}
        )
        in_stock = self._sold_product("In stock", extra_qty=1)
        replenished = self._sold_product("Replenished")
        self.env["stock.warehouse.orderpoint"].create(
            {
                "product_id": replenished.id,
                "warehouse_id": self.warehouse.id,
                "product_min_qty": 1,
            }
        )
        self.env["product.product"]._process_product_archive()
        self.assertFalse(free.active)
        self.assertFalse(orderpoint.active)
        self.assertTrue(in_stock.active)
        self.assertTrue(replenished.active)

    def test_sale_still_to_invoice_keeps_product(self):
        not_invoiced = self._sold_product("Not invoiced", invoice=False)
        self.env["product.product"]._process_product_archive()
        self.assertTrue(not_invoiced.active)
        order = (
            self.env["sale.order.line"]
            .search([("product_id", "=", not_invoiced.id)])
            .order_id
        )
        order._create_invoices().action_post()
        self.env["product.product"]._process_product_archive()
        self.assertFalse(not_invoiced.active)

    def test_open_document_on_any_variant_keeps_template(self):
        """A draft or open document keeps the product, also on a sibling variant."""
        quoted = self._sold_product("Quoted")
        self.env["sale.order"].create(
            {
                "partner_id": self.customer.id,
                "order_line": [Command.create({"product_id": quoted.id})],
            }
        )
        ordered = self._sold_product("Ordered again")
        self.env["sale.order"].create(
            {
                "partner_id": self.customer.id,
                "order_line": [Command.create({"product_id": ordered.id})],
            }
        ).action_confirm()
        billed = self._sold_product("Billed")
        self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": self.customer.id,
                "invoice_line_ids": [
                    Command.create({"product_id": billed.id, "price_unit": 1})
                ],
            }
        )
        attribute = self.env["product.attribute"].create(
            {
                "name": "Size",
                "value_ids": [
                    Command.create({"name": "S"}),
                    Command.create({"name": "M"}),
                ],
            }
        )
        template = self.env["product.template"].create(
            {
                "name": "Two sizes",
                "type": "product",
                "attribute_line_ids": [
                    Command.create(
                        {
                            "attribute_id": attribute.id,
                            "value_ids": [Command.set(attribute.value_ids.ids)],
                        }
                    )
                ],
            }
        )
        sold_variant, sibling = template.product_variant_ids
        self._sell(sold_variant)
        order_form = Form(self.env["purchase.order"])
        order_form.partner_id = self.customer
        with order_form.order_line.new() as line_form:
            line_form.product_id = sibling
        order_form.save()
        self.env["product.product"]._process_product_archive()
        self.assertTrue(
            all((quoted | ordered | billed | sold_variant).mapped("active"))
        )

    def test_locked_product_left_for_next_run(self):
        locked = self._sold_product("Locked")
        free = self._sold_product("Free")

        def lock(products):
            if locked in products:
                raise LockNotAvailable()

        with patch.object(
            type(self.env["product.product"]),
            "_lock_for_archive",
            autospec=True,
            side_effect=lock,
        ):
            self.env["product.product"]._process_product_archive()
        self.assertTrue(locked.active)
        self.assertFalse(free.active)
