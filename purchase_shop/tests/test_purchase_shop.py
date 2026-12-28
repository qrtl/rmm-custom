# Copyright 2026 Quartile (https://www.quartile.co)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

import importlib.util

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.modules.module import get_resource_path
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
        cls.third_company = cls.env["res.company"].create({"name": "Third Company"})
        cls.third_company_shop = cls._create_shop("Shop D", "SHD", cls.third_company)
        cls.buyer = cls.env["hr.employee"].create({"name": "Buyer"})
        cls.evaluator = cls.env["hr.employee"].create({"name": "Evaluator"})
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

    def test_values_kept_per_current_company(self):
        """Each company reads and edits its own values, also with two selected."""
        values = {
            self.company: (self.shop, self.buyer),
            self.other_company: (self.other_company_shop, self.evaluator),
            self.third_company: (self.third_company_shop, self.buyer),
        }
        for company, (shop, employee) in values.items():
            self.template.with_company(company).write(
                {"shop_id": shop.id, "purchased_by_id": employee.id}
            )
        for company, (shop, employee) in values.items():
            template = self.template.with_company(company)
            self.assertEqual(template.shop_id, shop)
            self.assertEqual(template.purchased_by_id, employee)
        both = self.template.with_context(
            allowed_company_ids=[self.other_company.id, self.company.id]
        )
        self.assertEqual(both.shop_id, self.other_company_shop)
        self.assertEqual(
            both.search([("shop_id", "=", self.shop.id), ("id", "=", both.id)]),
            self.env["product.template"],
        )
        self.assertEqual(both.export_data(["shop_id"])["datas"], [["Shop C"]])

    def test_copy_keeps_current_company_values(self):
        self.template.write({"shop_id": self.shop.id, "purchased_by_id": self.buyer.id})
        self.template.with_company(self.other_company).write(
            {
                "shop_id": self.other_company_shop.id,
                "evaluated_by_id": self.evaluator.id,
            }
        )
        copy = self.template.copy()
        self.assertEqual(copy.shop_id, self.shop)
        self.assertEqual(copy.purchased_by_id, self.buyer)
        other = copy.with_company(self.other_company)
        self.assertFalse(other.shop_id)
        self.assertFalse(other.evaluated_by_id)

    def test_only_current_company_shop_selectable(self):
        domain = self.env["product.template"].fields_get(["shop_id"])["shop_id"][
            "domain"
        ]
        self.assertIn("allowed_company_ids[0]", domain)
        with self.assertRaises(UserError):
            self.template.shop_id = self.other_company_shop

    def test_purchase_order_updates_its_company_values(self):
        """As before, a change of the order lines, shop or buyer updates products."""
        self.template.shop_id = self.shop
        order = self._create_order(self.other_company_shop, confirm=False)
        self.assertFalse(self.template.with_company(self.other_company).shop_id)
        order.employee_id = self.evaluator
        order.write({"shop_id": self.other_company_shop.id})
        other = self.template.with_company(self.other_company)
        self.assertEqual(other.shop_id, self.other_company_shop)
        self.assertEqual(other.purchased_by_id, self.buyer)
        self.assertEqual(other.evaluated_by_id, self.evaluator)
        self.assertEqual(self.template.shop_id, self.shop)
        self.assertFalse(self.template.purchased_by_id)

    def test_old_order_with_shop_of_another_company_can_be_edited(self):
        """Its shop is not written to the products, which would refuse it."""
        self.template.shop_id = self.shop
        order = self._create_order(self.shop, confirm=False)
        self.env.cr.execute(
            "UPDATE purchase_order SET shop_id = %s WHERE id = %s",
            (self.other_company_shop.id, order.id),
        )
        order.invalidate_cache()
        user = self.env["res.users"].create(
            {
                "name": "Purchase Manager",
                "login": "purchase_shop_purchase_manager",
                "groups_id": [
                    Command.set(self.env.ref("purchase.group_purchase_manager").ids)
                ],
            }
        )
        order.with_user(user).write(
            {"order_line": [Command.create({"product_id": self.product.id})]}
        )
        self.assertEqual(len(order.order_line), 2)
        self.assertEqual(self.template.shop_id, self.shop)
        self.assertEqual(self.template.purchased_by_id, self.buyer)

    def _create_sorted_templates(self):
        self.shop.sequence = 2
        self.other_shop.sequence = 1
        templates = self.env["product.template"]
        for shop in (self.shop, self.other_shop, False, self.shop):
            templates |= self.env["product.template"].create(
                {"name": "Item %s" % len(templates), "shop_id": shop and shop.id}
            )
        # Another company's value must not sort or group this company's products.
        templates[2].with_company(self.other_company).shop_id = self.other_company_shop
        return templates

    def test_sort_by_current_company_value(self):
        """Products sort as by a stored shop, empty values last ascending."""
        templates = self._create_sorted_templates()
        Template = self.env["product.template"]
        self.assertTrue(Template.fields_get(["shop_id"])["shop_id"]["sortable"])
        domain = [("id", "in", templates.ids)]
        expected = templates[1] | templates[0] | templates[3] | templates[2]
        self.assertEqual(Template.search(domain, order="shop_id, id").ids, expected.ids)
        self.assertEqual(
            Template.search(domain, order="shop_id desc, id desc").ids,
            list(reversed(expected.ids)),
        )

    def test_group_by_current_company_value(self):
        templates = self._create_sorted_templates()
        Template = self.env["product.template"]
        domain = [("id", "in", templates.ids)]
        groups = Template.read_group(domain, ["shop_id"], ["shop_id"])
        self.assertEqual(
            [(g["shop_id"] and g["shop_id"][0], g["shop_id_count"]) for g in groups],
            [(self.other_shop.id, 1), (self.shop.id, 2), (False, 1)],
        )
        self.assertEqual(groups[1]["shop_id"][1], "Shop A")
        for group, expected in zip(
            groups, (templates[1], templates[0] | templates[3], templates[2])
        ):
            self.assertEqual(Template.search(group["__domain"]), expected)
        groups = Template.read_group(
            domain, ["shop_id"], ["shop_id"], orderby="shop_id desc", limit=2
        )
        self.assertEqual([g["shop_id"] for g in groups][0], False)
        self.assertEqual(len(groups), 2)
        groups = Template.read_group(
            domain, ["list_price"], ["categ_id", "shop_id"], lazy=False
        )
        self.assertEqual(
            [(g["shop_id"] and g["shop_id"][0], g["__count"]) for g in groups],
            [(self.other_shop.id, 1), (self.shop.id, 2), (False, 1)],
        )
        self.assertEqual(
            Template.search(groups[1]["__domain"]), templates[0] | templates[3]
        )

    def test_search_follows_shown_value(self):
        templates = self._create_sorted_templates()
        Template = self.env["product.template"]
        domain = [("id", "in", templates.ids)]
        shop, other = self.shop, self.other_shop
        for operator, value, shown in (
            ("=", shop.id, lambda s: s == shop),
            ("=", False, lambda s: not s),
            ("!=", other.id, lambda s: s != other),
            ("!=", False, lambda s: bool(s)),
            ("in", [other.id, False], lambda s: s == other or not s),
            ("not in", [shop.id], lambda s: s != shop),
            ("ilike", "Shop B", lambda s: s == other),
            ("not ilike", "Shop A", lambda s: s != shop),
        ):
            self.assertEqual(
                Template.search(domain + [("shop_id", operator, value)]),
                templates.filtered(lambda t: shown(t.shop_id)),
                "%s %s" % (operator, value),
            )

    def test_variants_sort_and_group_by_current_company_value(self):
        """The variant list offers the fields too, through its template."""
        templates = self._create_sorted_templates()
        Product = self.env["product.product"]
        domain = [("product_tmpl_id", "in", templates.ids)]
        expected = templates[1] | templates[0] | templates[3] | templates[2]
        products = Product.search(domain, order="shop_id, id")
        self.assertEqual(products.product_tmpl_id.ids, expected.ids)
        groups = Product.read_group(domain, ["shop_id"], ["shop_id"])
        self.assertEqual(
            [(g["shop_id"] and g["shop_id"][0], g["shop_id_count"]) for g in groups],
            [(self.other_shop.id, 1), (self.shop.id, 2), (False, 1)],
        )

    def test_group_and_sort_after_change_and_deletion(self):
        """Unflushed values are used, and those of deleted records are empty."""
        employee = self.env["hr.employee"].create({"name": "Leaver"})
        self.template.purchased_by_id = employee
        self.template.purchased_by_id = self.buyer
        Template = self.env["product.template"]
        domain = [("id", "=", self.template.id)]
        groups = Template.read_group(domain, [], ["purchased_by_id"])
        self.assertEqual(groups[0]["purchased_by_id"][0], self.buyer.id)
        self.template.purchased_by_id = employee
        employee.unlink()
        groups = Template.read_group(domain, [], ["purchased_by_id"])
        self.assertFalse(groups[0]["purchased_by_id"])
        self.assertEqual(
            Template.search(domain, order="purchased_by_id desc"), self.template
        )

    def test_other_fields_unchanged(self):
        """Sorting and grouping without these fields keep the core behaviour."""
        templates = self._create_sorted_templates()
        Template = self.env["product.template"]
        domain = [("id", "in", templates.ids)]
        self.assertEqual(
            Template.search(domain, order="name desc").ids,
            list(reversed(templates.ids)),
        )
        groups = Template.read_group(domain, ["list_price"], ["categ_id"])
        self.assertEqual(groups[0]["categ_id_count"], 4)
        self.assertEqual(Template.search(groups[0]["__domain"]), templates)

    def test_order_must_be_received_in_its_shop(self):
        order = self._create_order(self.shop, confirm=False)
        other_type = self.other_shop.in_type_id
        with self.assertRaises(ValidationError):
            order.picking_type_id = other_type
        with self.assertRaises(ValidationError):
            order.shop_id = self.other_company_shop

    def test_values_visible_to_all_employees(self):
        self.template.shop_id = self.shop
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
        self.assertEqual(template.shop_id, self.shop)
        self.assertEqual(template.export_data(["shop_id"])["datas"], [["Shop A"]])
        self.assertEqual(
            template.search([("shop_id", "=", self.shop.id), ("id", "=", template.id)]),
            template,
        )

    def test_migration_moves_values_to_shop_company(self):
        """Values go to the shop's company, else to each employee's company."""
        other_employee = self.env["hr.employee"].create(
            {"name": "Other", "company_id": self.other_company.id}
        )
        Template = self.env["product.template"]
        with_shop = Template.create({"name": "With shop", "active": False})
        without_shop = Template.create({"name": "Without shop"})
        kept = Template.create({"name": "Kept"})
        kept_shop = self._create_shop("Shop E", "SHE", self.third_company)
        kept.with_company(self.third_company).shop_id = kept_shop
        cr = self.env.cr
        for column, comodel in (
            ("shop_id", "stock_warehouse"),
            ("purchased_by_id", "hr_employee"),
            ("evaluated_by_id", "hr_employee"),
        ):
            cr.execute(
                "ALTER TABLE product_template "
                "ADD COLUMN IF NOT EXISTS %s integer REFERENCES %s" % (column, comodel)
            )
        rows = (
            (with_shop, self.other_company_shop, self.buyer, other_employee),
            (without_shop, None, self.buyer, other_employee),
            (kept, self.third_company_shop, self.buyer, self.buyer),
        )
        for template, shop, buyer, evaluator in rows:
            cr.execute(
                "UPDATE product_template SET shop_id = %s, purchased_by_id = %s, "
                "evaluated_by_id = %s WHERE id = %s",
                (shop and shop.id, buyer.id, evaluator.id, template.id),
            )
        path = get_resource_path(
            "purchase_shop", "migrations", "15.0.1.0.1", "post-migrate.py"
        )
        spec = importlib.util.spec_from_file_location("post_migrate", path)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        migration.migrate(cr, "15.0.1.0.0")
        Template.invalidate_cache()
        other = with_shop.with_company(self.other_company)
        self.assertEqual(other.shop_id, self.other_company_shop)
        self.assertEqual(other.purchased_by_id, self.buyer)
        self.assertEqual(other.evaluated_by_id, other_employee)
        self.assertFalse(with_shop.purchased_by_id)
        self.assertEqual(without_shop.purchased_by_id, self.buyer)
        self.assertFalse(without_shop.evaluated_by_id)
        self.assertEqual(
            without_shop.with_company(self.other_company).evaluated_by_id,
            other_employee,
        )
        # A value already set for the company is not overwritten.
        kept = kept.with_company(self.third_company)
        self.assertEqual(kept.shop_id, kept_shop)
        self.assertEqual(kept.purchased_by_id, self.buyer)
