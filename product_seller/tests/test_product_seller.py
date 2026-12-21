# Copyright 2026 Quartile (https://www.quartile.co)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase, new_test_user


class TestProductSeller(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        partner_model = cls.env["res.partner"]
        cls.seller = partner_model.create(
            {"name": "Seller A", "is_company": True, "is_seller_partner": True}
        )
        cls.other_seller = partner_model.create(
            {"name": "Seller B", "is_company": True, "is_seller_partner": True}
        )
        cls.template = cls.env["product.template"].create(
            {"name": "Product A", "type": "product", "seller_id": cls.seller.id}
        )
        cls.product = cls.template.product_variant_id
        stock_groups = "stock.group_stock_user,base.group_allow_export"
        cls.plain_user = new_test_user(cls.env, "plain", groups=stock_groups)
        cls.viewer = new_test_user(
            cls.env,
            "viewer",
            groups="stock.group_stock_manager,product_seller.group_seller_viewer",
        )
        cls.editor = new_test_user(
            cls.env,
            "editor",
            groups="stock.group_stock_manager,product_seller.group_seller_editor",
        )
        cls.own_user = cls.env["res.users"].create(
            {
                "login": "seller_a",
                "partner_id": cls.seller.id,
                "groups_id": [(6, 0, cls.env.ref("stock.group_stock_user").ids)],
            }
        )

    def test_non_viewer_cannot_get_seller(self):
        template_model = self.env["product.template"].with_user(self.plain_user)
        product_model = self.env["product.product"].with_user(self.plain_user)
        attempts = [
            lambda: self.template.with_user(self.plain_user).read(["seller_id"]),
            lambda: template_model.search([("seller_id", "=", self.seller.id)]),
            lambda: template_model.search([("seller_id.name", "ilike", "Seller")]),
            lambda: template_model.search([], order="seller_id"),
            lambda: template_model.read_group([], ["seller_id"], ["seller_id"]),
            lambda: self.template.with_user(self.plain_user).export_data(
                ["seller_id/name"]
            ),
            lambda: product_model.search([("seller_id", "=", self.seller.id)]),
            lambda: self.env["stock.quant"]
            .with_user(self.plain_user)
            .read_group([], ["seller_id"], ["seller_id"]),
            lambda: self.env["res.partner"]
            .with_user(self.plain_user)
            .search([("is_seller_partner", "=", True)]),
            lambda: self.env["res.users"]
            .with_user(self.plain_user)
            .search([("is_seller_partner", "=", True)]),
        ]
        for attempt in attempts:
            with self.assertRaises(AccessError):
                attempt()
        # Whether a seller is set tells nothing about who it is.
        self.assertIn(self.product, product_model.search([("seller_id", "!=", False)]))

    def test_seller_finds_own_products_only(self):
        """A seller's own list filters on itself without the viewer group."""
        template_model = self.env["product.template"].with_user(self.own_user)
        product_model = self.env["product.product"].with_user(self.own_user)
        self.assertEqual(
            template_model.search([("seller_id", "=", self.seller.id)]), self.template
        )
        for value in (self.own_user.id, [self.own_user.id], (self.own_user.id,)):
            self.assertEqual(
                product_model.search([("seller_id.user_ids", "in", value)]),
                self.product,
            )
        # A search through a related seller field passes the partners as a subquery.
        own_partners = (
            self.env["res.partner"]
            .with_user(self.own_user)
            ._search([("user_ids", "in", self.own_user.id)])
        )
        self.assertEqual(
            template_model.search([("seller_id", "in", own_partners)]), self.template
        )
        with self.assertRaises(AccessError):
            template_model.search([("seller_id", "=", self.other_seller.id)])

    def test_only_editor_changes_seller(self):
        self.assertEqual(
            self.template.with_user(self.viewer).read(["seller_id"])[0]["seller_id"][0],
            self.seller.id,
        )
        with self.assertRaises(AccessError):
            self.template.with_user(self.viewer).write(
                {"seller_id": self.other_seller.id}
            )
        self.template.with_user(self.editor).write({"seller_id": self.other_seller.id})
        self.assertEqual(self.template.seller_id, self.other_seller)
