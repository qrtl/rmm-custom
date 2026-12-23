# Copyright 2026 Quartile (https://www.quartile.co)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import Form
from odoo.tests.common import TransactionCase


class TestPurchaseShop(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.company = cls.env.company
        cls.other_company = cls.env["res.company"].create({"name": "Other Company"})
        cls.shop = cls._create_shop("Shop A", "SHA", cls.company)
        cls.other_shop = cls._create_shop("Shop B", "SHB", cls.company)
        cls.other_company_shop = cls._create_shop("Shop C", "SHC", cls.other_company)
        cls.buyer = cls.env["hr.employee"].create({"name": "Buyer"})
        cls.vendor = cls.env["res.partner"].create({"name": "Vendor"})
        cls.product = cls.env["product.product"].create(
            {"name": "Item", "type": "product"}
        )
        cls.template = cls.product.product_tmpl_id

    @classmethod
    def _create_shop(cls, name, code, company):
        return cls.env["stock.warehouse"].create(
            {"name": name, "code": code, "company_id": company.id}
        )

    def _create_order(self, shop, confirm=True):
        order_form = Form(self.env["purchase.order"].with_company(shop.company_id))
        order_form.partner_id = self.vendor
        order_form.purchased_by_id = self.buyer
        order_form.shop_id = shop
        with order_form.order_line.new() as line_form:
            line_form.product_id = self.product
        order = order_form.save()
        if confirm:
            order.button_confirm()
        return order

    def test_product_shows_own_company_confirmed_purchase(self):
        self._create_order(self.other_company_shop)
        self._create_order(self.other_shop, confirm=False)
        order = self._create_order(self.shop)
        self.assertEqual(order.picking_type_id.warehouse_id, self.shop)
        self.assertEqual(self.template.shop_id, self.shop)
        self.assertEqual(self.template.purchased_by_id, self.buyer)
        self.assertEqual(
            self.template.with_company(self.other_company).shop_id,
            self.other_company_shop,
        )
        self.assertIn(
            self.template,
            self.env["product.template"].search([("shop_id", "=", self.shop.id)]),
        )
        # A second confirmed purchase from another shop leaves the shop unknown.
        self._create_order(self.other_shop)
        self.template.invalidate_cache()
        self.assertFalse(self.template.shop_id)
        self.assertEqual(self.template.purchased_by_id, self.buyer)

    def test_other_company_employee_on_old_order_not_shown(self):
        self._create_order(self.shop)
        # Old data: the buyer has since become another company's employee.
        self.buyer.company_id = self.other_company
        self.template.invalidate_cache()
        self.assertFalse(self.template.purchased_by_id)
        self.assertEqual(self.template.shop_id, self.shop)
        Template = self.env["product.template"]
        self.assertNotIn(
            self.template, Template.search([("purchased_by_id", "=", self.buyer.id)])
        )
        self.assertIn(self.template, Template.search([("purchased_by_id", "=", False)]))

    def test_empty_and_negative_search_match_shown_value(self):
        """Products without orders, or with disagreeing orders, show empty."""
        without_order = self.env["product.template"].create({"name": "No order"})
        templates = self.template | without_order

        def search(operator, value):
            return self.env["product.template"].search(
                [("shop_id", operator, value), ("id", "in", templates.ids)]
            )

        self._create_order(self.shop)
        self.assertEqual(search("=", False), without_order)
        self.assertEqual(search("!=", False), self.template)
        self.assertEqual(search("!=", self.shop.id), without_order)
        self.assertEqual(search("not in", self.other_shop.ids), templates)
        self._create_order(self.other_shop)
        self.assertEqual(search("=", False), templates)
        self.assertFalse(search("!=", False))
        self.assertEqual(search("!=", self.shop.id), templates)

    def test_order_must_be_received_in_its_shop(self):
        order = self._create_order(self.shop, confirm=False)
        other_type = self.other_shop.in_type_id
        with self.assertRaises(ValidationError):
            order.picking_type_id = other_type
        with self.assertRaises(ValidationError):
            order.shop_id = self.other_company_shop

    def test_purchase_info_limited_to_purchase_users(self):
        """Field groups alone neither empty an exported value nor stop a search."""
        self._create_order(self.shop)
        user = self.env["res.users"].create(
            {
                "name": "Employee",
                "login": "purchase_shop_employee",
                "groups_id": [
                    Command.set(
                        (
                            self.env.ref("base.group_user")
                            | self.env.ref("base.group_allow_export")
                        ).ids
                    )
                ],
            }
        )
        template = self.template.with_user(user)
        self.assertEqual(template.export_data(["shop_id"])["datas"], [[""]])
        with self.assertRaises(AccessError):
            template.search([("shop_id", "=", self.shop.id)])
        user.groups_id |= self.env.ref("purchase.group_purchase_user")
        template.invalidate_cache()
        self.assertEqual(template.shop_id, self.shop)
        self.assertEqual(
            template.search([("shop_id", "=", self.shop.id), ("id", "=", template.id)]),
            template,
        )
