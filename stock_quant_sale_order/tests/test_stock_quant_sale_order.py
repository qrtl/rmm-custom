# Copyright 2026 Quartile (https://www.quartile.co)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import Form
from odoo.tests.common import TransactionCase, new_test_user


class TestStockQuantSaleOrder(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.location = cls.env.ref("stock.stock_location_stock")
        cls.customer = cls.env["res.partner"].create({"name": "Customer"})
        cls.team = cls.env["crm.team"].create({"name": "Team"})
        cls.user = new_test_user(cls.env, "stock_user", groups="stock.group_stock_user")

    def _stock(self, qty, owner=None):
        product = self.env["product.product"].create(
            {"name": "Item", "type": "product"}
        )
        self.env["stock.quant"]._update_available_quantity(
            product, self.location, qty, owner_id=owner
        )
        return self.env["stock.quant"].search([("product_id", "=", product.id)])

    def _sell(self, quants):
        wizard = (
            self.env["quant.sale.order.wizard"]
            .with_user(self.user)
            .with_context(active_model="stock.quant", active_ids=quants.ids)
            .create({"partner_id": self.customer.id, "team_id": self.team.id})
        )
        wizard.action_create_sale_order()
        return self.env["sale.order.line"].search(
            [("product_id", "in", quants.product_id.ids)]
        )

    def test_single_item_sold_once(self):
        quant = self._stock(1)
        self.assertEqual(self._sell(quant).product_uom_qty, 1)
        with self.assertRaises(UserError):
            self._sell(quant)

    def test_multi_quantity_item_sold_up_to_free_stock(self):
        quant = self._stock(3)
        self.assertEqual(self._sell(quant).product_uom_qty, 3)
        # The quotation reserves nothing, but its quantity is no longer sellable.
        with self.assertRaises(UserError):
            self._sell(quant)

    def test_stock_owned_by_another_partner_refused(self):
        quant = self._stock(1, owner=self.customer)
        with self.assertRaises(UserError):
            self._sell(quant)

    def test_unreserved_confirmed_order_is_not_sellable(self):
        quant = self._stock(3)
        order = self.env["sale.order"].create(
            {
                "partner_id": self.customer.id,
                "order_line": [
                    (0, 0, {"product_id": quant.product_id.id, "product_uom_qty": 2})
                ],
            }
        )
        order.action_confirm()
        order.picking_ids.do_unreserve()
        with self.assertRaises(UserError):
            self._sell(quant)

    def test_other_company_blocks_single_item_and_its_stock(self):
        other_company = self.env["res.company"].create({"name": "Other Company"})
        self.user.company_ids |= other_company
        quant = self._stock(1)
        self.env["sale.order"].with_company(other_company).create(
            {
                "partner_id": self.customer.id,
                "order_line": [(0, 0, {"product_id": quant.product_id.id})],
            }
        )
        with self.assertRaises(UserError):
            self._sell(quant)
        other_stock = (
            self.env["stock.warehouse"]
            .search([("company_id", "=", other_company.id)], limit=1)
            .lot_stock_id
        )
        product = self.env["product.product"].create(
            {"name": "Other Item", "type": "product"}
        )
        self.env["stock.quant"].with_company(other_company)._update_available_quantity(
            product, other_stock, 1
        )
        with self.assertRaises(UserError):
            self._sell(
                self.env["stock.quant"].search([("product_id", "=", product.id)])
            )

    def _deliver(self, picking):
        picking.action_assign()
        picking.move_lines.quantity_done = picking.move_lines.product_uom_qty
        picking.button_validate()

    def _sell_return_and_sell_again(self, to_refund):
        """Confirm a sale of a single item, check that it holds the item until
        delivered, return it, and sell it again. Return the first order."""
        quant = self._stock(1)
        order = self.env["sale.order"].create(
            {
                "partner_id": self.customer.id,
                "order_line": [Command.create({"product_id": quant.product_id.id})],
            }
        )
        order.action_confirm()
        # The message tells the open line apart from the quantity check.
        with self.assertRaisesRegex(UserError, "is already on"):
            self._sell(quant)
        self._deliver(order.picking_ids)
        return_wizard = Form(
            self.env["stock.return.picking"].with_context(
                active_id=order.picking_ids.id, active_model="stock.picking"
            )
        ).save()
        return_wizard.product_return_moves.to_refund = to_refund
        self._deliver(
            self.env["stock.picking"].browse(return_wizard.create_returns()["res_id"])
        )
        self.assertEqual(order.order_line.qty_delivered, 0 if to_refund else 1)
        quant = self.env["stock.quant"].search(
            [
                ("product_id", "=", quant.product_id.id),
                ("location_id", "=", self.location.id),
                ("quantity", ">", 0),
            ]
        )
        self.assertEqual(len(self._sell(quant)), 2)
        return order

    def test_single_item_held_until_delivered_and_sold_again_after_return(self):
        """A return may reset the delivered quantity; it must not hold the item."""
        for to_refund in (True, False):
            with self.subTest(to_refund=to_refund):
                self._sell_return_and_sell_again(to_refund)

    def test_locked_order_holds_single_item_until_delivered(self):
        """With Lock Confirmed Sales, a confirmed order is in the state done."""
        self.env.user.groups_id |= self.env.ref("sale.group_auto_done_setting")
        order = self._sell_return_and_sell_again(to_refund=True)
        self.assertEqual(order.state, "done")
