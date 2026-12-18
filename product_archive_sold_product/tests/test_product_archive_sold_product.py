# Copyright 2026 Quartile (https://www.quartile.co)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl).

from unittest.mock import patch

from psycopg2.errors import LockNotAvailable

from odoo import Command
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

    def _sold_product(self, name, extra_qty=0):
        product = self.env["product.product"].create({"name": name, "type": "product"})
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
        commissioned = self._sold_product("Commissioned")
        agent = self.env["res.partner"].create(
            {
                "name": "Agent",
                "agent": True,
                "commission_id": self.env["commission"]
                .create({"name": "Fixed", "fix_qty": 10})
                .id,
            }
        )
        invoice = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": self.customer.id,
                "invoice_line_ids": [
                    Command.create(
                        {
                            "product_id": commissioned.id,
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
        self.env["product.product"]._process_product_archive()
        self.assertFalse(free.active)
        self.assertFalse(orderpoint.active)
        self.assertTrue(in_stock.active)
        self.assertTrue(replenished.active)
        self.assertTrue(commissioned.active)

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
